"""投顾客户持仓画像与组合诊断服务。"""
from __future__ import annotations

import json
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from typing import Any

from openai import OpenAI
from sqlalchemy.orm import Session

from app.config import MODEL_NAME, OPENAI_API_BASE, get_next_sensenova_key
from app.auth import LuminaUser
from app.models import Stock
from app.services.vsignals_service import get_quote

_SNAPSHOT_CACHE: dict[int, tuple[float, tuple, dict]] = {}
_SNAPSHOT_TTL_SECONDS = 20


def _number(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _market_mainlines() -> list[str]:
    try:
        from app.services.market_allocation_service import fetch_market_recommended_industries

        view = fetch_market_recommended_industries(limit=5)
        return [
            item.get("name")
            for item in view.get("recommended", [])
            if item.get("name")
        ][:5]
    except Exception as exc:
        print(f"[Portfolio Diagnosis] market mainline fallback: {exc}")
        return []


def build_portfolio_snapshot(user: LuminaUser, db: Session) -> dict:
    stocks = db.query(Stock).filter(Stock.owner_key == user.owner_key).all()
    try:
        stored_profile = json.loads(user.profile_json or "{}")
    except (TypeError, json.JSONDecodeError):
        stored_profile = {}
    fingerprint = (
        str(user.cash_balance),
        user.risk_preference or "",
        user.invest_style or "",
        user.profile_json or "",
        tuple(
            sorted(
                (
                    stock.id,
                    stock.symbol,
                    str(stock.quantity),
                    str(stock.cost_price),
                    stock.industry or "",
                    stock.buy_date.isoformat() if stock.buy_date else "",
                )
                for stock in stocks
            )
        ),
    )
    cached = _SNAPSHOT_CACHE.get(user.owner_key)
    if cached and cached[1] == fingerprint and time.time() - cached[0] < _SNAPSHOT_TTL_SECONDS:
        return deepcopy(cached[2])

    holdings = []
    total_market = 0.0
    total_cost = 0.0
    industry_values: dict[str, float] = defaultdict(float)

    # 实时行情和市场主线互不依赖，并发获取；总耗时约等于最慢的一路，
    # 不再随持仓数量线性增长。
    with ThreadPoolExecutor(max_workers=min(max(len(stocks) + 1, 2), 10), thread_name_prefix="portfolio-facts") as pool:
        quote_futures = {stock.id: pool.submit(get_quote, stock.symbol) for stock in stocks}
        mainlines_future = pool.submit(_market_mainlines)
        quotes = {}
        for stock in stocks:
            try:
                quotes[stock.id] = quote_futures[stock.id].result() or {}
            except Exception as exc:
                print(f"[Portfolio Diagnosis] quote fallback {stock.symbol}: {exc}")
                quotes[stock.id] = {}
        try:
            market_mainlines = mainlines_future.result()
        except Exception:
            market_mainlines = []

    for stock in stocks:
        quote = quotes.get(stock.id) or {}
        price = _number(quote.get("price"), _number(stock.cost_price))
        quantity = _number(stock.quantity)
        cost_price = _number(stock.cost_price)
        market_value = price * quantity
        cost_value = cost_price * quantity
        pnl = market_value - cost_value
        pnl_pct = pnl / cost_value * 100 if cost_value > 0 else 0.0
        holding_days = max(0, (time.time() - stock.buy_date.timestamp()) / 86400) if stock.buy_date else None
        industry = (stock.industry or "行业待确认").strip()
        total_market += market_value
        total_cost += cost_value
        industry_values[industry] += market_value
        holdings.append({
            "symbol": stock.symbol,
            "name": stock.name or stock.symbol,
            "industry": industry,
            "quantity": int(quantity),
            "cost_price": round(cost_price, 3),
            "price": round(price, 3),
            "market_value": round(market_value, 2),
            "pnl": round(pnl, 2),
            "pnl_pct": round(pnl_pct, 2),
            "change_pct": round(_number(quote.get("change_pct")), 2),
            "holding_days": round(holding_days) if holding_days is not None else None,
            "tags": stock.tags or "",
        })

    cash = _number(user.cash_balance)
    total_asset = total_market + cash
    for item in holdings:
        item["weight"] = round(
            item["market_value"] / total_asset * 100 if total_asset > 0 else 0,
            2,
        )
    industries = sorted(
        (
            {
                "name": name,
                "market_value": round(value, 2),
                "weight": round(value / total_asset * 100 if total_asset > 0 else 0, 2),
            }
            for name, value in industry_values.items()
        ),
        key=lambda item: item["market_value"],
        reverse=True,
    )
    dated_holdings = [item for item in holdings if item.get("holding_days") is not None]
    dated_market_value = sum(item["market_value"] for item in dated_holdings)
    calculated_holding_days = round(
        sum(item["holding_days"] * item["market_value"] for item in dated_holdings) / dated_market_value
        if dated_market_value > 0
        else 0
    )
    average_holding_days = (
        calculated_holding_days
        or int(stored_profile.get("average_holding_days") or 180)
    )
    profitable_count = sum(item["pnl"] > 0 for item in holdings)
    customer_profile = {
        "name": stored_profile.get("customer_name") or (
            "张先生" if (user.nickname or "") in ("", "投资者") else user.nickname
        ),
        "age": stored_profile.get("age") or 45,
        "region": stored_profile.get("region") or "陕西西安",
        "risk_preference": user.risk_preference or "稳健",
        "suitability_rating": stored_profile.get("suitability_rating") or "C3",
        "invest_style": user.invest_style or "波段",
        "average_holding_days": average_holding_days,
        "average_holding_period": f"{average_holding_days}天",
    }
    snapshot = {
        "risk_preference": user.risk_preference or "稳健",
        "invest_style": user.invest_style or "波段",
        "cash": round(cash, 2),
        "total_asset": round(total_asset, 2),
        "market_value": round(total_market, 2),
        "cost_value": round(total_cost, 2),
        "pnl": round(total_market - total_cost, 2),
        "pnl_pct": round(
            (total_market - total_cost) / total_cost * 100 if total_cost > 0 else 0,
            2,
        ),
        "position_pct": round(total_market / total_asset * 100 if total_asset > 0 else 0, 2),
        "holdings": holdings,
        "industries": industries,
        "market_mainlines": market_mainlines,
        "customer_profile": customer_profile,
        "holding_metrics": {
            "holding_count": len(holdings),
            "profitable_count": profitable_count,
            "profitable_rate": round(profitable_count / len(holdings) * 100, 1) if holdings else 0,
            "largest_holding_weight": holdings and max(item["weight"] for item in holdings) or 0,
            "largest_industry_weight": industries[0]["weight"] if industries else 0,
            "average_holding_days": average_holding_days,
        },
    }
    _SNAPSHOT_CACHE[user.owner_key] = (time.time(), fingerprint, deepcopy(snapshot))
    return snapshot


def _fallback_diagnosis(snapshot: dict, question: str = "") -> dict:
    holdings = snapshot["holdings"]
    position = snapshot["position_pct"]
    pnl_pct = snapshot["pnl_pct"]
    top_holding = max(holdings, key=lambda item: item["weight"], default=None)
    top_industry = snapshot["industries"][0] if snapshot["industries"] else None
    mainlines = snapshot["market_mainlines"]
    profile = snapshot["customer_profile"]
    matched = [
        industry["name"]
        for industry in snapshot["industries"]
        if any(
            industry["name"] in line or line in industry["name"]
            for line in mainlines
        )
    ]

    risks = []
    if top_holding and top_holding["weight"] >= 40:
        risks.append(f"{top_holding['name']}占总资产{top_holding['weight']:.1f}%，单一标的集中度偏高")
    if top_industry and top_industry["weight"] >= 50:
        risks.append(f"{top_industry['name']}行业占比{top_industry['weight']:.1f}%，组合主题较单一")
    losers = [item for item in holdings if item["pnl_pct"] <= -10]
    if losers:
        risks.append(f"{len(losers)}只持仓亏损超过10%，需要逐一复核基本面与止损纪律")
    if position >= 85:
        risks.append("仓位超过85%，应对市场波动的现金缓冲不足")
    if not risks:
        risks.append("当前未发现显著集中风险，仍需跟踪个股基本面和市场风格变化")

    if position < 35:
        stance = "仓位偏低，组合防御性较强"
    elif position > 80:
        stance = "仓位偏高，组合弹性较大但回撤敏感"
    else:
        stance = "仓位处于中性区间，具备一定攻守平衡"

    if pnl_pct <= -10:
        pnl_view = "组合处于明显浮亏，优先识别亏损来源，不宜仅靠补仓摊薄成本"
    elif pnl_pct < 0:
        pnl_view = "组合小幅浮亏，建议区分市场波动与个股逻辑变化"
    elif pnl_pct >= 15:
        pnl_view = "组合已有较多浮盈，可分层设置止盈与回撤保护"
    else:
        pnl_view = "组合盈亏总体可控，重点转向结构优化"

    mainline_text = "、".join(mainlines[:3]) if mainlines else "市场主线数据暂未完整返回"
    fit_text = (
        f"现有持仓与当前主线中的{'、'.join(matched)}存在匹配"
        if matched
        else "现有持仓与当前推荐主线匹配度有限"
    )
    actions = [
        "先处理集中度：单只股票原则上避免持续突破组合资产的40%。",
        "对亏损超过10%的标的分别进入个股分析，确认风险来自基本面、趋势还是买入位置。",
        f"当前市场重点方向为{mainline_text}；调仓时只把它作为观察池，不追涨、不机械换股。",
    ]
    if question:
        actions.insert(0, f"针对“{question[:80]}”：建议先以当前组合风险和真实持仓数据为边界判断。")

    return {
        "source": "规则引擎兜底",
        "risk_level": "偏高" if len(risks) >= 3 or position >= 90 else ("中等" if len(risks) >= 2 else "稳健"),
        "headline": f"{stance}；{pnl_view}。",
        "style_view": (
            f"{profile['name']}，{profile['age']}岁，常住{profile['region']}，"
            f"风险偏好为{snapshot['risk_preference']}型、{snapshot['invest_style']}风格，"
            f"平均持仓周期{profile['average_holding_period']}，当前实际仓位为{position:.1f}%。"
        ),
        "suitability_view": (
            f"客户适当性等级为{profile['suitability_rating']}，"
            f"当前组合风险为{'偏高' if position >= 85 or len(risks) >= 3 else '中等'}；"
            f"结合{profile['age']}岁的投资期限与流动性安排，正式建议前需复核产品风险等级、"
            "权益仓位和客户实际回撤承受能力是否匹配。"
        ),
        "behavior_view": (
            f"客户加权平均持仓周期为{snapshot['customer_profile']['average_holding_period']}，"
            f"盈利标的占比{snapshot['holding_metrics']['profitable_rate']:.1f}%，"
            f"最大单一持仓占比{snapshot['holding_metrics']['largest_holding_weight']:.1f}%。"
        ),
        "pnl_view": pnl_view,
        "market_view": f"{fit_text}。当前市场主线参考：{mainline_text}。",
        "risks": risks[:4],
        "actions": actions[:4],
        "talking_points": [
            f"“您目前的权益仓位约{position:.1f}%，结合{profile['suitability_rating']}评级和{profile['average_holding_period']}的持仓习惯，我们先确认这是否仍符合近期资金安排和回撤承受能力。”",
            f"沟通时重点解释组合的集中度、盈亏来源及与{mainline_text}等市场方向的匹配关系。",
            "如需调整，先形成分层处置顺序和观察条件，避免直接给出一次性买卖结论。",
        ],
        "follow_ups": [
            "核对客户年龄、地域、适当性评级及近期资金用途",
            "确认亏损标的原始买入逻辑是否发生变化",
            "复核高权重行业与单一标的的风险预算",
        ],
        "disclaimer": "以上为客户持仓诊断与投顾参考，不构成投资建议；形成正式建议前须完成适当性匹配并复核最新信息。",
    }


def diagnose_portfolio(user: LuminaUser, db: Session, question: str = "") -> dict:
    snapshot = build_portfolio_snapshot(user, db)
    fallback = _fallback_diagnosis(snapshot, question)
    if not snapshot["holdings"]:
        fallback["headline"] = "当前没有客户持仓明细，请先完善持仓与成本信息后再生成组合诊断。"
        return {"ok": True, "snapshot": snapshot, "diagnosis": fallback}

    prompt = f"""你是西部证券“慧投AI”的投顾客户分析助手。请只依据给定的客户画像与持仓数据，
从客户年龄和地域背景、风险偏好、适当性评级、平均持仓周期、持仓行为、行业/个股集中度、
盈亏结构、仓位和市场主线匹配度进行诊断，并为投顾准备可直接用于客户沟通的参考话术。
不要编造行情，不承诺收益，不给出确定买卖指令。输出严格 JSON，不要代码块：
{{
  "risk_level":"稳健/中等/偏高",
  "headline":"不超过80字的组合结论",
  "style_view":"风格和仓位判断",
  "suitability_view":"适当性与组合风险匹配判断",
  "behavior_view":"持仓周期、集中度和盈亏行为特征",
  "pnl_view":"盈亏结构判断",
  "market_view":"与市场主线的匹配判断",
  "risks":["最多4条具体风险"],
  "actions":["最多4条可执行但非强制交易的建议"],
  "talking_points":["最多4条投顾可直接参考的客户沟通话术"],
  "follow_ups":["最多4条下次沟通前需核实的问题"],
  "disclaimer":"合规提示"
}}

客户画像与持仓数据：
{json.dumps(snapshot, ensure_ascii=False)}

用户追问：
{question or "请生成全景持仓诊断"}"""
    try:
        client = OpenAI(
            base_url=OPENAI_API_BASE,
            api_key=get_next_sensenova_key(0),
        )
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {
                    "role": "system",
                    "content": "你是审慎、数据驱动的证券投顾辅助工具，结论必须可解释并保留人工复核。",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.25,
            max_tokens=900,
            extra_body={"thinking": {"type": "disabled"}, "reasoning_effort": "none"},
        )
        content = (response.choices[0].message.content or "").strip()
        start = content.find("{")
        diagnosis, _ = json.JSONDecoder().raw_decode(content[start:])
        if not isinstance(diagnosis, dict):
            raise ValueError("diagnosis is not an object")
        diagnosis["source"] = "慧投AI"
        for key in (
            "suitability_view",
            "behavior_view",
            "talking_points",
            "follow_ups",
            "disclaimer",
        ):
            diagnosis.setdefault(key, fallback[key])
    except Exception as exc:
        print(f"[Portfolio Diagnosis] LLM fallback: {exc}")
        diagnosis = fallback
    return {"ok": True, "snapshot": snapshot, "diagnosis": diagnosis}


def diagnose_portfolio_quick(user: LuminaUser, db: Session, question: str = "") -> dict:
    """只基于实时持仓事实和规则生成首屏诊断，不等待大模型。"""
    snapshot = build_portfolio_snapshot(user, db)
    diagnosis = _fallback_diagnosis(snapshot, question)
    diagnosis["source"] = "实时持仓事实 · 规则诊断"
    if not snapshot["holdings"]:
        diagnosis["headline"] = "当前没有客户持仓明细，请先完善持仓与成本信息后再生成组合诊断。"
    return {"ok": True, "snapshot": snapshot, "diagnosis": diagnosis}
