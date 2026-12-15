"""报告事实层与研究员式模块生成。

该模块只做确定性整合：从腾讯自选股与 VSignals 拉取事实数据，
再用规则生成报告页的亮点、风险、Top5 和投资策略。
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import re
import time
from urllib.parse import unquote
from typing import Any

from app.services.westock_client import (
    get_westock_finance_statement,
    get_westock_fund_flow,
    get_westock_market_trend,
    get_westock_news,
    get_westock_notices,
    get_westock_rating,
    get_westock_reports,
    get_westock_snapshot,
)
from app.services.vsignals_service import get_financial_risk, get_kline_data, get_quote
from app.services.market_allocation_service import build_market_allocation_targets, fetch_market_recommended_industries


VSIGNAL_SCORE_FIELDS = {
    1: ("综合评分", "508400000000"),
    2: ("EPS成长评分", "501200000000"),
    3: ("收入回报评分", "501800000000"),
    4: ("技术分析评分", "503300000000"),
    5: ("资金持仓评分", "505900000000"),
    6: ("估值分析评分", "512400000000"),
}

_VSIGNALS_CACHE: dict[str, tuple[float, Any]] = {}


def _num(value: Any, default: float | None = None) -> float | None:
    if value in (None, "", "--"):
        return default
    try:
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return default


def _pct(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "--"
    sign = "+" if value > 0 else ""
    return f"{sign}{value:.{digits}f}%"


def _metric(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "--"
    return f"{value:.{digits}f}"


def _money(value: Any) -> str:
    number = _num(value)
    if number is None:
        return "--"
    abs_num = abs(number)
    if abs_num >= 1e12:
        return f"{number / 1e12:.2f}万亿"
    if abs_num >= 1e8:
        return f"{number / 1e8:.2f}亿"
    if abs_num >= 1e4:
        return f"{number / 1e4:.2f}万"
    return f"{number:.2f}"


def _series_yoy(values: list[float | None]) -> list[float | None]:
    result: list[float | None] = []
    for idx, value in enumerate(values):
        current = _num(value)
        previous = _num(values[idx - 1]) if idx > 0 else None
        if idx == 0 or current is None or previous in (None, 0):
            result.append(None)
        else:
            result.append((current - previous) / previous)
    return result


def _clean_text(text: Any, limit: int = 150) -> str:
    s = "" if text is None else str(text)
    s = s.replace("#{", "").replace("}#", "")
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > limit:
        return s[: limit - 1] + "..."
    return s


def _same_period_last_year(end_date: str | None) -> str | None:
    if not end_date:
        return None
    try:
        dt = datetime.strptime(end_date[:10], "%Y-%m-%d")
        return dt.replace(year=dt.year - 1).strftime("%Y-%m-%d")
    except ValueError:
        return None


def _latest_report_period(today: datetime | None = None) -> str:
    today = today or datetime.now()
    year = today.year
    month = today.month
    if month >= 11:
        return f"{year}-09-30"
    if month >= 8:
        return f"{year}-06-30"
    if month >= 4:
        return f"{year}-03-31"
    return f"{year - 1}-12-31"


def _yoy(current: Any, previous: Any) -> float | None:
    cur = _num(current)
    prev = _num(previous)
    if cur is None or prev in (None, 0):
        return None
    return (cur - prev) / prev * 100


def _append_unique(items: list[dict], item: dict, max_len: int | None = None) -> None:
    key = item.get("title", "")
    if key and any(x.get("title") == key for x in items):
        return
    items.append(item)
    if max_len is not None and len(items) > max_len:
        del items[max_len:]


def _event_item(
    *,
    title: str,
    desc: str,
    icon: str,
    category: str,
    source: str,
    date: str | None = None,
    level: str = "关注",
) -> dict:
    """统一亮点/风险输出字段，方便前端按投顾口径展示来源。"""
    return {
        "title": title,
        "desc": desc,
        "icon": icon,
        "category": category,
        "source": source,
        "date": date or "日期待确认",
        "level": level,
    }


def build_llm_financial_risk_industry_insights(symbol: str, name: str, industry_name: str, risk_data: dict) -> str:
    """结合行业特征（如轻重资产、金融杠杆、基建折旧等），由 LLM 对 VSignals 通用告警指标进行行业辨析与综合定性。"""
    from openai import OpenAI
    import config

    items = risk_data.get("items") or []
    item_descs = [f"- [{x.get('period')}] [{x.get('name')}] {x.get('description')}" for x in items]
    desc_text = "\n".join(item_descs) if item_descs else "未扫描到重大财务风险规则告警"

    prompt = f"""你是上市公司财务分析与风险风控专家。VSignals 的财务告警规则是通用的固定指标，未区分行业特性（如重资产与基建/金融银行业的高杠杆、或轻资产软件/消费属性完全不同）。

【标的】: {name or symbol}（{symbol}）
【所属申万行业】: {industry_name or '通用行业'}
【VSignals 扫描到的风险指标】:
{desc_text}

银行资产负债率天然较高，不能单凭通用阈值判为高风险；应结合不良率、拨备覆盖、资本充足率等，缺少这些数据时明确待核验。不得把缺乏证据的告警认定为已排除，也不得编造行业均值。
请结合【{industry_name}】的经营特性（轻重资产属性、商业模式、现金流周转等），对以上风险进行行业辨析，并输出一段明确的【财务风险综合研判结论】（150-220字）：
1. **行业经营特性辨析**：分析上述指标中哪些属于该行业常规经营现象（如行业常规杠杆率、固定资产折旧或应收账款账期，无需过度恐慌）；
2. **真实核心风险识别**：识别哪些是该企业真实需要警惕的风险隐患（如现金流紧缺、债务集中到期、应收账款坏账风险等）；
3. **综合风险定性结论**：给出明确的风险结论（如：“风险整体在行业合理区间内可控”、“需重点防范短期流动性与利息偿付压力”等）。

直接输出格式规范的段落文本，语言专业严谨。"""

    try:
        api_key = config.get_next_sensenova_key(0)
        client = OpenAI(base_url=config.OPENAI_API_BASE, api_key=api_key)
        resp = client.chat.completions.create(
            model=config.MODEL_NAME,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=400,
            temperature=0.2,
            extra_body={"thinking": {"type": "disabled"}, "reasoning_effort": "none"},
        )
        content = (resp.choices[0].message.content or "").strip()
        if content:
            return content
    except Exception as exc:
        print(f"[FinancialRisk LLM Insights Error] {exc}")

    return "行业风险解析暂未完成。以下为数据源规则告警，尚未结合行业特点复核，不能据此认定实际风险已排除。"


def build_financial_risk_scan(
    symbol: str,
    facts: dict | None = None,
    limit: int = 12,
    include_llm: bool = False,
) -> dict:
    """整理 VSignals 财务风险客观扫描；LLM 行业辨析必须由主观层显式开启。"""
    risk = (facts or {}).get("financial_risk") or get_financial_risk(symbol) or {}
    from app.services.vsignals_service import recent_risk_perspectives
    raw_perspectives = recent_risk_perspectives(risk.get("perspectives") or [])
    items: list[dict] = []
    high_count = 0
    medium_count = 0
    for perspective in raw_perspectives:
        name = perspective.get("name") or "财务风险"
        for detail in perspective.get("details") or []:
            level_num = int(_num(detail.get("level"), 0) or 0)
            if level_num >= 4:
                high_count += 1
            elif level_num >= 3:
                medium_count += 1
            items.append({
                "name": name,
                "period": detail.get("year") or detail.get("date") or "--",
                "level": level_num,
                "level_text": "高风险" if level_num >= 4 else ("中等关注" if level_num >= 3 else "低风险"),
                "description": _clean_text(detail.get("description"), 180),
            })
    def period_order(item):
        period = str(item.get("period") or "").upper()
        year = re.search(r"20\d{2}", period)
        short = re.search(r"[1-4][HQ](\d{2})", period)
        return (int(year.group()) if year else (2000 + int(short.group(1)) if short else 0), item.get("level") or 0)
    items.sort(key=period_order, reverse=True)
    total_count = len(items)
    score = round(max(10, 90 - sum(x['level'] for x in items) / len(items) * 10), 1) if items else 75

    industry_name = "通用行业"
    sec_name = symbol
    if facts:
        snap = facts.get("snapshot") or {}
        industry_name = snap.get("SW3Name") or snap.get("SW2Name") or snap.get("SW1Name") or industry_name
        sec_name = snap.get("name") or symbol
    else:
        ctx = _vsignals_industry_context(symbol)
        sw3 = (ctx.get("sw3") or {}).get("name")
        sw1 = (ctx.get("sw1") or {}).get("name")
        industry_name = sw3 or sw1 or "通用行业"
        md = ctx.get("marketdata") or {}
        sec_name = md.get("secuAbbr") or symbol

    scan_result = {
        "source": "VSignals 财务风险扫描",
        "label": ("财务健康" if score >= 70 else ("需关注" if score >= 45 else "风险较高")) if items else "当前报告期暂无告警明细",
        "score": score if items else None,
        "schema_version": 3,
        "scope_year": datetime.now().year,
        "period_scope": f"{datetime.now().year-1}年报及{datetime.now().year}年已披露报告",
        "risk_count": total_count,
        "perspective_count": len(raw_perspectives),
        "high_count": high_count,
        "medium_count": medium_count,
        "items": items,
    }
    financial_industry = any(term in industry_name for term in ("银行", "非银", "证券", "保险", "多元金融"))
    if not financial_industry and not facts:
        financial_industry = any(term in str((ctx.get("sw1") or {}).get("name") or "") for term in ("银行", "非银金融"))
    if financial_industry:
        scan_result.update({
            "supported": False, "label": "暂不支持", "score": None,
            "risk_count": None, "high_count": 0, "medium_count": 0, "items": [],
            "industry_insights": "VSignals 暂不支持金融行业财务分析。银行和非银金融企业的财务结构及评价口径具有特殊性，本模块暂不提供通用财务风险评分与告警结论。",
        })
        return scan_result
    scan_result["supported"] = True
    if include_llm:
        scan_result["industry_insights"] = build_llm_financial_risk_industry_insights(
            symbol,
            sec_name,
            industry_name,
            scan_result,
        )
    return scan_result


def build_market_allocation_view(limit: int = 5) -> dict:
    """读取行业配置网站推荐行业，作为市场风格研判主口径。"""
    try:
        view = fetch_market_recommended_industries(limit=limit)
    except Exception as exc:
        print(f"[ReportData] 行业配置读取失败: {exc}")
        return {"source": "hypz_industry_allocation", "url": "", "recommended": [], "error": str(exc)}
    return {
        "source": "vsignals_industry_allocation_pro",
        "report_date": view.get("report_date"),
        "synced_at": view.get("synced_at"),
        "cache_hit": view.get("cache_hit"),
        "url": view.get("url") or view.get("source") or "",
        "total": view.get("total"),
        "recommended": view.get("recommended") or [],
    }


def _cached_value(key: str, ttl: int, loader):
    now = time.time()
    cached = _VSIGNALS_CACHE.get(key)
    if cached and now - cached[0] < ttl:
        return cached[1]
    value = loader()
    _VSIGNALS_CACHE[key] = (now, value)
    return value


def _first_present(*values: Any) -> Any:
    for value in values:
        if value not in (None, "", "--"):
            return value
    return None


def build_report_snapshot(
    symbol: str,
    *,
    quote: dict | None = None,
    snapshot: dict | None = None,
    fund_flow: dict | None = None,
    consensus: dict | None = None,
) -> dict:
    """Build the canonical market snapshot shared by all report modules."""
    # None 表示调用方需要自动取数；显式空字典表示禁止联网并立即构建占位快照。
    quote = (get_quote(symbol) or {}) if quote is None else quote
    snapshot = (get_westock_snapshot(symbol) or {}) if snapshot is None else snapshot
    fund_flow = (get_westock_fund_flow(symbol) or {}) if fund_flow is None else fund_flow
    consensus = consensus or {}

    pe = _first_present(quote.get("pe"), snapshot.get("PE_TTM"))
    main20 = _first_present(fund_flow.get("MainNetFlow20D"), snapshot.get("MainNetFlow20D"))
    price = _first_present(quote.get("price"), snapshot.get("ClosePrice"))
    market_cap = _first_present(quote.get("market_cap"), _money(snapshot.get("TotalMV")))
    target_low = _first_present(quote.get("target_low"), consensus.get("target_low"), snapshot.get("TargetPriceMin"))
    target_high = _first_present(quote.get("target_high"), consensus.get("target_high"), snapshot.get("TargetPriceMax"))
    target_avg = _first_present(consensus.get("target_avg"), snapshot.get("TargetPriceAvg"))
    forecast_institutions = _first_present(consensus.get("forecast_institutions"), snapshot.get("ForecastInstitutions"))

    return {
        "symbol": symbol,
        "name": quote.get("name") or snapshot.get("SecuName") or "",
        "date": quote.get("date") or datetime.now().strftime("%Y-%m-%d"),
        "time": quote.get("time") or "",
        "datetime": quote.get("datetime") or quote.get("date") or datetime.now().strftime("%Y-%m-%d"),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "quote_source": quote.get("quote_source") or snapshot.get("quote_source") or "",
        "is_previous_close": bool(quote.get("is_previous_close")),
        "price": price,
        "prev_close": quote.get("prev_close"),
        "change_pct": quote.get("change_pct"),
        "change": quote.get("change"),
        "open": quote.get("open"),
        "high": quote.get("high"),
        "low": quote.get("low"),
        "volume": quote.get("volume"),
        "amount": quote.get("amount"),
        "turnover_rate": _first_present(quote.get("turnover_rate"), snapshot.get("TurnoverRate")),
        "pe": round(float(pe), 1) if _num(pe) is not None else None,
        "market_cap": market_cap,
        "main_net_flow_20d": main20,
        "main_net_flow_20d_text": _money(main20),
        "target_low": target_low,
        "target_high": target_high,
        "target_avg": target_avg,
        "forecast_institutions": forecast_institutions,
        "target_source": "机构一致预期" if target_low or target_high or target_avg else "",
        "source": f"{quote.get('quote_source') or 'VSignals行情'} + 腾讯资金流",
    }


def collect_report_facts(symbol: str, detail: dict | None = None) -> dict:
    """拉取并计算报告模块需要的结构化事实。"""
    detail = detail or {}
    snapshot = get_westock_snapshot(symbol)
    fund_flow = get_westock_fund_flow(symbol)
    rating = get_westock_rating(symbol)
    if not rating:
        rating = {k: v for k, v in snapshot.items() if k.startswith("Target") or k.startswith("Rating") or k == "ForecastInstitutions"}
    canonical = build_report_snapshot(symbol, snapshot=snapshot, fund_flow=fund_flow)
    if canonical.get("pe") is not None:
        snapshot["PE_TTM"] = canonical["pe"]
    if canonical.get("main_net_flow_20d") is not None:
        fund_flow["MainNetFlow20D"] = canonical["main_net_flow_20d"]

    report_period = _latest_report_period()
    income = get_westock_finance_statement(symbol, "lrb", report_period)
    if not income:
        income = get_westock_finance_statement(symbol, "lrb")
    prior_income = {}
    normalized_report_date = income.get("EndDate") if str(income.get("EndDate", ""))[5:10] in {"03-31", "06-30", "09-30", "12-31"} else report_period
    prior_date = _same_period_last_year(normalized_report_date)
    if prior_date:
        prior_income = get_westock_finance_statement(symbol, "lrb", prior_date)
    balance = get_westock_finance_statement(symbol, "zcfzb", normalized_report_date)
    cash_flow = get_westock_finance_statement(symbol, "xjllb", normalized_report_date)

    revenue_yoy = _yoy(
        income.get("TotalOperatingRevenue_Q") or income.get("TotalOperatingRevenue"),
        prior_income.get("TotalOperatingRevenue_Q") or prior_income.get("TotalOperatingRevenue"),
    )
    profit_yoy = _yoy(
        income.get("NPParentCompanyOwners_Q") or income.get("NPParentCompanyOwners"),
        prior_income.get("NPParentCompanyOwners_Q") or prior_income.get("NPParentCompanyOwners"),
    )

    net_profit_q = _num(income.get("NPParentCompanyOwners_Q") or income.get("NPParentCompanyOwners"))
    ocf_q = _num(cash_flow.get("NetOperateCashFlow_Q") or cash_flow.get("NetOperateCashFlow"))
    cash_profit_ratio = ocf_q / net_profit_q if net_profit_q not in (None, 0) and ocf_q is not None else None

    total_assets = _num(balance.get("TotalAssets"))
    total_liability = _num(balance.get("TotalLiability"))
    debt_ratio = total_liability / total_assets * 100 if total_assets not in (None, 0) and total_liability is not None else None

    kline = detail.get("chart_data")
    if not kline:
        kline_result = get_kline_data(symbol, period="day", count=250)
        kline = kline_result.get("chart_data", [])

    return {
        "snapshot": snapshot,
        "fund_flow": fund_flow,
        "market_snapshot": canonical,
        "rating": rating,
        "income": income,
        "prior_income": prior_income,
        "balance": balance,
        "cash_flow": cash_flow,
        "finance_metrics": {
            "revenue_yoy": revenue_yoy,
            "profit_yoy": profit_yoy,
            "cash_profit_ratio": cash_profit_ratio,
            "debt_ratio": debt_ratio,
            "report_date": normalized_report_date,
            "revenue_q": income.get("TotalOperatingRevenue_Q") or income.get("TotalOperatingRevenue"),
            "profit_q": income.get("NPParentCompanyOwners_Q") or income.get("NPParentCompanyOwners"),
            "ocf_q": cash_flow.get("NetOperateCashFlow_Q") or cash_flow.get("NetOperateCashFlow"),
            "receivable": balance.get("BillAccReceivable"),
            "inventory": balance.get("Inventories"),
        },
        "news": get_westock_news(symbol, limit=10),
        "notices": get_westock_notices(symbol, limit=8),
        "reports": get_westock_reports(symbol, limit=8),
        "financial_risk": get_financial_risk(symbol),
        "kline": kline,
    }


def build_highlights_and_risks(
    symbol: str,
    detail: dict | None = None,
    include_llm: bool = True,
) -> dict:
    facts = collect_report_facts(symbol, detail)
    m = facts["finance_metrics"]
    snapshot = facts["snapshot"]
    rating = facts["rating"]
    # Raw snapshot/flow use EndDate, not date. Keep each source's actual as-of date.
    snapshot["date"] = snapshot.get("EndDate") or snapshot.get("date")
    flow_date = facts["fund_flow"].get("EndDate") or facts["fund_flow"].get("date")
    try:
        from app.services.broker_research_service import fetch_broker_reports
        coverage = fetch_broker_reports(symbol, (facts.get("market_snapshot") or {}).get("name") or symbol)
        facts["reports"] = [dict(item, time=item.get("date"), tzpj=item.get("rating"))
                            for item in sorted(coverage.get("reports") or [], key=lambda item: item.get("date") or "", reverse=True)]
    except Exception as exc:
        # Never present unbounded legacy reports as recent coverage.
        facts["reports"] = []
        print(f"[ReportData] Recent broker coverage unavailable: {exc}")

    highlights: list[dict] = []
    risks: list[dict] = []

    if m["revenue_yoy"] is not None and m["revenue_yoy"] > 0:
        _append_unique(highlights, _event_item(
            title="收入保持增长",
            desc=f"{m['report_date'] or '最新报告期'}营业总收入{_money(m['revenue_q'])}，同比{_pct(m['revenue_yoy'])}；说明主业规模仍在扩张。",
            icon="📈",
            category="业绩基本面",
            source="财务报表",
            date=m.get("report_date"),
            level="亮点",
        ))
    if m["profit_yoy"] is not None and m["profit_yoy"] > 0:
        _append_unique(highlights, _event_item(
            title="归母净利继续改善",
            desc=f"归母净利润{_money(m['profit_q'])}，同比{_pct(m['profit_yoy'])}；盈利端保持正增长。",
            icon="💰",
            category="业绩基本面",
            source="财务报表",
            date=m.get("report_date"),
            level="亮点",
        ))
    if m["cash_profit_ratio"] is not None and m["cash_profit_ratio"] >= 1:
        _append_unique(highlights, _event_item(
            title="经营现金流覆盖利润",
            desc=f"经营现金流{_money(m['ocf_q'])}，约为归母净利的{m['cash_profit_ratio']:.1f}倍，利润现金含量较好。",
            icon="💧",
            category="业绩基本面",
            source="现金流量表",
            date=m.get("report_date"),
            level="亮点",
        ))

    target_avg = _num(rating.get("TargetPriceAvg") or snapshot.get("TargetPriceAvg"))
    target_min = _num(rating.get("TargetPriceMin") or snapshot.get("TargetPriceMin"))
    target_max = _num(rating.get("TargetPriceMax") or snapshot.get("TargetPriceMax"))
    rating_buy = _num(rating.get("RatingBuyCnt") or snapshot.get("RatingBuyCnt"), 0)
    if target_avg or rating_buy:
        target_text = f"目标价均值¥{target_avg:.2f}" if target_avg else "暂无目标价均值"
        range_text = f"，区间¥{target_min:.2f}-¥{target_max:.2f}" if target_min and target_max else ""
        _append_unique(highlights, _event_item(
            title="机构预期仍有支撑",
            desc=f"{target_text}{range_text}；买入评级{int(rating_buy or 0)}家，可作为中长期估值锚参考。",
            icon="🏦",
            category="机构看法",
            source="一致预期",
            date=snapshot.get("EndDate") or snapshot.get("date"),
            level="亮点",
        ))

    for item in facts["reports"][:2]:
        title = item.get("title", "")
        if title:
            _append_unique(highlights, _event_item(
                title="近期研报覆盖",
                desc=f"{title}；评级：{item.get('tzpj') or '未披露'}。",
                icon="📄",
                category="机构看法",
                source="研报",
                date=item.get("time"),
                level="亮点",
            ), max_len=4)

    positive_words = ("改革", "增长", "分红", "回购", "中标", "突破", "合作", "放量稳价", "稳健")
    for news in facts["news"]:
        title = news.get("title", "")
        if title and any(word in title for word in positive_words):
            _append_unique(highlights, _event_item(
                title="近期事件催化",
                desc=f"{title}（{news.get('src') or '新闻'}）。",
                icon="📰",
                category="消息政策",
                source=news.get("src") or "腾讯新闻",
                date=news.get("time"),
                level="亮点",
            ), max_len=4)

    if m["profit_yoy"] is not None and m["revenue_yoy"] is not None and m["profit_yoy"] + 5 < m["revenue_yoy"]:
        _append_unique(risks, _event_item(
            title="利润增速弱于收入",
            desc=f"收入同比{_pct(m['revenue_yoy'])}，归母净利同比{_pct(m['profit_yoy'])}，利润弹性弱于收入端。",
            icon="📉",
            category="业绩基本面",
            source="财务报表",
            date=m.get("report_date"),
            level="风险",
        ))
    if m["cash_profit_ratio"] is not None and m["cash_profit_ratio"] < 0.8:
        _append_unique(risks, _event_item(
            title="现金流覆盖偏弱",
            desc=f"经营现金流约为归母净利的{m['cash_profit_ratio']:.1f}倍，需关注利润兑现质量。",
            icon="💸",
            category="业绩基本面",
            source="现金流量表",
            date=m.get("report_date"),
            level="风险",
        ))

    pe = _num(snapshot.get("PE_TTM"))
    chg60 = _num(snapshot.get("Chg60D"))
    main20 = _num(facts["fund_flow"].get("MainNetFlow20D") or snapshot.get("MainNetFlow20D"))
    if pe is not None and pe > 40:
        _append_unique(risks, _event_item(title="估值水平偏高", desc=f"当前PE(TTM)约{pe:.1f}x，对后续业绩兑现要求较高。", icon="📊", category="机构看法", source="行情估值", date=snapshot.get("date"), level="风险"))
    if chg60 is not None and chg60 < -10:
        _append_unique(risks, _event_item(title="阶段走势承压", desc=f"近60日涨跌幅{_pct(chg60)}，短期风险偏好仍需修复。", icon="📉", category="技术资金面", source="行情快照", date=snapshot.get("date"), level="风险"))
    if main20 is not None and main20 < 0:
        _append_unique(risks, _event_item(title="主力资金阶段流出", desc=f"20日主力净流出{_money(main20)}，筹码面仍有扰动。", icon="💸", category="技术资金面", source="资金流", date=flow_date, level="风险"))

    for p in (facts["financial_risk"].get("perspectives") or []):
        details = p.get("details") or []
        if not details:
            continue
        latest = sorted(details, key=lambda x: (str(x.get("year", "")), int(x.get("level") or 0)), reverse=True)[0]
        level = int(latest.get("level") or 0)
        if level >= 4:
            _append_unique(risks, _event_item(
                title=p.get("name", "财务风险"),
                desc=_clean_text(latest.get("description"), 150),
                icon="⚠️",
                category="财务风险",
                source="VSignals 财务风险扫描",
                date=latest.get("year"),
                level="风险",
            ), max_len=4)

    if not highlights:
        _append_unique(highlights, _event_item(title="近期信息平稳", desc="财报、公告与新闻暂未识别出明确的新增催化，建议继续跟踪后续披露。", icon="ℹ️", category="消息政策", source="综合扫描", level="中性"))
    if not risks:
        _append_unique(risks, _event_item(title="风险扫描未见重大异常", desc="当前财务、公告与行情数据未识别出高优先级风险项。", icon="✅", category="财务风险", source="VSignals 财务风险扫描", level="低风险"))

    financial_risk_summary = build_financial_risk_scan(symbol, facts)
    if include_llm:
        risks, financial_risk_summary = refine_risks_with_industry_llm(symbol, facts, risks, financial_risk_summary)

    return {
        "highlights": highlights[:3],
        "risks": risks[:3],
        "financial_risk_summary": financial_risk_summary,
        "facts": facts,
    }


def refine_risks_with_industry_llm(symbol: str, facts: dict, raw_risks: list[dict], financial_risk_summary: dict) -> tuple[list[dict], dict]:
    """使用 SenseNova LLM 结合股票所在行业的基本属性（如白酒存货增值属性、金融券商杠杆属于表内扩表常态等）对通用规则扫描的风险点进行行业辨析与修正。"""
    import json
    from openai import OpenAI
    import config

    snapshot = facts.get("snapshot") or get_westock_snapshot(symbol) or {}
    name = snapshot.get("name") or symbol
    industry = snapshot.get("industry") or snapshot.get("sector") or snapshot.get("industry_name")
    industry = industry or "通用行业"

    risk_descs = [f"- 【{r.get('title')}】: {r.get('desc')}" for r in raw_risks if r.get('title')]
    scan_items = [f"- 【{it.get('name')}】: {it.get('description')}" for it in financial_risk_summary.get("items", [])[:4] if it.get('name')]
    if not scan_items:
        fr = (facts or {}).get("financial_risk") or get_financial_risk(symbol) or {}
        for p in (fr.get("perspectives") or []):
            p_name = p.get("name") or "财务预警"
            for d in (p.get("details") or []):
                if d.get("description"):
                    scan_items.append(f"- 【{p_name}】: {_clean_text(d.get('description'), 120)}")
        scan_items = scan_items[:4]

    prompt = f"""你是西部证券的高级行业研究员与风控专家。VSignals 通用规则扫描得出以下关于【{name}（{symbol}）】（所属行业：{industry}）的风险预警。

通用规则扫描结果：
{chr(10).join(risk_descs) if risk_descs else '规则扫描未见显性高风险'}
{chr(10).join(scan_items) if scan_items else ''}

请结合【{industry}】行业的商业模式与会计基本特征（例如：“高端白酒基酒/成品酒存货越存越香具有增值属性并非工业滞销”、“金融/券商高资产负债率系表内撮合经营与做市扩表常态”、“房企合同负债系预收期房款并非坏账危机”等），对风险点进行行业辨析与修正。

请以 JSON 格式输出修正结果：
```json
{{
  "industry_insights": "一句话行业风控辨析（如：白酒行业存货主要系陈化基酒，具备增值属性；金融杠杆系表内做市正常扩表）",
  "refined_risks": [
    {{
      "title": "符合行业特征的风险点标题",
      "desc": "结合行业特征辨析后的专业风险描述与投顾提醒（50-70字）"
    }}
  ]
}}
```
请只输出纯 JSON，不要有多余说明。"""

    try:
        api_key = config.get_next_sensenova_key(0)
        client = OpenAI(base_url=config.OPENAI_API_BASE, api_key=api_key)
        resp = client.chat.completions.create(
            model=config.MODEL_NAME,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=800,
            temperature=0.2,
        )
        content = (resp.choices[0].message.content or "").strip()
        start = content.find('{')
        end = content.rfind('}')
        if start != -1 and end != -1:
            json_str = content[start:end+1]
            data = json.loads(json_str)
        else:
            data = {}

        insights = data.get("industry_insights") or data.get("industry_note") or data.get("industry_analysis") or data.get("insights")
        refined = data.get("refined_risks") or data.get("risks") or []

        if refined:
            new_risks = []
            for i, r in enumerate(refined[:3]):
                old_icon = raw_risks[i].get("icon", "⚠️") if i < len(raw_risks) else "⚠️"
                old_cat = raw_risks[i].get("category", "行业风控") if i < len(raw_risks) else "行业风控"
                new_risks.append(_event_item(
                    title=r.get("title") or "行业特色风控",
                    desc=r.get("desc") or "结合行业特征分析说明",
                    icon=old_icon,
                    category=old_cat,
                    source=f"LLM 行业辨析 ({industry})",
                    level="风险",
                ))
            raw_risks = new_risks

        if not insights and refined:
            insights = f"已结合{industry}行业特征完成通用扫描辨析（如资产/存货/负债属性重估）。"

        if insights:
            financial_risk_summary["industry_insights"] = insights
    except Exception as e:
        print(f"[LLM Industry Risk Refine Error] {e}")

    return raw_risks, financial_risk_summary


def build_top5(symbol: str, detail: dict | None = None, facts: dict | None = None) -> list[dict]:
    facts = facts or collect_report_facts(symbol, detail)
    m = facts["finance_metrics"]
    snapshot = facts["snapshot"]
    items: list[dict] = []

    for p in (facts["financial_risk"].get("perspectives") or []):
        details = p.get("details") or []
        if not details:
            continue
        latest = sorted(details, key=lambda x: (int(x.get("level") or 0), str(x.get("year", ""))), reverse=True)[0]
        level = "重点关注" if int(latest.get("level") or 0) >= 5 else "中等关注"
        _append_unique(items, {
            "title": f"{p.get('name', '财务风险')} — {_clean_text(latest.get('description'), 72)}",
            "level": level,
        }, max_len=3)

    if m["profit_yoy"] is not None and m["revenue_yoy"] is not None and m["profit_yoy"] + 5 < m["revenue_yoy"]:
        _append_unique(items, {
            "title": f"利润弹性不足 — 收入同比{_pct(m['revenue_yoy'])}，归母净利同比{_pct(m['profit_yoy'])}",
            "level": "重点关注",
        }, max_len=5)

    pe = _num(snapshot.get("PE_TTM"))
    if pe is not None and pe > 35:
        _append_unique(items, {
            "title": f"估值消化压力 — PE(TTM){pe:.1f}x，需持续业绩增长支撑",
            "level": "中等关注",
        }, max_len=5)

    main20 = _num(facts["fund_flow"].get("MainNetFlow20D") or snapshot.get("MainNetFlow20D"))
    if main20 is not None and main20 < 0:
        _append_unique(items, {
            "title": f"资金面承压 — 20日主力净流出{_money(main20)}",
            "level": "中等关注",
        }, max_len=5)

    event_words = ("起诉", "黑名单", "调查", "处罚", "减持", "回购", "分红", "改革", "提价", "中标", "合作", "股东会", "业绩")
    for news in facts.get("news", [])[:6]:
        title = news.get("title") or ""
        if not title:
            continue
        if any(word in title for word in event_words) or news.get("importance"):
            _append_unique(items, {
                "title": f"近期新闻 — {_clean_text(title, 60)}（{news.get('src') or '腾讯新闻'}，{news.get('time') or '--'}）",
                "level": "重点关注" if news.get("importance") else "中等关注",
            }, max_len=5)

    if len(items) < 5:
        target_avg = _num(facts["rating"].get("TargetPriceAvg") or snapshot.get("TargetPriceAvg"))
        price = _num(snapshot.get("ClosePrice"))
        if target_avg and price:
            upside = (target_avg - price) / price * 100
            _append_unique(items, {
                "title": f"目标价锚定 — 机构目标价均值¥{target_avg:.2f}，较现价空间{_pct(upside)}",
                "level": "中等关注",
            }, max_len=5)

    while len(items) < 5:
        _append_unique(items, {
            "title": "后续披露跟踪 — 继续关注财报、公告、资金流与行业景气变化",
            "level": "中等关注",
        }, max_len=5)
        break
    return items[:5]


def _price_levels(kline: list, snapshot: dict) -> dict:
    price = _num(snapshot.get("ClosePrice"))
    closes = [_num(row[2]) for row in kline if len(row) >= 3]
    highs = [_num(row[4]) for row in kline if len(row) >= 5]
    lows = [_num(row[3]) for row in kline if len(row) >= 4]
    closes = [x for x in closes if x is not None]
    highs = [x for x in highs if x is not None]
    lows = [x for x in lows if x is not None]
    if price is None and closes:
        price = closes[-1]
    if not price:
        price = 0

    recent_lows = lows[-20:] or [price * 0.95]
    recent_highs = highs[-20:] or [price * 1.05]
    support = min(recent_lows)
    resistance = max(recent_highs)
    high60 = max(highs[-60:] or recent_highs)
    low60 = min(lows[-60:] or recent_lows)
    atr_proxy = (sum((h - l) for h, l in zip(highs[-14:], lows[-14:])) / max(len(highs[-14:]), 1)) if highs and lows else price * 0.03
    return {"price": price, "support": support, "resistance": resistance, "high60": high60, "low60": low60, "atr": atr_proxy}


def _rsi_from_kline(kline: list, period: int = 14) -> float | None:
    closes = [_num(row[2]) for row in kline if len(row) >= 3]
    closes = [x for x in closes if x is not None]
    if len(closes) <= period:
        return None
    gains: list[float] = []
    losses: list[float] = []
    for prev, cur in zip(closes[-period - 1:-1], closes[-period:]):
        diff = cur - prev
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 1)


def _cached_finance_metrics(detail: dict | None) -> dict:
    detail = detail or {}
    metrics = (detail.get("report_facts") or {}).get("finance_metrics") or {}
    return {
        "revenue_yoy": _num(metrics.get("revenue_yoy")),
        "profit_yoy": _num(metrics.get("profit_yoy")),
        "cash_profit_ratio": _num(metrics.get("cash_profit_ratio")),
        "debt_ratio": _num(metrics.get("debt_ratio")),
    }


def build_llm_investment_strategy(symbol: str, name: str, facts: dict, strategy: dict) -> str:
    """使用 SenseNova LLM 结合【短期靠情绪、中期靠叙事、长期靠业绩】的投研逻辑生成持股策略，严禁输出具体价格与目标位。"""
    from openai import OpenAI
    import config

    short = strategy.get("short") or {}
    long_strat = strategy.get("long") or {}
    band = strategy.get("band") or {}

    prompt = f"""你是合规、专业的证券投顾策略专家。请遵循【短期靠情绪、中期靠叙事、长期靠业绩】的核心投研逻辑，为【{name or symbol}（{symbol}）】撰写一份明确的【结合短中长期的持股与投资策略结论】。

【短线与资金情绪】: {short.get('dir')}，评估：{short.get('eval')}
【基本面与估值叙事】: {long_strat.get('dir')}，估值锚点：{long_strat.get('anchor')}，逻辑：{long_strat.get('logic')}
【推荐总体仓位】: {band.get('pos')}

严格合规要求：
1. **绝对严禁包含任何具体的股票价格数字、第一目标位、第二目标位、支撑位、止损位等点位数字**（不要出现任何类似¥108.72、¥152.00、第一目标位等价格字眼）。
2. 从投研本质定位短中长期：
   - **短期（1-4周·情绪与动能）**：围绕情绪热度、资金动能与量价配合阐述策略；
   - **中期（3-6月·叙事与催化）**：围绕行业景气度、政策与题材叙事阐述策略；
   - **长期（1年以上·基本面与业绩）**：围绕企业盈利质量、归母净利润与核心基本面阐述策略。
3. **文本中严禁出现 ** 或 *** 等 Markdown 星号标点符号**。

请直接输出结论（180-260字），格式如下：
【综合持有结论】：【明确操作指令，如：建议中线持股/逢高控仓/维持底仓观望】+ 总结持股态度。
【短中长期持股节奏】：
- 短期（1-4周·情绪与动能）：关注情绪与资金量价动能，描述短线跟随与防范回调节奏。
- 中期（3-6月·叙事与催化）：结合行业景气度与主题叙事，描述中线持仓与轮动节奏。
- 长期（1年以上·基本面与业绩）：关注盈利能力与业绩兑现，描述长线配置价值。
- 仓位与风控纪律：建议总体仓位控制在 {band.get('pos')} 左右，防范情绪过热或基本面下行风险。"""

    try:
        api_key = config.get_next_sensenova_key(0)
        client = OpenAI(base_url=config.OPENAI_API_BASE, api_key=api_key)
        resp = client.chat.completions.create(
            model=config.MODEL_NAME,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=500,
            temperature=0.2,
            extra_body={"thinking": {"type": "disabled"}, "reasoning_effort": "none"},
        )
        content = (resp.choices[0].message.content or "").strip()
        if content:
            return content.replace("***", "").replace("**", "").replace("###", "").replace("##", "").replace("#", "").strip()
    except Exception as exc:
        print(f"[Strategy LLM Conclusion Error] {exc}")

    return (
        f"【综合持有结论】：【{short.get('dir')}】结合中期行业叙事与长期基本面，建议整体仓位控制在 {band.get('pos')}。\n"
        f"【短中长期持股节奏】：\n"
        f"- 短期（1-4周·情绪与动能）：重点观察市场情绪与主力资金量价配合，防范短线剧烈波动与情绪回退风险。\n"
        f"- 中期（3-6月·叙事与催化）：关注行业景气度改善与主题催化落地，把握估值修复与结构性轮动机会。\n"
        f"- 长期（1年以上·基本面与业绩）：以归母净利润与经营现金流为核心锚点，等待基本面业绩拐点持续兑现。\n"
        f"- 仓位与风控纪律：建议保持 {band.get('pos')} 的合理仓位，严格执行仓位管理纪律。"
    )


def build_strategy(symbol: str, detail: dict | None = None, facts: dict | None = None) -> dict:
    facts = facts or collect_report_facts(symbol, detail)
    snapshot = facts["snapshot"]
    m = facts["finance_metrics"]
    levels = _price_levels(facts["kline"], snapshot)
    price = levels["price"]
    support = levels["support"]
    resistance = levels["resistance"]
    atr = levels["atr"]

    macd = _num(snapshot.get("MACD"))
    rsi = _num(snapshot.get("RSI"))
    if rsi is None:
        rsi = _rsi_from_kline(facts.get("kline") or [])
    chg20 = _num(snapshot.get("Chg20D"))
    main20 = _num(facts["fund_flow"].get("MainNetFlow20D") or snapshot.get("MainNetFlow20D"))

    bearish = sum([macd is not None and macd < 0, rsi is not None and rsi < 45, chg20 is not None and chg20 < -5, main20 is not None and main20 < 0])
    bullish = sum([macd is not None and macd > 0, rsi is not None and rsi > 55, chg20 is not None and chg20 > 5, main20 is not None and main20 > 0])
    if bullish >= 2 and bullish > bearish:
        short_dir = "偏强，量价与动能占优"
        short_eval = f"MACD{_metric(macd, 2)}、RSI{_metric(rsi)}，近20日涨跌幅{_pct(chg20)}；若成交量继续配合，可沿短期均线持有。"
        warning = "若跌破支撑位且主力资金转负，应降低短线仓位。"
    elif bearish >= 2:
        short_dir = "偏弱，等待止跌确认"
        short_eval = f"MACD{_metric(macd, 2)}、RSI{_metric(rsi)}，近20日涨跌幅{_pct(chg20)}；短线仍需等待缩量企稳或资金回流。"
        warning = "等待缩量止跌K线、放量站回压力区或主力资金回流信号。"
    else:
        short_dir = "震荡，区间内观察"
        short_eval = f"当前价格¥{price:.2f}处于¥{support:.2f}-¥{resistance:.2f}区间，趋势信号未形成明显单边。"
        warning = "区间策略为主，突破或跌破关键价位后再调整仓位。"

    target_avg = _num(facts["rating"].get("TargetPriceAvg") or snapshot.get("TargetPriceAvg"))
    target_min = _num(facts["rating"].get("TargetPriceMin") or snapshot.get("TargetPriceMin"))
    target_max = _num(facts["rating"].get("TargetPriceMax") or snapshot.get("TargetPriceMax"))
    pe = _num(snapshot.get("PE_TTM"))
    rev_yoy = m["revenue_yoy"]
    profit_yoy = m["profit_yoy"]
    growth_ok = (rev_yoy or 0) > 0 and (profit_yoy or 0) > 0
    long_dir = "震荡向上，关注业绩兑现" if growth_ok else "震荡分化，等待基本面确认"
    long_logic = f"收入同比{_pct(rev_yoy)}，归母净利同比{_pct(profit_yoy)}，经营现金流/净利约{m['cash_profit_ratio']:.1f}倍。" if m["cash_profit_ratio"] is not None else f"收入同比{_pct(rev_yoy)}，归母净利同比{_pct(profit_yoy)}。"
    anchor = f"PE(TTM){pe:.1f}x" if pe else "--"
    if target_avg:
        target = f"¥{target_min:.2f} - ¥{target_max:.2f}，均值¥{target_avg:.2f}" if target_min and target_max else f"¥{target_avg:.2f}"
    else:
        target = "暂无一致目标价"
    long_eval = f"{long_logic} 中长期需要同时观察业绩增速、估值消化和行业景气度。"

    buy_low = max(0, support - atr * 0.3)
    buy_high = support + atr * 0.4
    target1_low = resistance
    target1_high = resistance + atr * 0.8
    target2_low = max(levels["high60"], resistance + atr)
    target2_high = target2_low + atr
    stop = max(0, support - atr * 0.8)
    base_pos = "20-30%" if bearish >= 2 else "30-40%" if bullish >= 2 else "20-35%"
    rhythm = f"①¥{buy_low:.2f}-¥{buy_high:.2f}试探建仓；②放量站上¥{resistance:.2f}加仓；③跌破¥{stop:.2f}执行止损或降仓。"

    strategy_data = {
        "short": {
            "eval": short_eval,
            "dir": short_dir,
            "support": f"¥{support:.2f}",
            "resistance": f"¥{resistance:.2f}",
            "signal": f"MACD {_metric(macd, 2)} / RSI {_metric(rsi)} / 20日涨跌幅 {_pct(chg20)} / 20日主力净流 {_money(main20)}",
            "warning": warning,
        },
        "long": {
            "eval": long_eval,
            "dir": long_dir,
            "logic": long_logic,
            "anchor": anchor,
            "target": target,
        },
        "band": {
            "buy": f"¥{buy_low:.2f} - ¥{buy_high:.2f}",
            "target1": f"¥{target1_low:.2f} - ¥{target1_high:.2f}",
            "target2": f"¥{target2_low:.2f} - ¥{target2_high:.2f}",
            "stop": f"¥{stop:.2f}",
            "pos": base_pos,
            "rhythm": rhythm,
        },
    }
    sec_name = (facts.get("market_snapshot") or {}).get("name") or symbol
    strategy_data["conclusion"] = build_llm_investment_strategy(symbol, sec_name, facts, strategy_data)
    return strategy_data


def build_market_data(symbol: str, snapshot: dict, fund_flow: dict, market_trend: dict, strategy: dict) -> dict:
    index_chg = _num(market_trend.get("ChangePCT"))
    index_vol = _num(market_trend.get("TurnoverValue"))
    main20 = _num(fund_flow.get("MainNetFlow20D") or snapshot.get("MainNetFlow20D"))
    sw1 = snapshot.get("SW1Name") or "核心行业"
    sw2 = snapshot.get("SW2Name") or sw1
    if index_chg is None:
        trend = "大盘快照暂不可用，当前以个股量价和资金流作为仓位参考。"
        control = "5成"
    elif index_chg >= 1:
        trend = f"上证指数涨幅{_pct(index_chg)}，成交额约{_money(index_vol)}，市场风险偏好回升，可适度提高进攻仓。"
        control = "6-7成"
    elif index_chg <= -1:
        trend = f"上证指数跌幅{_pct(index_chg)}，成交额约{_money(index_vol)}，市场处于调整阶段，优先控制回撤。"
        control = "3-4成"
    else:
        trend = f"上证指数变动{_pct(index_chg)}，成交额约{_money(index_vol)}，市场处于震荡轮动状态，适合区间和结构性机会。"
        control = "4-6成"

    if main20 is not None:
        flow_desc = f" 个股20日主力净流{_money(main20)}，"
        flow_desc += "资金面偏谨慎。" if main20 < 0 else "资金面有一定承接。"
        trend += flow_desc

    short_dir = (strategy.get("short") or {}).get("dir", "")
    if "偏弱" in short_dir:
        main_pos = "1-2成"
    elif "偏强" in short_dir:
        main_pos = "3-4成"
    else:
        main_pos = "2-3成"

    return {
        "trend": trend,
        "main1": sw1,
        "main2": sw2,
        "defense": "高股息 / 现金流稳定资产",
        "position_control": control,
        "position_ai": main_pos,
        "position_dividend": "2-3成",
        "add_condition": f"放量站上{(strategy.get('short') or {}).get('resistance', '--')}且20日主力资金转正，再考虑提高进攻仓位。",
    }


def _vsignals_client():
    try:
        from vsignals_client import VSignalsClient

        return VSignalsClient()
    except Exception as e:
        print(f"[ReportData] VSignals client unavailable: {e}")
        return None


def _vsignals_get(path: str, params: dict | None = None) -> dict:
    client = _vsignals_client()
    if not client:
        return {}
    try:
        res = client.get(path, params or {})
        if res.get("code") == 200:
            return res.get("data") or {}
    except Exception as e:
        print(f"[ReportData] VSignals GET {path} failed: {e}")
    return {}


def _vsignals_post(path: str, payload: dict | None = None) -> dict:
    client = _vsignals_client()
    if not client:
        return {}
    try:
        res = client.post(path, payload or {})
        if res.get("code") == 200:
            return res.get("data") or {}
    except Exception as e:
        print(f"[ReportData] VSignals POST {path} failed: {e}")
    return {}


def _vsignals_industry_context(symbol: str) -> dict:
    marketdata = _cached_value(
        f"marketdata:{symbol}",
        180,
        lambda: _vsignals_get("/inner_api/v1.0/stock/marketdata", {"secuCode": symbol}),
    )
    company = _cached_value(
        f"company:{symbol}",
        600,
        lambda: _vsignals_get(f"/inner_api/v1.0/companies/{symbol}"),
    )
    industry = marketdata.get("industry") or company.get("industry") or []
    sw1 = industry[0] if len(industry) > 0 else {}
    sw2 = industry[1] if len(industry) > 1 else sw1
    sw3 = industry[-1] if industry else {}
    return {
        "marketdata": marketdata,
        "company": company,
        "industry": industry,
        "sw1": sw1,
        "sw2": sw2,
        "sw3": sw3,
    }


def _vsignals_style_context() -> dict:
    frame = _cached_value(
        "style_analysis:table_frame",
        300,
        lambda: _vsignals_get("/inner_api/v1.0/style_analysis/table_frame"),
    )
    rows = frame.get("rows") or []
    values = frame.get("values") or []
    pairs = []
    for idx, row in enumerate(rows):
        vals = values[idx] if idx < len(values) and isinstance(values[idx], list) else []
        pairs.append({
            "name": unquote(str(row.get("name") or "")),
            "size": vals[0] if len(vals) > 0 else "",
            "growth_value": vals[1] if len(vals) > 1 else "",
        })
    overall = next((x for x in pairs if "总体风格偏向" in x["name"]), pairs[-1] if pairs else {})
    return {
        "overall_size": overall.get("size") or "",
        "overall_growth_value": overall.get("growth_value") or "",
        "rows": pairs,
        "industry_allocation": _vsignals_industry_allocation(),
        "index_rank": _vsignals_index_rank(),
    }


def _score_from_ranking_item(item: dict) -> float | None:
    target = item.get("colorExplanationTarget") or {}
    return _num(target.get("score"))


def _cell_value(cell: Any) -> Any:
    if isinstance(cell, dict):
        if "value" in cell:
            return cell.get("value")
        if "v" in cell:
            return cell.get("v")
        return cell.get("name")
    return cell


def _cell_label(cell: Any) -> str:
    if isinstance(cell, dict):
        if cell.get("name"):
            return str(cell.get("name"))
        links = cell.get("linkArr")
        if isinstance(links, list):
            return "、".join(str(x.get("name") or "") for x in links if isinstance(x, dict) and x.get("name"))
        if "v" in cell:
            return str(cell.get("v"))
    return "" if cell is None else str(cell)


def _vsignals_industry_allocation() -> dict:
    data = _cached_value("industry_allocation:3M", 300, lambda: _vsignals_get("/inner_api/v1.0/Industry_allocation/table", {
        "unitKey": "frame_table_sw1",
        "type": "frame_table_sw1",
        "dateRange": "3M",
        "page": 1,
        "size": 50,
        "sortField": "",
        "code": "",
    }))
    rows = data.get("rows") or []
    values = data.get("values") or []
    industries = []
    for idx, row in enumerate(rows):
        vals = values[idx] if idx < len(values) and isinstance(values[idx], list) else []
        rise = _num(_cell_value(vals[0])) if len(vals) > 0 else None
        positive_count = _num(_cell_value(vals[1])) if len(vals) > 1 else None
        signal_cells = vals[2:11] if len(vals) > 2 else []
        positive_signals = [
            name for name, cell in zip(
                ["盈利框架", "一致预期", "资本支出周期", "投融资", "估值体系", "基金持仓", "股价周期", "顶/底部框架", "微观结构"],
                signal_cells,
            )
            if isinstance(cell, dict) and cell.get("v") == "正面"
        ]
        industries.append({
            "rank": idx + 1,
            "code": row.get("code"),
            "name": row.get("name"),
            "rise_fall": rise,
            "positive_count": int(positive_count) if positive_count is not None else None,
            "positive_signals": positive_signals,
        })
    return {
        "date": data.get("date"),
        "total": data.get("total"),
        "industries": industries,
    }


def _vsignals_index_rank() -> dict:
    data = _cached_value("index_rank:market_review", 300, lambda: _vsignals_get("/inner_api/v1.0/index/market_review/index_rank_table", {
        "page": 1,
        "size": 50,
    }))
    rows = data.get("rows") or []
    values = data.get("values") or []
    items = []
    for idx, row in enumerate(rows):
        vals = values[idx] if idx < len(values) and isinstance(values[idx], list) else []
        items.append({
            "rank": idx + 1,
            "code": row.get("code"),
            "name": row.get("name"),
            "labels": _cell_label(vals[0]) if len(vals) > 0 else "",
            "consensus_profit_yoy": _num(_cell_value(vals[1])) if len(vals) > 1 else None,
            "forecast_pe": _num(_cell_value(vals[2])) if len(vals) > 2 else None,
            "weekly_change": _num(_cell_value(vals[3])) if len(vals) > 3 else None,
            "price_to_ma120": _num(_cell_value(vals[4])) if len(vals) > 4 else None,
        })
    return {
        "date": data.get("date"),
        "items": items,
    }


def _parse_vsignals_business(data: dict, kind: str, limit: int = 6) -> dict:
    years = [str(x) for x in (data.get("rows") or [])]
    columns = data.get("columns") or []
    values = data.get("values") or []
    if not years or not columns or not values:
        return {"kind": kind, "years": years, "items": [], "latest_year": years[-1] if years else ""}

    latest_idx = len(years) - 1
    items = []
    # VSignals 实际返回 values 按年份排列：values[year_idx].income[column_idx]
    if len(values) == len(years):
        for col_idx, col in enumerate(columns):
            series = []
            for year_idx, year in enumerate(years):
                year_values = values[year_idx] if isinstance(values[year_idx], dict) else {}
                income_list = year_values.get("income") or []
                yoy_list = year_values.get("incomeYOY") or []
                margin_list = year_values.get("grossProfitMargin") or []
                income = _num(income_list[col_idx]) if col_idx < len(income_list) else None
                series.append({
                    "year": year,
                    "income": income,
                    "income_yoy": _num(yoy_list[col_idx]) if col_idx < len(yoy_list) else None,
                    "gross_margin": _num(margin_list[col_idx]) if col_idx < len(margin_list) else None,
                })
            latest = series[latest_idx] if latest_idx < len(series) else {}
            items.append({
                "name": col.get("name") or str(col.get("id") or ""),
                "latest_income": latest.get("income"),
                "latest_income_yoy": latest.get("income_yoy"),
                "latest_gross_margin": latest.get("gross_margin"),
                "series": series,
            })
    else:
        # 文档示例中的另一种排列：values[column_idx].income[year_idx]
        for col_idx, col in enumerate(columns):
            col_values = values[col_idx] if col_idx < len(values) and isinstance(values[col_idx], dict) else {}
            incomes = col_values.get("income") or []
            yoys = col_values.get("incomeYOY") or []
            margins = col_values.get("grossProfitMargin") or []
            series = []
            for year_idx, year in enumerate(years):
                series.append({
                    "year": year,
                    "income": _num(incomes[year_idx]) if year_idx < len(incomes) else None,
                    "income_yoy": _num(yoys[year_idx]) if year_idx < len(yoys) else None,
                    "gross_margin": _num(margins[year_idx]) if year_idx < len(margins) else None,
                })
            latest = series[latest_idx] if latest_idx < len(series) else {}
            items.append({
                "name": col.get("name") or str(col.get("id") or ""),
                "latest_income": latest.get("income"),
                "latest_income_yoy": latest.get("income_yoy"),
                "latest_gross_margin": latest.get("gross_margin"),
                "series": series,
            })

    total = sum(_num(x.get("latest_income"), 0) or 0 for x in items)
    for item in items:
        income = _num(item.get("latest_income"))
        item["latest_share"] = income / total if income is not None and total else None
    items = sorted(items, key=lambda x: _num(x.get("latest_income"), 0) or 0, reverse=True)
    by_year = {}
    for year in years:
        year_items = []
        for item in items:
            point = next((x for x in item.get("series", []) if str(x.get("year")) == str(year)), {})
            income = _num(point.get("income"))
            year_items.append({
                "name": item.get("name"),
                "income": income,
                "income_yoy": point.get("income_yoy"),
                "gross_margin": point.get("gross_margin"),
            })
        year_total = sum(_num(x.get("income"), 0) or 0 for x in year_items)
        for year_item in year_items:
            income = _num(year_item.get("income"))
            year_item["share"] = income / year_total if income is not None and year_total else None
        year_items = sorted(year_items, key=lambda x: _num(x.get("income"), 0) or 0, reverse=True)
        by_year[str(year)] = {
            "year": str(year),
            "items": year_items[:limit],
            "total_income": year_total,
        }
    return {
        "kind": kind,
        "years": years,
        "tab_years": years[-3:][::-1],
        "latest_year": years[-1],
        "items": items[:limit],
        "total_income": total,
        "by_year": by_year,
    }


def _vsignals_business_composition(symbol: str) -> dict:
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="business-facts") as pool:
        product_future = pool.submit(_vsignals_get, f"/inner_api/v1.0/finance/{symbol}/data/business/1")
        region_future = pool.submit(_vsignals_get, f"/inner_api/v1.0/finance/{symbol}/data/business/2")
        product = product_future.result()
        region = region_future.result()
    return {
        "product": _parse_vsignals_business(product, "product"),
        "region": _parse_vsignals_business(region, "region"),
    }


def _statement_row_name(row: dict) -> str:
    raw = row.get("raw") or {}
    style = raw.get("fdmtItemStyle") or {}
    return str(style.get("name") or style.get("displayName") or "")


def _statement_row_values(row: dict) -> list[float | None]:
    raw = row.get("raw") or {}
    values = raw.get("data") or []
    return [_num(x) for x in values]


def _period_type(title: dict) -> str:
    period_type = str(title.get("reportDurationType") or "")
    if period_type:
        return period_type
    tip = str(title.get("tip") or "")
    if "一季" in tip:
        return "1Q"
    if "中报" in tip or "半年" in tip:
        return "1H"
    if "三季" in tip:
        return "9M"
    if "年报" in tip:
        return "FY"
    name = str(title.get("displayName") or "")
    if name.startswith("1Q"):
        return "1Q"
    if name.startswith("1H"):
        return "1H"
    if name.startswith("9M"):
        return "9M"
    return "FY"


def _same_period_yoy(values: list[float | None], titles: list[dict]) -> list[float | None]:
    index_by_period: dict[tuple[str, int], int] = {}
    for idx, title in enumerate(titles):
        year = _num(title.get("year"))
        if year is None:
            continue
        index_by_period[(_period_type(title), int(year))] = idx
    yoy: list[float | None] = []
    for idx, value in enumerate(values):
        title = titles[idx] if idx < len(titles) else {}
        year = _num(title.get("year"))
        prev_idx = index_by_period.get((_period_type(title), int(year) - 1)) if year is not None else None
        prev = values[prev_idx] if prev_idx is not None and prev_idx < len(values) else None
        current = _num(value)
        previous = _num(prev)
        yoy.append((current - previous) / previous if current is not None and previous not in (None, 0) else None)
    return yoy


def _parse_statement(data: dict, metric_names: list[str]) -> dict:
    titles = data.get("titleBar") or []
    periods = [x.get("displayName") or x.get("tip") or str(x.get("year") or "") for x in titles]
    def flatten(rows):
        for row in rows:
            yield row
            yield from flatten((row.get("raw") or {}).get("child") or [])
    rows = list(flatten(data.get("dataRow") or []))
    aliases = {"归属于母公司股东的净利润": "归属于母公司所有者的净利润"}
    metrics = {}
    for wanted in dict.fromkeys(metric_names + [_statement_row_name(row) for row in rows]):
        row = next((x for x in rows if _statement_row_name(x) == wanted), None)
        if row is None:
            row = next((x for x in rows if _statement_row_name(x) == aliases.get(wanted)), None)
        if not row:
            continue
        values = _statement_row_values(row)
        metrics[wanted] = {
            "values": values,
            "yoy": _same_period_yoy(values, titles),
            "source_name": _statement_row_name(row),
            "unit": ((row.get("raw") or {}).get("fdmtItemStyle") or {}).get("unit"),
        }
    return {
        "periods": periods,
        "period_meta": [
            {"year": x.get("year"), "type": _period_type(x), "tip": x.get("tip") or "", "displayName": x.get("displayName") or ""}
            for x in titles
        ],
        "metrics": metrics,
    }


def _vsignals_financial_trend(symbol: str) -> dict:
    common = {
        "secuCode": symbol,
        "showCumulative": "true",
        "reportDurationQuery": 7,
        "includeLatest": "true",
        "period": 5,
        "dataType": 1,
        "ratio": 3,
    }
    requests = {
        "income": ("/inner_api/v1.0/finance/statement", {**common, "financeStatementShowType": 2}),
        "balance": ("/inner_api/v1.0/finance/statement", {**common, "financeStatementShowType": 1}),
        "cashflow": ("/inner_api/v1.0/finance/statement", {**common, "financeStatementShowType": 4}),
        "review": (f"/inner_api/v1.0/finance/{symbol}/data/company_review/chart", {"years": 4}),
    }
    with ThreadPoolExecutor(max_workers=4, thread_name_prefix="financial-facts") as pool:
        futures = {key: pool.submit(_vsignals_get, path, params) for key, (path, params) in requests.items()}
        income = futures["income"].result()
        balance = futures["balance"].result()
        cashflow = futures["cashflow"].result()
        review_chart = futures["review"].result()
    income_parsed = _parse_statement(income, ["营业总收入", "营业收入", "营业利润", "利润总额", "净利润", "归属于母公司股东的净利润"])

    # 年报序列会附带最新一季报，此时不能拿 1Q26 与 2025 年报计算同比。
    # 若最新期是季报/中报/三季报，额外拉同周期序列，用去年同期口径补最新同比。
    latest_meta = (income_parsed.get("period_meta") or [])[-1] if income_parsed.get("period_meta") else {}
    duration_map = {"1Q": 1, "1H": 5, "9M": 6, "FY": 7}
    latest_type = latest_meta.get("type")
    if latest_type and latest_type != "FY" and duration_map.get(latest_type):
        same_period_income = _vsignals_get("/inner_api/v1.0/finance/statement", {
            **common,
            "financeStatementShowType": 2,
            "reportDurationQuery": duration_map[latest_type],
            "period": 8,
        })
        same_period_parsed = _parse_statement(same_period_income, ["营业总收入", "营业收入", "营业利润", "利润总额", "净利润", "归属于母公司股东的净利润"])
        latest_idx = len(income_parsed.get("periods") or []) - 1
        for metric_name, metric in (income_parsed.get("metrics") or {}).items():
            same_metric = (same_period_parsed.get("metrics") or {}).get(metric_name)
            same_yoy = (same_metric or {}).get("yoy") or []
            if latest_idx >= 0 and same_yoy:
                metric.setdefault("yoy", [])
                if latest_idx < len(metric["yoy"]):
                    metric["yoy"][latest_idx] = same_yoy[-1]
                else:
                    metric["yoy"].append(same_yoy[-1])
    result = {
        "schema_version": 3,
        "income": income_parsed,
        "balance": _parse_statement(balance, ["资产总计", "负债合计", "所有者权益合计", "归属于母公司所有者权益合计", "货币资金"]),
        "cashflow": _parse_statement(cashflow, ["经营活动产生的现金流量净额", "投资活动产生的现金流量净额", "筹资活动产生的现金流量净额", "现金及现金等价物净增加额"]),
        "company_review": _parse_company_review_chart(review_chart),
    }
    from app.services.financial_indicators import build_indicators
    if latest_type and latest_type != "FY" and duration_map.get(latest_type):
        same_cashflow = _parse_statement(_vsignals_get("/inner_api/v1.0/finance/statement", {
            **common, "financeStatementShowType": 4,
            "reportDurationQuery": duration_map[latest_type], "period": 8,
        }), [])
        for name, metric in result["cashflow"]["metrics"].items():
            comparable = same_cashflow.get("metrics", {}).get(name, {}).get("yoy", [])
            if comparable and metric.get("yoy"):
                metric["yoy"][-1] = comparable[-1]
    result["indicators"] = build_indicators(result)
    from app.services.financial_factor_service import fetch_financial_factors
    official, result["valuation"] = fetch_financial_factors(
        _vsignals_client(), symbol, income_parsed.get("period_meta") or [])
    result["indicators"]["metrics"].update(official)
    return result


def _parse_history_payload(data: dict, limit: int | None = None) -> dict:
    rows = data.get("rows") or []
    values = data.get("values") or []
    records = []
    for idx, date in enumerate(rows):
        row_values = values[idx] if idx < len(values) and isinstance(values[idx], list) else []
        kline = row_values[0] if row_values and isinstance(row_values[0], list) else []
        records.append({
            "date": date,
            "high": _num(kline[0]) if len(kline) > 0 else None,
            "low": _num(kline[1]) if len(kline) > 1 else None,
            "open": _num(kline[2]) if len(kline) > 2 else None,
            "close": _num(kline[3]) if len(kline) > 3 else None,
            "volume": _num(row_values[1]) if len(row_values) > 1 else None,
        })
    if limit and len(records) > limit:
        records = records[-limit:]
    first_close = next((_num(x.get("close")) for x in records if _num(x.get("close")) is not None), None)
    last_close = next((_num(x.get("close")) for x in reversed(records) if _num(x.get("close")) is not None), None)
    return {
        "records": records,
        "change_pct": (last_close - first_close) / first_close if first_close not in (None, 0) and last_close is not None else None,
        "patterns": data.get("patterns") or {},
    }


def _parse_company_review_chart(data: dict) -> dict:
    rows = data.get("rows") or []
    columns = data.get("columns") or []
    values = data.get("values") or []
    metrics = {}
    for col_idx, col in enumerate(columns):
        metric_id = col.get("id") or col.get("name") or str(col_idx)
        series = []
        for row_idx, period in enumerate(rows):
            row_values = values[row_idx] if row_idx < len(values) and isinstance(values[row_idx], list) else []
            series.append({"period": period, "value": _num(row_values[col_idx]) if col_idx < len(row_values) else None})
        metrics[str(metric_id)] = {
            "name": col.get("name") or str(metric_id),
            "unit": col.get("unit") or "",
            "series": series,
        }
    return {"periods": rows, "metrics": metrics}


def _vsignals_price_history(symbol: str, index_code: str = "000300.SH") -> dict:
    client = _vsignals_client()
    if not client:
        return {}
    try:
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="price-facts") as pool:
            stock_future = pool.submit(client.get_stock_price_history, symbol, cycle="DayLine", date_range="1Y")
            index_future = pool.submit(client.get_index_price_history, index_code, cycle="DayLine", date_range="1Y")
            stock_res = stock_future.result()
            index_res = index_future.result()
        return {
            "stock": _parse_history_payload((stock_res.get("data") or {}), limit=260),
            "index": _parse_history_payload((index_res.get("data") or {}), limit=260),
            "index_code": index_code,
        }
    except Exception as e:
        print(f"[ReportData] VSignals price history failed: {e}")
        return {}


def _target_upside_from_marketdata(md: dict) -> float | None:
    price = _num(md.get("closingPrice"))
    low = _num(md.get("targetPriceLower"))
    high = _num(md.get("targetPriceUpper"))
    if price in (None, 0):
        return None
    target = (low + high) / 2 if low is not None and high is not None else high or low
    if target is None:
        return None
    return (target - price) / price


def _ranking_candidates_by_sw(sw_code: str, *, page_size: int = 25) -> list[dict]:
    if not sw_code:
        return []
    payload = {
        "page": 1,
        "size": page_size,
        "sort": None,
        "indicators": ["180000001", "118400000004", "119400000000"],
        "category": 1,
        "stockTypes": [],
        "publicFundType": None,
        "sw": [sw_code],
        "styleIndex": None,
        "marketIndex": None,
        "sortField": VSIGNAL_SCORE_FIELDS[1][1],
        "positionCode": "",
        "tabType": "1",
    }
    rank_table = _cached_value(
        f"stock_ranking:{sw_code}:{page_size}",
        300,
        lambda: _vsignals_post("/inner_api/v1.0/stock/ranking", payload),
    )
    columns = rank_table.get("columns") or []
    rows = rank_table.get("rows") or []
    values = rank_table.get("values") or []
    field_to_dim = {field: dim for dim, (_, field) in VSIGNAL_SCORE_FIELDS.items()}
    col_dim_by_idx = {
        idx: field_to_dim.get(str(col.get("id")))
        for idx, col in enumerate(columns)
        if field_to_dim.get(str(col.get("id")))
    }
    candidates = []
    for row_idx, row in enumerate(rows):
        code = row.get("code")
        if not code:
            continue
        cand = {
            "code": code,
            "name": row.get("name") or code,
            "scores": {},
            "ranks": {},
            "overall_rank": row_idx + 1,
        }
        cand["overall_rank"] = row_idx + 1
        row_values = values[row_idx] if row_idx < len(values) and isinstance(values[row_idx], list) else []
        for idx, column in enumerate(columns):
            if idx < len(row_values):
                field = {"118400000004": "pe_ttm", "119400000000": "market_cap"}.get(str(column.get("id")))
                if field:
                    cand[field] = _num(_cell_value(row_values[idx]))
        for col_idx, dim in col_dim_by_idx.items():
            if col_idx < len(row_values):
                cand["scores"][dim] = _num(_cell_value(row_values[col_idx]))
                cand["ranks"].setdefault(dim, row_idx + 1)
        candidates.append(cand)
    return candidates


def _weighted_candidate_score(c: dict) -> float:
    scores = c.get("scores") or {}
    weights = {1: 0.30, 2: 0.15, 3: 0.10, 4: 0.20, 5: 0.15, 6: 0.10}
    return sum((scores.get(k) or 0) * w for k, w in weights.items())


def _candidate_marketdata(code: str) -> dict:
    data = dict(_cached_value(
        f"marketdata:{code}",
        180,
        lambda: _vsignals_get("/inner_api/v1.0/stock/marketdata", {"secuCode": code}),
    ))
    if data.get("ttm") is None or data.get("totalMarketValue") is None:
        quote = get_quote(code) or {}
        if data.get("ttm") is None:
            data["ttm"] = quote.get("pe")
        if data.get("totalMarketValue") is None:
            data["totalMarketValue"] = quote.get("market_cap_value")
            data["market_cap_text"] = quote.get("market_cap")
    return data


def _candidate_score_bits(scores: dict, dims: tuple[int, ...] = (1, 4, 5, 6, 2)) -> list[str]:
    score_bits = []
    for dim in dims:
        if scores.get(dim) is not None:
            score_bits.append(f"{VSIGNAL_SCORE_FIELDS[dim][0]}{_metric(scores.get(dim), 0)}")
    return score_bits


def fetch_vsignals_radar_scores(symbol: str) -> list[float]:
    """获取 VSignals 权威 6 维因子评分 [估值因子, 质量因子, 安全因子, 成长因子, 预期因子, 趋势因子]。"""
    try:
        ctx = _vsignals_industry_context(symbol)
        sw3_code = (ctx.get("sw3") or {}).get("code")
        if not sw3_code:
            sw1_code = (ctx.get("sw1") or {}).get("code")
            sw3_code = sw1_code or "801218.SI"

        overview = _vsignals_get(
            "/inner_api/v1.0/stock/analysis_list/overview",
            {"code": symbol, "industryCode": sw3_code},
        )
        score_infos = overview.get("scoreInfos") or []
        if not score_infos:
            overview = _vsignals_get("/inner_api/v1.0/stock/analysis_list/overview", {"code": symbol})
            score_infos = overview.get("scoreInfos") or []

        score_map = {
            int(x["type"]): float(x["score"])
            for x in score_infos
            if x.get("type") is not None and x.get("score") is not None
        }
        if score_map:
            # type 6: 估值, type 3: 质量, type 1: 综合/安全, type 2: EPS成长, type 5: 资金预期, type 4: 技术趋势
            return [
                round(score_map.get(6, 60.0), 1),
                round(score_map.get(3, 55.0), 1),
                round(score_map.get(1, 50.0), 1),
                round(score_map.get(2, 50.0), 1),
                round(score_map.get(5, 55.0), 1),
                round(score_map.get(4, 50.0), 1),
            ]
    except Exception as exc:
        print(f"[RadarScores Fetch Error] {symbol}: {exc}")

    return []


def build_factor_insights_fallback(radar_scores: list[float]) -> dict:
    """按六维客观得分生成秒级可展示的解释，避免 LLM 或缓存分支留下永久占位。"""
    scores = radar_scores if len(radar_scores) == 6 else [60, 55, 50, 50, 55, 50]
    return {
        "valuation": f"估值{scores[0]}分，反映当前估值相对行业的吸引力。",
        "_scores": scores,
        "quality": f"质量{scores[1]}分，反映盈利能力与经营质量。",
        "safety": f"安全{scores[2]}分，反映偿债能力与财务安全垫。",
        "growth": f"成长{scores[3]}分，反映收入与利润增长动能。",
        "expectation": f"预期{scores[4]}分，反映机构预期与资金偏好。",
        "trend": f"趋势{scores[5]}分，反映近期量价配合与技术动能。",
    }


def build_llm_factor_insights(symbol: str, name: str, industry_name: str, radar_scores: list[float]) -> dict:
    """由 LLM 结合 6 维因子分（估值, 质量, 安全, 成长, 预期, 趋势），生成精炼的 6 维度含义简评（每项 1 句话，不超过 30 字）。"""
    from openai import OpenAI
    import config

    scores = radar_scores if len(radar_scores) == 6 else [60, 55, 50, 50, 55, 50]
    prompt = f"""你是证券量化分析专家。根据【{name or symbol}（{symbol}）】（所属行业：{industry_name or '通用'}）的 6 维量化因子评分：
- 估值因子：{scores[0]}分
- 质量因子：{scores[1]}分
- 安全因子：{scores[2]}分
- 成长因子：{scores[3]}分
- 预期/资金因子：{scores[4]}分
- 趋势因子：{scores[5]}分

请为这 6 个维度各撰写 1 句极为简明扼要的含义解释与判断结论（每维度限制 15-28 字，简洁明了，绝对不要啰嗦）。

直接返回 JSON 格式：
{{
  "valuation": "估值简评（15-28字）",
  "quality": "质量简评（15-28字）",
  "safety": "安全简评（15-28字）",
  "growth": "成长简评（15-28字）",
  "expectation": "预期简评（15-28字）",
  "trend": "趋势简评（15-28字）"
}}"""

    fallback = build_factor_insights_fallback(scores)

    try:
        api_key = config.get_next_sensenova_key(0)
        client = OpenAI(base_url=config.OPENAI_API_BASE, api_key=api_key)
        resp = client.chat.completions.create(
            model=config.MODEL_NAME,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=350,
            temperature=0.2,
            extra_body={"thinking": {"type": "disabled"}, "reasoning_effort": "none"},
            response_format={"type": "json_object"},
        )
        content = (resp.choices[0].message.content or "").strip()
        import json
        start = content.find("{")
        if start >= 0:
            res = json.loads(content[start:])
            if isinstance(res, dict):
                return {**{k: str(v).replace("***", "").replace("**", "").strip() for k, v in res.items()}, "_scores": scores}
    except Exception as exc:
        print(f"[FactorInsights LLM Error] {exc}")

    return fallback


def _vsignals_same_industry_candidates(symbol: str, ctx: dict, limit: int = 4) -> tuple[list[dict], dict]:
    sw3_code = (ctx.get("sw3") or {}).get("code")
    if not sw3_code:
        return [], {}

    current_scores = _vsignals_get(
        "/inner_api/v1.0/stock/analysis_list/overview",
        {"code": symbol, "industryCode": sw3_code},
    )
    current_score_map = {
        int(x.get("type")): {
            "score": _num(x.get("score")),
            "rank": x.get("industryRank"),
            "trend": x.get("comprehensiveTrend"),
        }
        for x in current_scores.get("scoreInfos", [])
        if x.get("type") is not None
    }

    def weighted_score(c: dict) -> float:
        return _weighted_candidate_score(c)

    ranked = sorted(
        [x for x in _ranking_candidates_by_sw(sw3_code, page_size=25) if x.get("code") != symbol],
        key=weighted_score,
        reverse=True,
    )
    swap_rows = []
    style = _vsignals_style_context()
    sw3_name = (ctx.get("sw3") or {}).get("name") or "申万同行业"
    current_upside = _target_upside_from_marketdata(ctx.get("marketdata") or {})

    for cand in ranked[:limit]:
        md = _candidate_marketdata(cand["code"])
        scores = cand.get("scores") or {}
        pe = _num(md.get("ttm")) if md.get("ttm") is not None else cand.get("pe_ttm")
        eps_forecast = _num(md.get("epsForecast"))
        target_upside = _target_upside_from_marketdata(md)
        relative_upside = target_upside - current_upside if target_upside is not None and current_upside is not None else None
        score_bits = _candidate_score_bits(scores)
        logic = f"申万三级「{sw3_name}」内排名靠前；" + "，".join(score_bits[:3])
        swap_rows.append({
            "name": cand["name"],
            "code": cand["code"],
            "pe": f"{_metric(pe)}x" if pe is not None else "--",
            "growth": f"EPS预测{_metric(eps_forecast, 2)} / EPS评分{_metric(scores.get(2), 0)}",
            "cap": md.get("market_cap_text") or _money(md.get("totalMarketValue") if md.get("totalMarketValue") is not None else cand.get("market_cap")),
            "target_return": _pct(target_upside * 100 if target_upside is not None else None),
            "relative_return": _pct(relative_upside * 100 if relative_upside is not None else None),
            "score": _metric(_weighted_candidate_score(cand), 0),
            "tech_score": _metric(scores.get(4), 0),
            "fund_score": _metric(scores.get(5), 0),
            "valuation_score": _metric(scores.get(6), 0),
            "logic": f"{logic}。",
        })

    facts = {
        "sw3_code": sw3_code,
        "sw3_name": sw3_name,
        "current_scores": current_score_map,
        "style": style,
        "current_target_upside": current_upside,
    }
    return swap_rows[:limit], facts


def _vsignals_market_style_candidates(symbol: str, style: dict, current_ctx: dict, limit: int = 4) -> list[dict]:
    """按市场强势行业/主题做跨行业调优候选。"""
    current_sw_codes = {x.get("code") for x in (current_ctx.get("industry") or []) if isinstance(x, dict)}
    current_upside = _target_upside_from_marketdata(current_ctx.get("marketdata") or {})
    market_items = [
        x for x in ((style.get("index_rank") or {}).get("items") or [])
        if str(x.get("code") or "").endswith(".SI")
    ][:4]
    candidate_map: dict[str, dict] = {}
    for market_item in market_items:
        sw_code = market_item.get("code")
        if not sw_code or sw_code in current_sw_codes:
            continue
        for cand in _ranking_candidates_by_sw(sw_code, page_size=8)[:5]:
            code = cand.get("code")
            if not code or code == symbol:
                continue
            existing = candidate_map.setdefault(code, cand)
            existing["style_source"] = {
                "code": sw_code,
                "name": market_item.get("name"),
                "labels": market_item.get("labels"),
                "consensus_profit_yoy": market_item.get("consensus_profit_yoy"),
                "forecast_pe": market_item.get("forecast_pe"),
                "weekly_change": market_item.get("weekly_change"),
            }

    ranked = sorted(candidate_map.values(), key=_weighted_candidate_score, reverse=True)
    rows = []
    size_style = style.get("overall_size") or "中性"
    gv_style = style.get("overall_growth_value") or "中性"
    for cand in ranked:
        md = _candidate_marketdata(cand["code"])
        scores = cand.get("scores") or {}
        pe = _num(md.get("ttm"))
        eps_forecast = _num(md.get("epsForecast"))
        target_upside = _target_upside_from_marketdata(md)
        if target_upside is None:
            continue
        relative_upside = target_upside - current_upside if target_upside is not None and current_upside is not None else None
        source = cand.get("style_source") or {}
        source_name = source.get("name") or "强势行业"
        labels = source.get("labels") or "市场强势榜"
        rows.append({
            "name": cand["name"],
            "code": cand["code"],
            "industry": source_name,
            "badge": gv_style,
            "score": _metric(_weighted_candidate_score(cand), 0),
            "tech_score": _metric(scores.get(4), 0),
            "pe": f"{_metric(pe)}x" if pe is not None else "--",
            "growth": f"EPS预测{_metric(eps_forecast, 2)} / EPS评分{_metric(scores.get(2), 0)}",
            "target_return": _pct(target_upside * 100 if target_upside is not None else None),
            "relative_return": _pct(relative_upside * 100 if relative_upside is not None else None),
            "fund_score": _metric(scores.get(5), 0),
            "valuation_score": _metric(scores.get(6), 0),
            "reason": f"市场总体偏向{size_style}/{gv_style}；该标的来自「{source_name}」({labels})，用于跨行业风格切换观察。",
        })
        if len(rows) >= limit:
            break
    return rows


def _market_allocation_candidates(symbol: str, current_ctx: dict, limit: int = 4) -> tuple[list[dict], dict]:
    """基于 hypz 行业配置推荐行业生成调优候选，替代原市场风格矩阵候选。"""
    current_upside = _target_upside_from_marketdata(current_ctx.get("marketdata") or {})
    rows, facts = build_market_allocation_targets(symbol, current_target_upside=current_upside, limit=limit)
    for row in rows:
        if row.get("pe") in (None, "", "--", "--x") and row.get("code"):
            marketdata = _candidate_marketdata(row["code"])
            pe = _num(marketdata.get("ttm"))
            row["pe"] = f"{_metric(pe)}x" if pe is not None else "--"
    return rows, facts


def _enhance_market_with_vsignals(market: dict, ctx: dict, style: dict) -> dict:
    sw1_name = (ctx.get("sw1") or {}).get("name")
    sw1_code = (ctx.get("sw1") or {}).get("code")
    sw2_name = (ctx.get("sw2") or {}).get("name")
    sw3_name = (ctx.get("sw3") or {}).get("name")
    size_style = style.get("overall_size")
    gv_style = style.get("overall_growth_value")
    industry_allocation = style.get("industry_allocation") or {}
    index_rank = style.get("index_rank") or {}
    style_desc = ""
    if size_style or gv_style:
        style_desc = f" VSignals风格矩阵显示总体偏向{size_style or '中性'} / {gv_style or '中性'}。"

    market["trend"] = (market.get("trend") or "") + style_desc
    top_items = (index_rank.get("items") or [])[:2]
    if top_items:
        market["main1"] = f"{top_items[0].get('name')}（{top_items[0].get('labels') or '市场强势榜'}）"
    elif sw1_name:
        market["main1"] = f"{sw1_name}（申万一级）"
    if len(top_items) > 1:
        market["main2"] = f"{top_items[1].get('name')}（{top_items[1].get('labels') or '市场强势榜'}）"
    elif sw2_name or sw3_name:
        market["main2"] = f"{sw2_name or ''} / {sw3_name or ''}".strip(" /")
    if gv_style == "成长":
        market["defense"] = "现金流稳定资产 / 高评分低估值同行"
    return market


def _enhance_market_with_allocation(market: dict, allocation_view: dict) -> dict:
    """用行业配置网站的推荐行业覆盖市场风格主结论。"""
    recommended = allocation_view.get("recommended") or []
    top = recommended[0] if recommended else {}
    second = recommended[1] if len(recommended) > 1 else {}
    third = recommended[2] if len(recommended) > 2 else {}
    if top:
        names = "、".join(x.get("name") or "" for x in recommended[:3] if x.get("name"))
        market["trend"] = (
            f"市场风格研判以行业配置网站为主：当前优先关注{names or top.get('name')}。"
            f"{top.get('name')}评级{top.get('rating') or '--'}、战术{top.get('tactic') or '--'}，"
            f"理由：{top.get('opinion') or top.get('headline') or '行业景气、估值和交易确认相对占优'}。"
        )
        market["main1"] = f"{top.get('name')}（{top.get('rating') or '行业推荐'} / {top.get('tactic') or '--'}）"
    if second:
        market["main2"] = f"{second.get('name')}（{second.get('rating') or '行业推荐'} / {second.get('tactic') or '--'}）"
    if third:
        market["defense"] = f"{third.get('name')}（备选方向，{third.get('rating') or '行业推荐'}）"
    market["allocation_source"] = allocation_view.get("url") or ""
    market["allocation_industries"] = recommended[:5]
    return market


def _vsignals_consensus(symbol: str) -> dict:
    assessment = _vsignals_get("/inner_api/v1.0/stock/analysis_list/assessmentdata", {"code": symbol})
    expectations = _vsignals_get(f"/inner_api/v1.0/finance/{symbol}/data/consistent_expectation/expectations")
    target_range = expectations.get("targetPriceRange") or {}
    low = _num(target_range.get("minValue") or assessment.get("targetPriceLower"))
    high = _num(target_range.get("maxValue") or assessment.get("targetPriceUpper"))
    predicted = _num(assessment.get("predictedTarget"))
    range_avg = (low + high) / 2 if low is not None and high is not None else None
    return {
        "assessment": assessment,
        "expectations": expectations,
        "target_low": low,
        "target_high": high,
        "target_avg": range_avg or predicted,
        "predicted_target": predicted,
        "text": assessment.get("assessmentText") or "",
    }


def build_light_top5(symbol: str, detail: dict | None, snapshot: dict, fund_flow: dict) -> list[dict]:
    detail = detail or {}
    items: list[dict] = []
    pe = _num(snapshot.get("PE_TTM"))
    chg60 = _num(snapshot.get("Chg60D"))
    main20 = _num(fund_flow.get("MainNetFlow20D") or snapshot.get("MainNetFlow20D"))
    if main20 is not None and main20 < 0:
        _append_unique(items, {"title": f"资金面承压 — 20日主力净流出{_money(main20)}", "level": "重点关注"}, 5)
    if chg60 is not None and chg60 < -8:
        _append_unique(items, {"title": f"阶段趋势偏弱 — 近60日涨跌幅{_pct(chg60)}", "level": "重点关注"}, 5)
    if pe is not None:
        _append_unique(items, {"title": f"估值锚定 — 当前PE(TTM){pe:.1f}x，需结合业绩增速判断性价比", "level": "中等关注"}, 5)

    event_words = ("起诉", "黑名单", "调查", "处罚", "减持", "回购", "分红", "改革", "提价", "中标", "合作", "股东会", "业绩")
    for news in ((detail.get("report_facts") or {}).get("news") or [])[:6]:
        title = news.get("title") or ""
        if title and (any(word in title for word in event_words) or news.get("importance")):
            _append_unique(items, {
                "title": f"近期新闻 — {_clean_text(title, 60)}（{news.get('src') or '腾讯新闻'}，{news.get('time') or '--'}）",
                "level": "重点关注" if news.get("importance") else "中等关注",
            }, 5)

    while len(items) < 3:
        _append_unique(items, {"title": "后续披露跟踪 — 等待财报、公告与资金流进一步确认", "level": "中等关注"}, 5)
        break
    return items


def build_market_swap_fast(symbol: str, detail: dict | None = None) -> dict:
    """快速生成当前市场分析、策略和轻量换股参考。

    该路径避免财报、新闻、研报、VSignals 风险扫描等慢接口，适合页面即时刷新。
    """
    detail = detail or {}
    snapshot = get_westock_snapshot(symbol)
    fund_flow = get_westock_fund_flow(symbol)
    market_trend = get_westock_market_trend()
    kline = detail.get("chart_data")
    if not kline:
        kline = get_kline_data(symbol, period="day", count=120).get("chart_data", [])
    finance_metrics = _cached_finance_metrics(detail)
    consensus = _vsignals_consensus(symbol)
    canonical = build_report_snapshot(symbol, snapshot=snapshot, fund_flow=fund_flow, consensus=consensus)
    if canonical.get("pe") is not None:
        snapshot["PE_TTM"] = canonical["pe"]
    if canonical.get("main_net_flow_20d") is not None:
        fund_flow["MainNetFlow20D"] = canonical["main_net_flow_20d"]

    facts = {
        "snapshot": snapshot,
        "fund_flow": fund_flow,
        "market_snapshot": canonical,
        "rating": {k: v for k, v in snapshot.items() if k.startswith("Target") or k.startswith("Rating")},
        "finance_metrics": finance_metrics,
        "kline": kline,
    }
    if consensus.get("target_avg"):
        facts["rating"].update({
            "TargetPriceAvg": consensus.get("target_avg"),
            "TargetPriceMin": consensus.get("target_low"),
            "TargetPriceMax": consensus.get("target_high"),
        })
    strategy = build_strategy(symbol, detail, facts)
    market = build_market_data(symbol, snapshot, fund_flow, market_trend, strategy)
    top5 = build_light_top5(symbol, detail, snapshot, fund_flow)
    vs_facts = {}
    swap = []
    optimize = []
    try:
        industry_ctx = _vsignals_industry_context(symbol)
        swap, vs_facts = _vsignals_same_industry_candidates(symbol, industry_ctx, limit=4)
        allocation_view = build_market_allocation_view(limit=5)
        vs_facts["market_allocation_view"] = allocation_view
        try:
            optimize, allocation_facts = _market_allocation_candidates(symbol, industry_ctx, limit=4)
            if allocation_facts:
                vs_facts["market_allocation"] = allocation_facts
        except Exception as allocation_error:
            print(f"[ReportData] hypz allocation candidates failed: {allocation_error}")
            optimize = _vsignals_market_style_candidates(symbol, vs_facts.get("style") or {}, industry_ctx, limit=4)
        market = _enhance_market_with_allocation(market, allocation_view)
    except Exception as e:
        print(f"[ReportData] VSignals swap build failed: {e}")

    if not swap:
        swap = [{
            "name": "暂不强制换股",
            "code": symbol,
            "pe": f"{_metric(_num(snapshot.get('PE_TTM')))}x",
            "growth": "等待同行评分",
            "cap": _money(snapshot.get("TotalMV")),
            "logic": "申万同行业候选暂不可用，当前优先按仓位与止损纪律管理持仓。",
        }]
    return {
        "top5": top5,
        "strategy": strategy,
        "market": market,
        "swap": swap,
        "optimize": optimize,
        "facts": {
            "snapshot": snapshot,
            "market": market,
            "vsignals": vs_facts,
            "consensus": consensus,
            "market_snapshot": canonical,
            "market_allocation_view": vs_facts.get("market_allocation_view") or {},
        },
    }


def build_research_report_modules(symbol: str, detail: dict | None = None) -> dict:
    """一次性生成报告页研究员式模块。"""
    hr = build_highlights_and_risks(symbol, detail)
    facts = hr["facts"]
    return {
        "highlights": hr["highlights"],
        "risks": hr["risks"],
        "top5": build_top5(symbol, detail, facts),
        "strategy": build_strategy(symbol, detail, facts),
        "facts": {
            "finance_metrics": facts["finance_metrics"],
            "snapshot": facts["snapshot"],
        },
    }


def build_deep_research_facts(symbol: str) -> dict:
    """重构报告页需要的重数据：主营构成、多期财务、个股/指数历史行情。"""
    jobs = {
        "business_composition": lambda: _cached_value(
            f"business_composition:{symbol}",
            3600,
            lambda: _vsignals_business_composition(symbol),
        ),
        "financial_trend": lambda: _cached_value(
            f"financial_trend:v3:{symbol}",
            3600,
            lambda: _vsignals_financial_trend(symbol),
        ),
        "price_history": lambda: _cached_value(
            f"relative_price_history:{symbol}",
            1800,
            lambda: _vsignals_price_history(symbol),
        ),
    }
    # 三类事实互不依赖，按最慢一路的耗时返回，而不是三路耗时相加。
    with ThreadPoolExecutor(max_workers=len(jobs), thread_name_prefix="deep-facts") as pool:
        futures = {key: pool.submit(loader) for key, loader in jobs.items()}
        return {key: future.result() for key, future in futures.items()}


def build_research_core_facts(symbol: str) -> dict:
    """秒级客观研究事实：主营构成与财务趋势，不等待历史行情。"""
    jobs = {
        "business_composition": lambda: _cached_value(
            f"business_composition:{symbol}",
            3600,
            lambda: _vsignals_business_composition(symbol),
        ),
        "financial_trend": lambda: _cached_value(
            f"financial_trend:v3:{symbol}",
            3600,
            lambda: _vsignals_financial_trend(symbol),
        ),
    }
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="research-core") as pool:
        futures = {key: pool.submit(loader) for key, loader in jobs.items()}
        return {key: future.result() for key, future in futures.items()}


def build_price_history_facts(symbol: str) -> dict:
    """独立历史行情事实，避免其延迟阻塞主营与财务模块。"""
    return {
        "price_history": _cached_value(
            f"relative_price_history:{symbol}",
            1800,
            lambda: _vsignals_price_history(symbol),
        )
    }


def _history_for_security(code: str) -> dict:
    client = _vsignals_client()
    if not client:
        return {}
    data = _cached_value(
        f"price_history_1y:{code}",
        600,
        lambda: client.get_stock_price_history(code, cycle="DayLine", date_range="1Y"),
    )
    return _parse_history_payload((data.get("data") or {}), limit=260)


def build_swap_curve_comparison(
    symbol: str,
    detail: dict | None = None,
    limit: int = 1,
    target_code: str | None = None,
    target_name: str | None = None,
) -> dict:
    """当前标的与换股候选的一年收益曲线对比。"""
    detail = detail or {}
    limit = max(1, min(int(limit or 1), 3))
    if target_code:
        swap_items = [{"code": target_code, "name": target_name or target_code}]
    else:
        swap_items = ((detail.get("report_ai") or {}).get("swap") or [])[:limit]
    if not swap_items and not target_code:
        try:
            swap_items = (build_market_swap_fast(symbol, detail).get("swap") or [])[:limit]
        except Exception as exc:
            print(f"[ReportData] 生成换股收益曲线候选失败: {exc}")
    securities = [{"code": symbol, "name": "当前标的"}]
    for item in swap_items:
        code = item.get("code")
        if code and code != symbol and all(x["code"] != code for x in securities):
            securities.append({"code": code, "name": item.get("name") or code})
    series = []
    for sec in securities:
        hist = _history_for_security(sec["code"])
        records = hist.get("records") or []
        first = next((_num(x.get("close")) for x in records if _num(x.get("close")) is not None), None)
        points = []
        for row in records:
            close = _num(row.get("close"))
            points.append({
                "date": row.get("date"),
                "return_pct": (close / first - 1) * 100 if first not in (None, 0) and close is not None else None,
            })
        series.append({
            "code": sec["code"],
            "name": sec["name"],
            "change_pct": hist.get("change_pct"),
            "points": points,
        })
    return {"series": series}


def build_llm_recommendation_reasons(symbol: str, detail: dict | None = None) -> dict:
    """用 LLM 对换股/调优候选生成更像研究员的推荐理由。"""
    detail = detail or {}
    report_ai = detail.get("report_ai") or {}
    swap = (report_ai.get("swap") or [])[:4]
    optimize = (report_ai.get("optimize") or [])[:4]
    if not swap and not optimize:
        try:
            modules = build_market_swap_fast(symbol, detail)
            swap = (modules.get("swap") or [])[:4]
            optimize = (modules.get("optimize") or [])[:4]
        except Exception:
            pass
    try:
        from app.services.llm_service import generate_recommendation_reasons

        report_facts = detail.get("report_facts") or {}
        vsignals_facts = report_facts.get("vsignals") or {}
        current = {
            "scores": vsignals_facts.get("current_scores") or {},
            "market_snapshot": report_facts.get("market_snapshot") or {},
            "finance_metrics": report_facts.get("finance_metrics") or {},
        }
        return generate_recommendation_reasons(symbol, swap, optimize, current=current)
    except Exception as exc:
        print(f"[ReportData] LLM 推荐理由生成失败: {exc}")
        return {
            "swap": {},
            "optimize": {},
            "advice": "当前数据不足以支持明确换股，暂不建议仅凭候选排名调整持仓。",
            "optimize_advice": "当前数据不足以支持跨行业调优，暂时保持现有配置。",
        }
