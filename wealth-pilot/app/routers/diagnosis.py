"""诊断路由 — 触发 AI 诊断 + 查看诊断结果（含缓存）"""
from __future__ import annotations
import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timedelta
import pandas as pd
from fastapi import HTTPException, APIRouter, Depends, Request, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from config import USE_CACHE, VSIGNALS_TECHMASTER_SOURCE_URL
from app.gateway_routes import GatewayRoute
from app.routers import pilot_api
from app.models import Stock, Diagnosis, get_db
from app.services.usage_tracking import SYMBOL
from app.pages import render_page
from app.auth import LuminaUser, require_user
from app.services.vsignals_service import get_kline_data, get_stock_info, search_stocks
from app.engines.trend import analyze_trend
from app.engines.position import analyze_position
from app.engines.momentum import analyze_momentum
from app.engines.fundamental import analyze_fundamental
from app.engines.risk import analyze_risk_fast, complete_risk_llm

router = APIRouter(route_class=GatewayRoute, prefix="/diagnosis", tags=["诊断"])

# 缓存有效期：诊断结果 24h 内复用
CACHE_TTL_HOURS = 24
_BASIC_FACTS_CACHE: dict[tuple[str, str], tuple[float, dict]] = {}


class ReportAskRequest(BaseModel):
    """报告页问 AI 请求体。"""
    question: str
    use_search: bool | None = None


class CommunicationRequest(BaseModel):
    report: dict
    refresh: bool = False


class ConceptSelectionRequest(BaseModel):
    labels: list[str]
    industry: dict[str, str] = {}


@router.post("/api/report-ai/concept-selection/{symbol:pilot_stock}")
def api_concept_selection(symbol: str, payload: ConceptSelectionRequest):
    from app.services.concept_selection_service import select_concepts
    if len(payload.labels) > 150 or any(len(label) > 100 for label in payload.labels):
        return {"ok": False, "error": "概念标签超出限制"}
    return {"ok": True, "data": select_concepts(symbol, payload.labels, payload.industry)}


@router.post("/api/report-ai/customer-communication/{symbol:pilot_stock}")
def api_customer_communication(symbol: str, payload: CommunicationRequest,
                               db: Session = Depends(get_db), user: LuminaUser = Depends(require_user)):
    from app.services.advisor_user_context import build_user_context
    from app.services.advisor_communication_service import draft_communication
    try:
        customer = build_user_context(db, user, symbol)
        data = draft_communication(symbol.upper(), payload.report, customer,
                                   user.owner_key, payload.refresh)
        return {"ok": True, "data": data}
    except Exception as exc:
        print(f"[CustomerCommunication] Draft failed: {type(exc).__name__}")
        return {"ok": False, "error": "客户沟通要点生成暂不可用，请点击刷新重试；下方报告事实仍可查看。"}


def _tech_signal_label(signal: str | None) -> str:
    """把 TechMaster 的英文信号转成报告页更适合展示的中文短标签。"""
    return {"bull": "偏多", "bear": "偏空", "neutral": "中性", "neu": "中性"}.get((signal or "").lower(), "中性")


def _pick_master_value(master: dict) -> str:
    """从不同宗师的指标字段中提取最关键的展示值，避免前端重复理解 TechMaster 内部结构。"""
    key = master.get("key")
    data = master.get("data") or master.get("indicators") or {}
    if key == "dow":
        return data.get("trend_direction") or "--"
    if key == "livermore":
        return data.get("current_price_status") or "--"
    if key == "weinstein":
        stage = data.get("stage") or "--"
        return stage.split(" — ")[-1] if " — " in stage else stage
    if key == "wyckoff":
        return data.get("event") or data.get("phase") or "--"
    if key == "darvas":
        return data.get("position") or data.get("box") or "--"
    if key == "elliott":
        primary = data.get("primary") or "--"
        if "C浪调整" in primary:
            return "C浪调整"
        if "ABC" in primary:
            return "ABC调整"
        if "强延伸后回落" in primary or "扩展后回落" in primary:
            return "5浪回落"
        if "第 5 浪运行中" in primary or "第5浪运行中" in primary:
            return "5浪运行"
        if "强延伸" in primary:
            return "5浪强延伸"
        if "暂未识别" in primary:
            return "未识别"
        if "推动浪" in primary:
            return "推动浪"
        return "形态演化"
    if key == "bollinger":
        return data.get("relative_position") or data.get("bandwidth") or "--"
    if key == "wilder":
        rsi = data.get("rsi_value")
        rsi_text = f"RSI {rsi}" if rsi is not None else "RSI --"
        return f"{rsi_text} · {data.get('rsi_signal') or '--'}"
    if key == "schwartz":
        return data.get("ema10_position") or "--"
    return "--"


def _summarize_techmaster_payload(payload: dict) -> dict:
    """适配 VSignals 原始大师数据和结论，保留现有页面字段。"""
    order = [
        ("dow", "趋势方向"),
        ("livermore", "趋势方向"),
        ("weinstein", "趋势方向"),
        ("wyckoff", "结构位置"),
        ("darvas", "结构位置"),
        ("elliott", "结构位置"),
        ("bollinger", "动能指标"),
        ("wilder", "动能指标"),
        ("schwartz", "动能指标"),
    ]
    views = payload.get("master_views") or {}
    masters = []
    signal_count = {"bull": 0, "bear": 0, "neutral": 0}
    for key, category in order:
        master = views.get(key) or {}
        conclusion = master.get("conclusion") or {}
        signal = (conclusion.get("signal") or "neutral").lower()
        if signal not in signal_count:
            signal = "neutral"
        signal_count[signal] += 1
        masters.append({
            "key": key,
            "name": master.get("name") or key,
            "category": category,
            "signal": signal,
            "signal_label": _tech_signal_label(signal),
            "value": _pick_master_value(master),
            "summary": conclusion.get("summary") or "--",
            "data": master.get("data") or {},
        })

    verdict = payload.get("verdict") or {}
    advisor = payload.get("advisor_summary") or {}
    symbol = payload.get("symbol") or ""
    name = payload.get("name") or ""
    chart_data = payload.get("chart_data") or []
    sliced_chart_data = chart_data[-520:]
    return {
        "source": "VSignals TechMaster",
        "source_url": VSIGNALS_TECHMASTER_SOURCE_URL.format(symbol=symbol),
        "schema_version": 4,
        "fetched_at": time.time(),
        "period": {"day": "日线", "week": "周线", "month": "月线"}.get(payload.get("period"), "日线"),
        "symbol": payload.get("symbol"),
        "name": payload.get("name"),
        "sector_name": payload.get("sector_name"),
        "chart_data": sliced_chart_data,
        "chart_offset": max(len(chart_data) - len(sliced_chart_data), 0),
        "chart_total": len(chart_data),
        "indicators": payload.get("indicators") or {},
        "masters": masters,
        "verdict": verdict,
        "advisor_summary": advisor,
        "conclusion": payload.get("conclusion") or "",
        "llm_conclusion_pending": payload.get("llm_conclusion_pending", True),
        "sector_code": payload.get("sector_code"),
        "signal_count": signal_count,
    }


def _fetch_techmaster_daily(
    symbol: str,
    period: str = "day",
    name: str | None = None,
    sector_code: str | None = None,
    sector_name: str | None = None,
) -> dict:
    """使用 VSignals 网站同源的大师分析数据，保持报告页响应结构。"""
    from app.services.vsignals_techmaster_service import get_panel
    return _summarize_techmaster_payload(get_panel(
        symbol, period=period, name=name, sector_code=sector_code, sector_name=sector_name,
    ))


def _ensure_report_ai_defaults(detail: dict) -> dict:
    """补齐报告模板首屏渲染所需的 report_ai 骨架。"""
    report_ai = detail.setdefault("report_ai", {})
    report_ai.setdefault("radar", [])
    report_ai.setdefault("company_intro", "数据加载中...")
    report_ai.setdefault("business_scope", "数据加载中...")
    report_ai.setdefault("concepts", [])
    report_ai.setdefault("highlights", [])
    report_ai.setdefault("risks", [])
    report_ai.setdefault("top5", [])
    strategy = report_ai.setdefault("strategy", {})
    strategy.setdefault("short", {
        "eval": "短线模型计算中...",
        "dir": "--",
        "support": "--",
        "resistance": "--",
        "signal": "--",
        "warning": "--",
    })
    strategy.setdefault("long", {
        "eval": "中线模型计算中...",
        "dir": "--",
        "logic": "--",
        "anchor": "--",
        "target": "--",
    })
    strategy.setdefault("band", {
        "buy": "--",
        "target1": "--",
        "target2": "--",
        "stop": "--",
        "pos": "--",
        "rhythm": "波段模型计算中...",
    })
    market = report_ai.setdefault("market", {})
    market.setdefault("trend", "数据加载中...")
    market.setdefault("main1", "--")
    market.setdefault("main2", "--")
    market.setdefault("defense", "--")
    market.setdefault("position_control", "--")
    market.setdefault("position_ai", "--")
    market.setdefault("position_dividend", "--")
    market.setdefault("add_condition", "数据加载中...")
    report_ai.setdefault("swap", [])
    report_ai.setdefault("optimize", [])
    return report_ai


def _is_effective_radar(scores: object) -> bool:
    """拒绝把全 50 的占位数组当成真实六维评分。"""
    if not isinstance(scores, (list, tuple)) or len(scores) != 6:
        return False
    try:
        values = [float(value) for value in scores if value not in (None, "")]
    except (TypeError, ValueError):
        return False
    return (
        len(values) >= 3
        and all(0 <= value <= 100 for value in values)
        and not all(abs(value - 50) < 0.01 for value in values)
    )


def _diagnosis_radar_scores(diag: Diagnosis | None) -> list[float]:
    """将诊断引擎结果映射为六维评分 [估值, 质量, 安全, 成长, 预期, 趋势]，全量补齐 6 维数据。"""
    if not diag:
        return []
    raw = [
        diag.valuation_score,
        diag.fund_score,
        diag.finance_risk_score,
        diag.growth_score,
        diag.sentiment_score,
        diag.trend_score or diag.tech_score,
    ]
    scores = []
    for value in raw:
        if value is None or value == 0:
            scores.append(50.0)
        else:
            scores.append(round(max(0.0, min(100.0, float(value))), 1))
    return scores


def _reset_report_dynamic_sections(report_ai: dict) -> None:
    """Clear sections that depend on the latest market snapshot."""
    report_ai["highlights"] = []
    report_ai["risks"] = []
    report_ai["top5"] = []
    report_ai["swap"] = []
    report_ai["optimize"] = []
    report_ai.pop("swap_advice", None)
    report_ai.pop("optimize_advice", None)
    report_ai["strategy"] = {
        "short": {
            "eval": "短线模型计算中...",
            "dir": "--",
            "support": "--",
            "resistance": "--",
            "signal": "--",
            "warning": "--",
        },
        "long": {
            "eval": "中线模型计算中...",
            "dir": "--",
            "logic": "--",
            "anchor": "--",
            "target": "--",
        },
        "band": {
            "buy": "--",
            "target1": "--",
            "target2": "--",
            "stop": "--",
            "pos": "--",
            "rhythm": "波段模型计算中...",
        },
    }
    report_ai["market"] = {
        "trend": "数据加载中...",
        "main1": "--",
        "main2": "--",
        "defense": "--",
        "position_control": "--",
        "position_ai": "--",
        "position_dividend": "--",
        "add_condition": "数据加载中...",
    }


def _safe_persist_detail(db: Session, diag: Diagnosis | None, detail: dict, label: str = "数据") -> bool:
    """安全回写 detail_json 缓存：写库失败只告警并回滚，不阻断接口已算出的数据返回。

    detail_json 是聚合缓存（可能含 K 线大数组、LLM 文本、emoji），任何写库异常
    （1406 超长 / 1366 字符集 / 连接抖动）都不应让整个 report-ai 接口返回 ok:False，
    否则前端拿不到数据、一直停在"数据加载中"。缓存写库是尽力而为的旁路。
    """
    if not diag:
        return False
    try:
        diag.detail_json = json.dumps(detail, ensure_ascii=False, default=str)
        db.commit()
        return True
    except Exception as e:
        db.rollback()
        print(f"[Diagnosis API] {label}缓存回写失败（数据仍正常返回）: {e}")
        return False


def _get_cached_diagnosis(db: Session, symbol: str, user: LuminaUser) -> Diagnosis | None:
    """获取当前用户该标的最近的有效诊断。"""
    cutoff = datetime.utcnow() - timedelta(hours=CACHE_TTL_HOURS)
    return db.query(Diagnosis).filter(
        Diagnosis.owner_key == user.owner_key,
        Diagnosis.symbol == symbol,
        Diagnosis.created_at >= cutoff,
    ).order_by(Diagnosis.created_at.desc()).first()


def _merge_live_quote(cached: dict, live: dict) -> dict:
    """以实时行情覆盖旧快照，同时拒绝空值和异常零价格污染缓存。"""
    merged = dict(cached or {})
    for key, value in (live or {}).items():
        if value in (None, "", "--"):
            continue
        if key == "price":
            try:
                if float(value) <= 0:
                    continue
            except (TypeError, ValueError):
                continue
        merged[key] = value
    return merged


def _invalidate_market_dependent_cache(detail: dict) -> None:
    """交易日变化后清理依赖行情的派生结果，保留公司与财务基础资料。"""
    report_ai = _ensure_report_ai_defaults(detail)
    _reset_report_dynamic_sections(report_ai)
    for key in ("techmaster", "_snapshot_key", "_pending_snapshot_key"):
        report_ai.pop(key, None)

    report_facts = detail.setdefault("report_facts", {})
    for key in (
        "price_history",
        "techmaster_day",
        "techmaster_week",
        "techmaster_month",
        "swap_curve",
    ):
        report_facts.pop(key, None)


from concurrent.futures import ThreadPoolExecutor

def _build_diagnosis(stock, owner_key: str) -> Diagnosis:
    """执行完整诊断流程，返回 Diagnosis 对象（未持久化）"""
    with ThreadPoolExecutor(max_workers=3) as executor:
        # 并行获取 K 线、股票信息和风控数据
        f_kline = executor.submit(get_kline_data, stock.symbol, period="day", count=250)
        f_info = executor.submit(get_stock_info, stock.symbol)
        f_risk = executor.submit(analyze_risk_fast, stock.symbol, name=stock.name, industry=stock.industry)

        kline = f_kline.result()
        info = f_info.result() or {}
        risk = f_risk.result()

    chart_data = kline.get("chart_data", [])

    if kline.get("available") and chart_data:
        df = pd.DataFrame({
            "Date": pd.to_datetime([r[0] for r in chart_data]),
            "Open": [r[1] for r in chart_data],
            "Close": [r[2] for r in chart_data],
            "Low": [r[3] for r in chart_data],
            "High": [r[4] for r in chart_data],
            "Volume": [r[5] for r in chart_data],
        })
        df = df.sort_values("Date").reset_index(drop=True)

        trend = analyze_trend(df)
        position = analyze_position(df)
        momentum = analyze_momentum(df)
        tech_score = trend["score"] * 0.35 + position["score"] * 0.35 + momentum["score"] * 0.30
        tech_label = trend["label"]

        fundamental = analyze_fundamental(info, df)
    else:
        trend = {"score": 50, "label": "无数据"}
        position = {"score": 50, "label": "无数据", "ict": {}, "wave": {}}
        momentum = {"score": 50, "label": "无数据"}
        tech_score = 50
        tech_label = "数据不足"
        chart_data = []
        fundamental = {"score": 50, "label": "无数据", "detail": {}}

    total_score = tech_score * 0.35 + fundamental["score"] * 0.35 + risk["score"] * 0.30

    if total_score >= 70:
        suggestion = "持有/逢低加仓"
    elif total_score >= 50:
        suggestion = "持有观望"
    elif total_score >= 35:
        suggestion = "减仓/控制仓位"
    else:
        suggestion = "建议止损/清仓"

    detail = json.dumps({
        "trend": trend,
        "position": position,
        "momentum": momentum,
        "fundamental": fundamental,
        "risk": risk,
        "chart_data": chart_data,
    }, ensure_ascii=False, default=str)

    return Diagnosis(
        owner_key=owner_key,
        symbol=stock.symbol,
        tech_score=tech_score,
        trend_score=trend["score"],
        position_score=position["score"],
        momentum_score=momentum["score"],
        tech_label=tech_label,
        fund_score=fundamental["score"],
        industry_score=fundamental["detail"].get("industry", {}).get("score", 50),
        valuation_score=fundamental["detail"].get("valuation", {}).get("score", 50),
        growth_score=fundamental["detail"].get("growth", {}).get("score", 50),
        fund_label=fundamental["label"],
        risk_score=risk["score"],
        finance_risk_score=risk["detail"].get("finance", {}).get("score", 50),
        sentiment_score=risk["detail"].get("sentiment", {}).get("score", 50),
        risk_label=risk["label"],
        total_score=total_score,
        suggestion=suggestion,
        detail_json=detail,
    )


@router.get("/report/{symbol:pilot_stock}")
async def view_report(
    symbol: str,
    request: Request,
    from_cache: bool = Query(False),
    init: bool = Query(False),
    user: LuminaUser = Depends(require_user)
):
    context = await report_data(symbol, request, from_cache, init, user)
    if getattr(request.state, "pilot_ui", False):
        return render_page(request, "report.html", user=user, **context)
    return {"ok": True, "data": context}


@pilot_api.router.get("/reports/{symbol:pilot_stock}")
async def report_snapshot(symbol: str, request: Request, init: bool = False, user: LuminaUser = Depends(require_user)):
    context = await report_data(symbol, request, False, init, user)
    diag = context["diag"]
    detail = context["detail"]
    return {"ok": True, "data": {
        "symbol": diag.symbol, "score": diag.total_score, "suggestion": diag.suggestion,
        "updated_at": diag.created_at, "quote": context["quote"],
        "market": context["market_snapshot"], "industry": context["industry_levels"],
        "radar": context["radar_scores"], "needs_calc": bool(context["needs_calc"]),
        "analysis": {key: value for key, value in (detail.get("report_ai") or {}).items()
                     if not key.startswith("_")},
        "facts": {key: value for key, value in (detail.get("report_facts") or {}).items()
                  if key in {"financial_trend", "business_composition", "price_history",
                             "broker_reports", "techmaster_day"}},
    }}


async def report_data(symbol: str, request: Request, from_cache: bool, init: bool, user: LuminaUser):
    symbol = symbol.strip().upper()
    if not SYMBOL.fullmatch(symbol):
        raise HTTPException(422, "无效的股票代码")
    request.state.usage_symbol = symbol

    db: Session = next(get_db())
    try:
        diag = db.query(Diagnosis).filter(
            Diagnosis.owner_key == user.owner_key, func.upper(Diagnosis.symbol) == symbol
        ).order_by(Diagnosis.created_at.desc()).first()

        if not diag or init:
            if not diag:
                diag = Diagnosis(owner_key=user.owner_key, symbol=symbol)
                db.add(diag)
            else:
                diag.created_at = datetime.utcnow()
                diag.total_score = 0
            db.commit()
            db.refresh(diag)
        if diag.symbol != symbol:
            diag.symbol = symbol
            db.commit()

        stock = db.query(Stock).filter(
            Stock.owner_key == user.owner_key, func.upper(Stock.symbol) == symbol
        ).order_by(Stock.created_at.desc()).first()
        stock_id = stock.id if stock else 0

        detail = {}
        try:
            if diag.detail_json:
                detail = json.loads(diag.detail_json)
        except Exception:
            pass
        cached_report_ai = detail.get("report_ai") or {}
        diagnosis_radar = _diagnosis_radar_scores(diag)
        if not _is_effective_radar(cached_report_ai.get("radar")) and diagnosis_radar:
            cached_report_ai["radar"] = diagnosis_radar
        cached_market_snapshot = (detail.get("report_facts") or {}).get("market_snapshot") or {}

        # 首屏依赖均为互不依赖的阻塞型外部请求，并行拉取，避免串行等待。
        from app.services.vsignals_service import (
            get_eastmoney_market_facts,
            get_quote,
            get_wealth_rating,
            get_stock_info,
            get_company_briefing,
            get_stock_concepts,
        )
        from app.services.report_data_service import (
            build_report_snapshot,
            get_westock_fund_flow,
            get_westock_snapshot,
        )
        from vsignals_client import VSignalsClient

        def load_industry_levels() -> dict:
            levels = {"level1": "", "level2": "", "level3": ""}
            try:
                ind = VSignalsClient().get_security_industry(symbol)
                levels["level1"] = ind.get("level1", "")
                levels["level2"] = ind.get("level2", "")
                levels["level3"] = ind.get("level3", "")
            except Exception:
                pass
            return levels

        live_quote = {}
        try:
            # 报告顶部时间与所有行情派生模块必须使用同一份最新快照。
            # 设置上限避免行情供应商抖动时阻塞整页。
            live_quote = await asyncio.wait_for(asyncio.to_thread(get_quote, symbol), timeout=12)
            live_quote = live_quote or {}
        except Exception as exc:
            print(f"[Diagnosis Router] 实时行情刷新失败，保留最近有效快照: {exc}")

        if cached_market_snapshot:
            # 以缓存保证可用性，但每次打开报告都用实时行情覆盖日期、价格等动态字段。
            cached_industry = cached_report_ai.get("industry_levels") or {}
            head_data = {
                "quote": _merge_live_quote(cached_market_snapshot, live_quote),
                "wealth": {},
                "info": {},
                "briefing": {
                    "code": symbol,
                    "name": cached_report_ai.get("_source_name") or cached_market_snapshot.get("name"),
                    "introduction": cached_report_ai.get("company_intro"),
                    "businessScope": cached_report_ai.get("business_scope"),
                },
                "concepts": cached_report_ai.get("concepts") or [],
                "industry": {
                    "level1": cached_industry.get("level1", ""),
                    "level2": cached_industry.get("level2", ""),
                    "level3": cached_industry.get("level3", ""),
                },
                "west_snapshot": dict(cached_market_snapshot),
                "fund_flow": {
                    "MainNetFlow20D": cached_market_snapshot.get("main_net_flow_20d"),
                },
            }
        else:
            first_quote = _merge_live_quote({}, live_quote)
            head_data = {
                "quote": first_quote,
                "wealth": {},
                "info": {},
                "briefing": {},
                "concepts": [],
                "industry": {"level1": "", "level2": "", "level3": ""},
                "west_snapshot": {},
                "fund_flow": {},
            }

        quote = head_data.get("quote") or {}
        if quote.get("market_cap") in (None, "", "--") or not (head_data.get("fund_flow") or {}).get("MainNetFlow20D"):
            # 历史报告快照可能缺少市值/资金流；渲染首屏前并行线程补齐客观字段，
            # 避免页面先展示“--”再依赖浏览器脚本二次覆盖。
            market_facts = await asyncio.to_thread(get_eastmoney_market_facts, symbol)
            if quote.get("market_cap") in (None, "", "--") and market_facts.get("market_cap"):
                quote["market_cap"] = market_facts["market_cap"]
                quote["market_cap_value"] = market_facts.get("market_cap_value")
            if quote.get("pe") in (None, "", "--") and market_facts.get("pe") is not None:
                quote["pe"] = market_facts["pe"]
            if market_facts.get("main_net_flow_20d") is not None:
                head_data.setdefault("fund_flow", {})["MainNetFlow20D"] = market_facts["main_net_flow_20d"]
        if not quote.get("pe"):
            info = head_data.get("info") or {}
            if info.get("trailingPE"):
                quote["pe"] = info["trailingPE"]

        industry_levels = head_data.get("industry") or {"level1": "", "level2": "", "level3": ""}
        wealth_rating = head_data.get("wealth") or {}
        from app.services.report_data_service import fetch_vsignals_radar_scores, build_factor_insights_fallback
        radar_scores = await asyncio.to_thread(fetch_vsignals_radar_scores, symbol)
        wealth_rating = {}
        if wealth_rating:
            try:
                val_score = int(wealth_rating.get("估值因子") or 50)
                qual_score = int(wealth_rating.get("质量因子") or 50)
                safe_factor = int(wealth_rating.get("安全因子") or 0)
                safe_score = max(0, min(100, 50 + safe_factor))
                gro_score = int(wealth_rating.get("成长因子") or 50)
                exp_score = int(wealth_rating.get("预期因子") or 50)
                tre_score = int(wealth_rating.get("趋势因子") or 50)
                wealth_radar = [val_score, qual_score, safe_score, gro_score, exp_score, tre_score]
                if _is_effective_radar(wealth_radar):
                    radar_scores = wealth_radar
            except Exception as e:
                print(f"[Diagnosis Router] Mapping wealth rating to radar scores failed: {e}")

        report_ai = _ensure_report_ai_defaults(detail)
        if report_ai.get('market_metrics_version') != 5:
            for field in ('swap_advice', 'optimize_advice'):
                report_ai.pop(field, None)
            for group in ('swap', 'optimize'):
                report_ai[group] = []
        for group in ('swap', 'optimize'):
            report_ai[group] = (report_ai.get(group) or [])[:4]
        report_ai['radar'] = radar_scores
        report_ai['radar_source'] = 'vsignals_overview'
        if (report_ai.get('factor_insights') or {}).get('_scores') != radar_scores:
            report_ai['factor_insights'] = build_factor_insights_fallback(radar_scores)
        try:
            briefing = head_data.get("briefing") or {}
            if briefing.get("code") in (None, "", symbol):
                intro = (briefing.get("introduction") or briefing.get("basic") or "").strip()
                business = (briefing.get("businessScope") or briefing.get("mainBusiness") or "").strip()
                if intro and report_ai.get("company_intro") in (None, "", "数据加载中...", "加载中...", "暂无公司简介"):
                    report_ai["company_intro"] = intro
                if business and report_ai.get("business_scope") in (None, "", "数据加载中...", "加载中...", "暂无主营业务数据"):
                    report_ai["business_scope"] = business
                concepts = head_data.get("concepts") or []
                if concepts:
                    report_ai["concepts"] = concepts
                report_ai["_source_symbol"] = symbol
                if briefing.get("name"):
                    report_ai["_source_name"] = briefing.get("name")
        except Exception as e:
            print(f"[Diagnosis Router] 首屏公司简介加载失败: {e}")

        report_facts = detail.setdefault("report_facts", {})
        market_snapshot = build_report_snapshot(
            symbol,
            quote=quote,
            snapshot=head_data.get("west_snapshot") or {},
            fund_flow=head_data.get("fund_flow") or {},
        )
        report_facts["market_snapshot"] = market_snapshot
        snapshot_key = f"{market_snapshot.get('date')}|{market_snapshot.get('pe')}|{market_snapshot.get('main_net_flow_20d')}"
        dynamic_stale = report_ai.get("_snapshot_key") != snapshot_key
        previous_market_date = str(cached_market_snapshot.get("date") or "")[:10]
        current_market_date = str(market_snapshot.get("date") or "")[:10]
        market_date_changed = bool(current_market_date and current_market_date != previous_market_date)
        if market_date_changed or (init and dynamic_stale):
            _invalidate_market_dependent_cache(detail)
            report_ai = _ensure_report_ai_defaults(detail)
        # 使用 stale-while-revalidate：有旧结果时先展示，再由前端后台更新。
        # 只有首次访问/无缓存时才清空动态区，避免 init=1 出现整页骨架等待。
        has_dynamic_cache = bool(
            report_ai.get("highlights")
            or report_ai.get("risks")
            or report_ai.get("top5")
            or (report_ai.get("market") or {}).get("trend") not in (None, "", "--", "数据加载中...")
        )
        if dynamic_stale and not has_dynamic_cache:
            _reset_report_dynamic_sections(report_ai)
        quote.update({
            "name": market_snapshot.get("name") or quote.get("name"),
            "date": market_snapshot.get("date") or quote.get("date"),
            "time": market_snapshot.get("time") or quote.get("time"),
            "datetime": market_snapshot.get("datetime") or quote.get("datetime"),
            "price": market_snapshot.get("price") or quote.get("price"),
            "prev_close": market_snapshot.get("prev_close") or quote.get("prev_close"),
            "change": market_snapshot.get("change") if market_snapshot.get("change") is not None else quote.get("change"),
            "change_pct": market_snapshot.get("change_pct") if market_snapshot.get("change_pct") is not None else quote.get("change_pct"),
            "turnover_rate": market_snapshot.get("turnover_rate") if market_snapshot.get("turnover_rate") is not None else quote.get("turnover_rate"),
            "pe": market_snapshot.get("pe") if market_snapshot.get("pe") is not None else quote.get("pe"),
            "market_cap": market_snapshot.get("market_cap") or quote.get("market_cap"),
            "target_low": market_snapshot.get("target_low") or quote.get("target_low"),
            "target_high": market_snapshot.get("target_high") or quote.get("target_high"),
            "target_avg": market_snapshot.get("target_avg") or quote.get("target_avg"),
            "target_source": market_snapshot.get("target_source") or quote.get("target_source"),
            "forecast_institutions": market_snapshot.get("forecast_institutions") or quote.get("forecast_institutions"),
        })

        report_ai["_pending_snapshot_key"] = snapshot_key
        try:
            if getattr(diag, "id", None):
                diag.detail_json = json.dumps(detail, ensure_ascii=False, default=str)
                db.commit()
        except Exception as e:
            db.rollback()
            print(f"[Diagnosis Router] 首屏报告缓存回写失败: {e}")

        context = {
            "diag": diag,
            "stock": stock,
            "detail": detail,
            "from_cache": from_cache,
            "stock_id": stock_id,
            "quote": quote,
            "market_snapshot": market_snapshot,
            "industry_levels": industry_levels,
            "wealth_rating": wealth_rating,
            "radar_scores": radar_scores,
            "needs_calc": 1 if (init or not diag.total_score) else 0
        }
        db.refresh(diag)
        if stock is not None:
            db.refresh(stock)
        return context
    finally:
        db.close()


# ── 异步计算 API ──

@router.get("/api/search-stock")
def api_search_stock(keyword: str = Query(..., description="股票代码、简称或拼音关键字")):
    """股票搜索下拉候选，接口形态参考 tech-master 的 /api/search-stock。"""
    try:
        items = search_stocks(keyword)
        data = [
            {
                "code": item.get("code") or "",
                "name": item.get("name") or "",
                "type": item.get("type"),
                "type_name": item.get("type_name") or item.get("typeName") or "",
            }
            for item in items
            if item.get("code")
        ][:12]
        return {"success": True, "data": data}
    except Exception as e:
        print(f"[Diagnosis API] 股票搜索失败: {e}")
        return {"success": False, "data": [], "error": str(e)}

@router.post("/api/calc-tech/{symbol:pilot_stock}")
async def api_calc_tech(symbol: str, user: LuminaUser = Depends(require_user)):
    """异步计算技术面"""
    db: Session = next(get_db())
    try:
        diag = db.query(Diagnosis).filter(
            Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol
        ).order_by(Diagnosis.created_at.desc()).first()
        if not diag: return {"ok": False, "error": "记录不存在"}

        # 获取 K 线
        kline = get_kline_data(symbol, period="day", count=250)
        chart_data = kline.get("chart_data", [])

        if not kline.get("available") or not chart_data:
            return {"ok": False, "error": "无法获取行情"}

        df = pd.DataFrame({
            "Date": pd.to_datetime([r[0] for r in chart_data]),
            "Open": [r[1] for r in chart_data],
            "Close": [r[2] for r in chart_data],
            "Low": [r[3] for r in chart_data],
            "High": [r[4] for r in chart_data],
            "Volume": [r[5] for r in chart_data],
        }).sort_values("Date").reset_index(drop=True)

        trend = analyze_trend(df)
        position = analyze_position(df)
        momentum = analyze_momentum(df)
        
        diag.tech_score = trend["score"] * 0.35 + position["score"] * 0.35 + momentum["score"] * 0.30
        diag.trend_score = trend["score"]
        diag.position_score = position["score"]
        diag.momentum_score = momentum["score"]
        diag.tech_label = trend["label"]

        # 更新 detail_json
        detail = json.loads(diag.detail_json) if diag.detail_json else {}
        detail.update({"trend": trend, "position": position, "momentum": momentum, "chart_data": chart_data})
        diag.detail_json = json.dumps(detail, ensure_ascii=False, default=str)
        
        db.commit()
        return {"ok": True, "data": {
            "tech_score": diag.tech_score,
            "trend": trend, "position": position, "momentum": momentum,
            "chart_data": chart_data
        }}
    finally:
        db.close()


@router.post("/api/calc-fund/{symbol:pilot_stock}")
async def api_calc_fund(symbol: str, user: LuminaUser = Depends(require_user)):
    """异步计算基本面"""
    db: Session = next(get_db())
    try:
        diag = db.query(Diagnosis).filter(
            Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol
        ).order_by(Diagnosis.created_at.desc()).first()
        if not diag: return {"ok": False, "error": "记录不存在"}

        # 需要 K 线计算均线等
        kline = get_kline_data(symbol, period="day", count=60)
        chart_data = kline.get("chart_data", [])
        df = pd.DataFrame()
        if chart_data:
            df = pd.DataFrame({"Close": [r[2] for r in chart_data]})

        info = get_stock_info(symbol) or {}
        fundamental = analyze_fundamental(info, df)

        diag.fund_score = fundamental["score"]
        diag.fund_label = fundamental["label"]
        diag.industry_score = fundamental["detail"].get("industry", {}).get("score", 50)
        diag.valuation_score = fundamental["detail"].get("valuation", {}).get("score", 50)
        diag.growth_score = fundamental["detail"].get("growth", {}).get("score", 50)

        detail = json.loads(diag.detail_json) if diag.detail_json else {}
        detail["fundamental"] = fundamental
        diag.detail_json = json.dumps(detail, ensure_ascii=False, default=str)
        
        db.commit()
        return {"ok": True, "data": fundamental}
    finally:
        db.close()


@router.post("/api/calc-risk/{symbol:pilot_stock}")
async def api_calc_risk(symbol: str, user: LuminaUser = Depends(require_user)):
    """异步计算风险识别与资讯"""
    db: Session = next(get_db())
    try:
        diag = db.query(Diagnosis).filter(
            Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol
        ).order_by(Diagnosis.created_at.desc()).first()
        if not diag: return {"ok": False, "error": "记录不存在"}

        stock = db.query(Stock).filter(Stock.owner_key == user.owner_key, Stock.symbol == symbol).first()
        risk = analyze_risk_fast(symbol, name=stock.name if stock else "", industry=stock.industry if stock else "")

        diag.risk_score = risk["score"]
        diag.risk_label = risk["label"]
        # 风险识别细项
        diag.finance_risk_score = risk["detail"]["finance"].get("score", 50)
        diag.sentiment_score = risk["detail"]["official"].get("score", 50)

        detail = json.loads(diag.detail_json) if diag.detail_json else {}
        detail["risk"] = risk
        diag.detail_json = json.dumps(detail, ensure_ascii=False, default=str)
        
        # 计算总分 (维持权重: 技术35%, 基础35%, 风险30%)
        diag.total_score = diag.tech_score * 0.35 + diag.fund_score * 0.35 + diag.risk_score * 0.30
        if diag.total_score >= 70: diag.suggestion = "持有/逢低加仓"
        elif diag.total_score >= 50: diag.suggestion = "持有观望"
        elif diag.total_score >= 35: diag.suggestion = "减仓/控制仓位"
        else: diag.suggestion = "建议止损/清仓"

        db.commit()
        return {"ok": True, "data": {
            "risk": risk,
            "total_score": diag.total_score,
            "suggestion": diag.suggestion
        }}
    finally:
        db.close()


@router.get("/api/performance/{symbol:pilot_stock}")
async def api_performance(symbol: str, user: LuminaUser = Depends(require_user)):
    """获取个股与指数的阶段表现对比"""
    db: Session = next(get_db())
    try:
        stock = db.query(Stock).filter(Stock.owner_key == user.owner_key, Stock.symbol == symbol).first()
        if not stock or not stock.buy_date:
            return {"ok": False, "error": "无买入日期数据"}

        from datetime import datetime
        from app.services.vsignals_service import get_kline_data, get_quote

        b_date = stock.buy_date
        b_date_str = b_date.strftime('%Y-%m-%d')
        days = (datetime.utcnow() - b_date).days

        # 1. 获取个股历史与现价
        stock_data = get_kline_data(symbol, period="day", count=max(days + 30, 30))
        if not stock_data.get("available") or not stock_data.get("dates"):
            return {"ok": False, "error": "无法获取个股历史行情"}

        # 寻找买入日或其后的第一个交易日的价格
        dates = stock_data["dates"]
        closes = stock_data["closes"]
        start_price = None
        for idx, date_str in enumerate(dates):
            if date_str >= b_date_str:
                start_price = closes[idx]
                break
        if start_price is None:
            start_price = closes[-1]

        # 获取现价
        q = get_quote(symbol)
        curr_price = q["price"] if q and q.get("price") is not None else closes[-1]

        stock_return = (curr_price - start_price) / start_price * 100 if start_price else 0

        # 2. 获取大盘指数历史
        idx_return = 0
        idx_data = get_kline_data("000001.SH", period="day", count=max(days + 30, 30))
        if idx_data.get("available") and idx_data.get("dates"):
            idx_dates = idx_data["dates"]
            idx_closes = idx_data["closes"]
            idx_start = None
            for idx, date_str in enumerate(idx_dates):
                if date_str >= b_date_str:
                    idx_start = idx_closes[idx]
                    break
            if idx_start is None:
                idx_start = idx_closes[-1]

            idx_curr = idx_closes[-1]
            idx_return = (idx_curr - idx_start) / idx_start * 100 if idx_start else 0

        return {
            "ok": True,
            "data": {
                "stock_return": round(stock_return, 2),
                "index_return": round(idx_return, 2),
                "relative_return": round(stock_return - idx_return, 2),
                "buy_price": round(start_price, 3) if start_price else 0,
                "curr_price": round(curr_price, 3),
            }
        }
    except Exception as e:
        print(f"[Diagnosis API] 阶段表现计算失败: {e}")
        return {"ok": False, "error": str(e)}
    finally:
        db.close()
@router.post("/api/complete-llm/{symbol:pilot_stock}")
async def complete_llm_summary(
    symbol: str,
    user: LuminaUser = Depends(require_user),
):
    """异步补全 LLM 风控总结（前端轮询调用）"""
    import json as json_mod
    db: Session = next(get_db())
    try:
        diag = db.query(Diagnosis).filter(
            Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol
        ).order_by(Diagnosis.created_at.desc()).first()

        if not diag:
            return {"ok": False, "error": "诊断不存在"}

        detail = json_mod.loads(diag.detail_json)
        risk_data = detail.get("risk", {})

        # 如果已有 LLM 总结，直接返回
        if risk_data.get("llm_summary"):
            return {"ok": True, "data": {"llm_summary": risk_data["llm_summary"], "complete": True}}

        # 获取 stock 信息
        stock = db.query(Stock).filter(
            Stock.owner_key == user.owner_key, Stock.symbol == symbol
        ).first()

        # 调用 LLM
        llm_summary = complete_risk_llm(
            symbol,
            name=stock.name if stock else "",
            industry=stock.industry if stock else "",
            risk_data=risk_data,
        )

        if llm_summary:
            # 更新 detail_json 中的 llm_summary
            risk_data["llm_summary"] = llm_summary
            detail["risk"] = risk_data
            diag.detail_json = json_mod.dumps(detail, ensure_ascii=False, default=str)
            db.commit()
            return {"ok": True, "data": {"llm_summary": llm_summary, "complete": True}}
        else:
            return {"ok": True, "data": {"llm_summary": "", "complete": False}}

    except Exception as e:
        print(f"[Diagnosis] LLM补全失败: {e}")
        return {"ok": False, "error": str(e)}
    finally:
        db.close()


@router.post("/api/calc-report/{symbol:pilot_stock}")
def api_calc_report(symbol: str, user: LuminaUser = Depends(require_user)):
    """计算客观综合评分；阻塞型金融数据在 FastAPI 线程池内执行。"""
    db: Session = next(get_db())
    try:
        diag = db.query(Diagnosis).filter(
            Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol
        ).order_by(Diagnosis.created_at.desc()).first()
        
        if not diag:
            return {"ok": False, "error": "记录不存在"}

        detail = json.loads(diag.detail_json) if diag.detail_json else {}

        # 检查是否已有缓存
        if USE_CACHE and "report_ai" in detail and diag.total_score > 0:
            return {"ok": True, "data": detail["report_ai"]}

        # 准备行情与基本面/风险数据以供 LLM 提炼
        stock = db.query(Stock).filter(
            Stock.owner_key == user.owner_key, Stock.symbol == symbol
        ).first()
        
        from app.services.vsignals_service import get_quote, get_stock_info, get_kline_data
        quote_info = get_quote(symbol) or {}
        
        # 补全基础数据计算
        if not USE_CACHE or not diag.tech_score:
            kline = get_kline_data(symbol, period="day", count=250)
            chart_data = kline.get("chart_data", [])
            if kline.get("available") and chart_data:
                import pandas as pd
                from app.engines.trend import analyze_trend
                from app.engines.position import analyze_position
                from app.engines.momentum import analyze_momentum
                df = pd.DataFrame({
                    "Date": pd.to_datetime([r[0] for r in chart_data]),
                    "Open": [r[1] for r in chart_data],
                    "Close": [r[2] for r in chart_data],
                    "Low": [r[3] for r in chart_data],
                    "High": [r[4] for r in chart_data],
                    "Volume": [r[5] for r in chart_data],
                }).sort_values("Date").reset_index(drop=True)
                trend = analyze_trend(df)
                position = analyze_position(df)
                momentum = analyze_momentum(df)
                diag.tech_score = trend["score"] * 0.35 + position["score"] * 0.35 + momentum["score"] * 0.30
                diag.trend_score = trend["score"]
                diag.position_score = position["score"]
                diag.momentum_score = momentum["score"]
                diag.tech_label = trend["label"]
                detail.update({"trend": trend, "position": position, "momentum": momentum, "chart_data": chart_data})
                
        if not USE_CACHE or not diag.fund_score:
            import pandas as pd
            from app.engines.fundamental import analyze_fundamental
            info = get_stock_info(symbol) or {}
            chart_data = detail.get("chart_data", [])
            df = pd.DataFrame()
            if chart_data:
                df = pd.DataFrame({"Close": [r[2] for r in chart_data]})
            fundamental = analyze_fundamental(info, df)
            diag.fund_score = fundamental["score"]
            diag.fund_label = fundamental["label"]
            diag.industry_score = fundamental["detail"].get("industry", {}).get("score", 50)
            diag.valuation_score = fundamental["detail"].get("valuation", {}).get("score", 50)
            diag.growth_score = fundamental["detail"].get("growth", {}).get("score", 50)
            detail["fundamental"] = fundamental
            
        if not USE_CACHE or not diag.risk_score:
            from app.engines.risk import analyze_risk_fast
            risk = analyze_risk_fast(symbol, name=stock.name if stock else "", industry=stock.industry if stock else "")
            diag.risk_score = risk["score"]
            diag.risk_label = risk["label"]
            diag.finance_risk_score = risk["detail"]["finance"].get("score", 50)
            diag.sentiment_score = risk["detail"]["official"].get("score", 50)
            detail["risk"] = risk

        diag.total_score = diag.tech_score * 0.35 + diag.fund_score * 0.35 + diag.risk_score * 0.30
        if diag.total_score >= 70: diag.suggestion = "持有/逢低加仓"
        elif diag.total_score >= 50: diag.suggestion = "持有观望"
        elif diag.total_score >= 35: diag.suggestion = "减仓/控制仓位"
        else: diag.suggestion = "建议止损/清仓"

        # calc-report 只负责三大客观引擎评分，不再重复执行研究报告与 LLM。
        # 亮点、策略、换股等主观模块由各自端点独立异步加载。
        report_ai = _ensure_report_ai_defaults(detail)
        from app.services.report_data_service import fetch_vsignals_radar_scores
        radar = fetch_vsignals_radar_scores(symbol)
        if _is_effective_radar(radar):
            report_ai["radar"] = radar
        
        diag.total_score = diag.tech_score * 0.35 + diag.fund_score * 0.35 + diag.risk_score * 0.30
        if diag.total_score >= 70: diag.suggestion = "持有/逢低加仓"
        elif diag.total_score >= 50: diag.suggestion = "持有观望"
        elif diag.total_score >= 35: diag.suggestion = "减仓/控制仓位"
        else: diag.suggestion = "建议止损/清仓"
        
        diag.detail_json = json.dumps(detail, ensure_ascii=False, default=str)
        db.commit()
        
        return {"ok": True, "data": detail["report_ai"], "score": diag.total_score, "suggestion": diag.suggestion}
    except Exception as e:
        print(f"[Diagnosis API] 综合报告计算失败: {e}")
        return {"ok": False, "error": str(e)}
    finally:
        db.close()

@router.get("/api/report-ai/basic/{symbol:pilot_stock}")
def api_report_ai_basic(
    symbol: str,
    refresh: bool = Query(False),
    db: Session = Depends(get_db), user: LuminaUser = Depends(require_user),
):
    from app.services.vsignals_service import get_company_briefing, get_eastmoney_company_info, get_stock_concepts
    from vsignals_client import VSignalsClient

    stock = db.query(Stock).filter(Stock.owner_key == user.owner_key, Stock.symbol == symbol).first()
    diag = db.query(Diagnosis).filter(Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol).order_by(Diagnosis.created_at.desc()).first()
    detail = json.loads(diag.detail_json) if diag and diag.detail_json else {}
    cached_ai = _ensure_report_ai_defaults(detail)
    from app.services.report_data_service import fetch_vsignals_radar_scores, build_factor_insights_fallback
    diagnosis_radar = _diagnosis_radar_scores(diag)
    cached_radar = cached_ai.get("radar")
    effective_radar = fetch_vsignals_radar_scores(symbol)

    memory_cached = _BASIC_FACTS_CACHE.get((user.owner_key, symbol))
    from app.services.cache_freshness import shanghai_day
    if memory_cached and time.time() - memory_cached[0] < 3600 and memory_cached[1].get("basic_cache_day") == shanghai_day() and not refresh:
        memory_data = {**memory_cached[1], "cache_hit": True}
        memory_data['radar'] = effective_radar
        if (memory_data.get('factor_insights') or {}).get('_scores') != effective_radar:
            memory_data['factor_insights'] = build_factor_insights_fallback(effective_radar)
        return {"ok": True, "data": memory_data}

    cached_intro = str(cached_ai.get("company_intro") or "").strip()
    cached_business = str(cached_ai.get("business_scope") or "").strip()
    cached_concepts = cached_ai.get("concepts") or []
    cached_industry = cached_ai.get("industry_levels") or {}
    cache_complete = (
        cached_intro not in {"", "数据加载中...", "加载中...", "暂无公司简介"}
        and cached_business not in {"", "数据加载中...", "加载中...", "暂无主营业务数据"}
        and bool(cached_concepts)
        and any(cached_industry.get(key) for key in ("level1", "level2", "level3"))
    )
    if cache_complete and cached_ai.get("basic_cache_day") == shanghai_day() and not refresh:
        return {
            "ok": True,
            "data": {
                "_source_symbol": symbol,
                "_source_name": cached_ai.get("_source_name") or (stock.name if stock else symbol),
                "company_intro": cached_intro,
                "business_scope": cached_business,
                "concepts": cached_concepts,
                "industry_levels": cached_industry,
                "radar": effective_radar,
                "factor_insights": cached_ai.get("factor_insights") if (cached_ai.get("factor_insights") or {}).get('_scores') == effective_radar else build_factor_insights_fallback(effective_radar),
                "v_score": cached_ai.get("v_score") or 0,
                "cache_hit": True,
            },
        }

    def load_industry() -> dict:
        try:
            return VSignalsClient().get_security_industry(symbol) or {}
        except Exception:
            return {}

    def load_eastmoney() -> dict:
        try:
            info = get_eastmoney_company_info(symbol) or {}
            symbol_code = symbol.split(".")[0] if "." in symbol else symbol
            if info.get("securityCode") and str(info.get("securityCode")) != symbol_code:
                return {}
            return info
        except Exception:
            return {}

    # 四个客观源同时读取并设置首屏硬截止，任何单一外部源都不能拖住返回。
    pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="basic-facts")
    futures = {
        "briefing": pool.submit(get_company_briefing, symbol),
        "concepts": pool.submit(get_stock_concepts, symbol),
        "industry": pool.submit(load_industry),
        "eastmoney": pool.submit(load_eastmoney),
    }
    done, _ = wait(futures.values(), timeout=1.2)

    def completed_value(key: str, fallback):
        future = futures[key]
        if future not in done:
            return fallback
        try:
            return future.result() or fallback
        except Exception:
            return fallback

    briefing_info = completed_value("briefing", {})
    concepts = completed_value("concepts", [])
    industry_info = completed_value("industry", {})
    eastmoney_info = completed_value("eastmoney", {})
    pool.shutdown(wait=False, cancel_futures=True)

    # VSignals 简介超时则使用已并行完成的东方财富资料兜底。
    if not briefing_info and eastmoney_info:
        briefing_info = eastmoney_info

    expected_name = (stock.name if stock else "") or (briefing_info.get("name") if briefing_info else "") or ""
    industry_levels = (industry_info.get("industry") or industry_info.get("data") or []) if isinstance(industry_info, dict) else []
    if not industry_levels:
        industry_levels = briefing_info.get("industry") if briefing_info else []
    industry = ""
    if isinstance(industry_levels, list) and industry_levels:
        industry = industry_levels[0].get("name") or ""
    if not industry:
        industry = stock.industry if stock else "通用行业"

    if briefing_info and briefing_info.get("code") and briefing_info.get("code") != symbol:
        print(f"[Diagnosis API] 丢弃错配 VSignals 简介: expect={symbol}, got={briefing_info.get('code')}")
        briefing_info = None
    
    def first_text(*values: object, fallback: str = "") -> str:
        for value in values:
            if value is None:
                continue
            text = str(value).strip()
            if text and text not in {"数据加载中...", "加载中...", "--", "None"}:
                return text
        return fallback

    real_brief_intro = first_text(
        briefing_info.get("introduction") if briefing_info else None,
        briefing_info.get("basic") if briefing_info else None,
        cached_ai.get("company_intro"),
        fallback="暂无公司简介"
    )

    business_scope = first_text(
        briefing_info.get("businessScope") if briefing_info else None,
        briefing_info.get("mainBusiness") if briefing_info else None,
        cached_ai.get("business_scope"),
        fallback="暂无主营业务数据"
    )

    if eastmoney_info.get("concepts"):
        for concept in eastmoney_info["concepts"]:
            if concept not in concepts:
                concepts.append(concept)

    normalized_industry = {"level1": "", "level2": "", "level3": ""}
    if isinstance(industry_info, dict):
        for key in normalized_industry:
            normalized_industry[key] = industry_info.get(key) or ""
    if isinstance(industry_levels, list):
        for idx, item in enumerate(industry_levels[:3]):
            normalized_industry[f"level{idx + 1}"] = item.get("name") or normalized_industry[f"level{idx + 1}"]
    if not normalized_industry["level1"]:
        normalized_industry["level1"] = industry or (stock.industry if stock else "")

    from app.services.report_data_service import build_llm_factor_insights
    factor_insights = build_llm_factor_insights(
        symbol,
        expected_name,
        normalized_industry.get("level3") or normalized_industry.get("level1") or "",
        effective_radar,
    )

    data = {
        "_source_symbol": symbol,
        "_source_name": expected_name,
        "company_intro": real_brief_intro,
        "business_scope": business_scope,
        "concepts": concepts,
        "industry_levels": normalized_industry,
        "radar": effective_radar,
        "factor_insights": factor_insights,
        "v_score": cached_ai.get("v_score") or 0,
        "cache_hit": False,
        "basic_cache_day": shanghai_day(),
    }
    if (
        real_brief_intro != "暂无公司简介"
        and business_scope != "暂无主营业务数据"
        and concepts
        and any(normalized_industry.values())
    ):
        _BASIC_FACTS_CACHE[(user.owner_key, symbol)] = (time.time(), data)

    try:
        if diag:
            # 与并行 research-facts 合并最新数据库状态，避免相互覆盖缓存字段。
            db.refresh(diag)
            latest_detail = json.loads(diag.detail_json) if diag.detail_json else {}
            report_ai = latest_detail.setdefault("report_ai", {})
            report_ai.update(data)
            _safe_persist_detail(db, diag, latest_detail, "基础资料")
    except Exception as e:
        db.rollback()
        print(f"[Diagnosis API] 基础资料缓存回写失败: {e}")

    return {
        "ok": True,
        "data": data
    }

@router.get("/api/report-ai/highlights-risks/{symbol:pilot_stock}")
def api_report_ai_highlights_risks(symbol: str, db: Session = Depends(get_db), user: LuminaUser = Depends(require_user)):
    try:
        detail = {}
        diag = db.query(Diagnosis).filter(Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol).order_by(Diagnosis.created_at.desc()).first()
        if diag and diag.detail_json:
            detail = json.loads(diag.detail_json)

        from app.services.report_data_service import build_highlights_and_risks
        # 首屏只返回确定性亮点/风险规则结果，行业 LLM 辨析由后续投顾模块处理。
        result = build_highlights_and_risks(symbol, detail, include_llm=False)
        data = {
            "highlights": result["highlights"],
            "highlights_version": 2,
            "highlights_cache_hour": int(time.time() // 3600),
            "risks": result["risks"],
            "financial_risk_summary": result.get("financial_risk_summary") or {},
            "recent_news": ((result.get("facts") or {}).get("news") or [])[:10],
        }

        if diag:
            report_ai = detail.setdefault("report_ai", {})
            report_ai.update(data)
            report_facts = detail.setdefault("report_facts", {})
            report_facts.update(result.get("facts", {}))
            snapshot = report_facts.get("market_snapshot") or {}
            if snapshot:
                report_ai["_snapshot_key"] = f"{snapshot.get('date')}|{snapshot.get('pe')}|{snapshot.get('main_net_flow_20d')}"
            _safe_persist_detail(db, diag, detail, "亮点风险")
        return {"ok": True, "data": data}
    except Exception as e:
        db.rollback()
        print(f"[Diagnosis API] 亮点风险生成失败: {e}")
        return {"ok": False, "error": str(e)}


@router.get("/api/report-ai/financial-risk/{symbol:pilot_stock}")
def api_report_ai_financial_risk(symbol: str, db: Session = Depends(get_db), user: LuminaUser = Depends(require_user)):
    """财务风险客观扫描快接口，不包含新闻聚合和任何 LLM 加工。"""
    try:
        from app.services.report_data_service import build_financial_risk_scan

        data = build_financial_risk_scan(symbol, include_llm=True)
        diag = db.query(Diagnosis).filter(Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol).order_by(Diagnosis.created_at.desc()).first()
        if diag:
            detail = json.loads(diag.detail_json) if diag.detail_json else {}
            detail.setdefault("report_ai", {})["financial_risk_summary"] = data
            _safe_persist_detail(db, diag, detail, "财务风险扫描")
        return {"ok": True, "data": data}
    except Exception as e:
        db.rollback()
        print(f"[Diagnosis API] 财务风险客观扫描失败: {e}")
        return {"ok": False, "error": str(e)}


@router.post("/api/report-ai/news-summary/{symbol:pilot_stock}")
def api_report_ai_news_summary(
    symbol: str,
    refresh: bool = Query(False),
    db: Session = Depends(get_db), user: LuminaUser = Depends(require_user),
):
    """对腾讯近期新闻 Top10 做异步摘要和情绪研判。"""
    try:
        from app.services.news_sentiment_service import news_signature, summarize_news_sentiment
        from app.services.report_data_service import get_westock_news

        diag = db.query(Diagnosis).filter(Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol).order_by(Diagnosis.created_at.desc()).first()
        detail = json.loads(diag.detail_json) if diag and diag.detail_json else {}
        from app.services.cache_freshness import fresh_timestamp
        facts = detail.get("report_facts") or {}
        news = (facts.get("news") or [])[:10]
        now = time.time()
        fetched_at = facts.get("news_fetched_at")
        if refresh or not fresh_timestamp(fetched_at, 3600, now) or not news:
            news = (get_westock_news(symbol, limit=10) or [])[:10]
            fetched_at = now
        signature = news_signature(news)
        cached = (detail.get("report_ai") or {}).get("news_summary") or {}
        if (
            not refresh
            and fresh_timestamp(cached.get("fetched_at"), 3600, now)
            and cached.get("signature") == signature
            and cached.get("summary")
            and str(cached.get("source") or "").startswith("慧投AI")
        ):
            counts = cached.get("counts") or {}
            positive = max(0, min(len(news), int(counts.get("positive") or 0)))
            negative = max(0, min(len(news) - positive, int(counts.get("negative") or 0)))
            cached["counts"] = {
                "positive": positive,
                "neutral": len(news) - positive - negative,
                "negative": negative,
            }
            return {"ok": True, "data": cached}
        snapshot = (detail.get("report_facts") or {}).get("market_snapshot") or {}
        stock = db.query(Stock).filter(Stock.owner_key == user.owner_key, Stock.symbol == symbol).order_by(Stock.created_at.desc()).first()
        data = summarize_news_sentiment(symbol, snapshot.get("name") or (stock.name if stock else symbol), news)
        data["signature"] = signature
        data["fetched_at"] = now
        if diag:
            detail.setdefault("report_ai", {})["news_summary"] = data
            detail.setdefault("report_facts", {})["news"] = news
            detail["report_facts"]["news_fetched_at"] = fetched_at
            _safe_persist_detail(db, diag, detail, "新闻摘要")
        return {"ok": True, "data": data}
    except Exception as e:
        db.rollback()
        print(f"[Diagnosis API] 新闻摘要生成失败: {e}")
        return {"ok": False, "error": str(e)}


@router.get("/api/report-ai/broker-reports/{symbol:pilot_stock}")
def api_report_ai_broker_reports(symbol: str, refresh: bool = Query(False), db: Session = Depends(get_db), user: LuminaUser = Depends(require_user)):
    """近一月券商研报事实层：按上海自然日缓存，手动刷新绕过缓存。"""
    try:
        from app.services.broker_research_service import fetch_broker_reports

        diag = db.query(Diagnosis).filter(Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol).order_by(Diagnosis.created_at.desc()).first()
        detail = json.loads(diag.detail_json) if diag and diag.detail_json else {}
        data = fetch_broker_reports(symbol, symbol, refresh=refresh)
        if diag:
            detail.setdefault("report_facts", {})["broker_reports"] = data
            _safe_persist_detail(db, diag, detail, "券商研报")
        return {"ok": True, "data": data}
    except Exception as e:
        db.rollback()
        print(f"[Diagnosis API] 券商研报查询失败: {e}")
        return {"ok": False, "error": str(e)}


@router.post("/api/report-ai/broker-summary/{symbol:pilot_stock}")
def api_report_ai_broker_summary(symbol: str, db: Session = Depends(get_db), user: LuminaUser = Depends(require_user)):
    """券商研报观点层：在事实研报到达后异步生成共识与分歧。"""
    try:
        from app.services.broker_research_service import fetch_broker_reports, summarize_broker_reports

        diag = db.query(Diagnosis).filter(Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol).order_by(Diagnosis.created_at.desc()).first()
        detail = json.loads(diag.detail_json) if diag and diag.detail_json else {}
        facts = (detail.get("report_facts") or {}).get("broker_reports") or {}
        snapshot = (detail.get("report_facts") or {}).get("market_snapshot") or {}
        stock = db.query(Stock).filter(Stock.owner_key == user.owner_key, Stock.symbol == symbol).order_by(Stock.created_at.desc()).first()
        name = snapshot.get("name") or (stock.name if stock else symbol)
        facts = fetch_broker_reports(symbol, symbol)
        cache = (detail.get("report_ai") or {}).get("broker_summary") or {}
        cache_key = f"{facts.get('cache_key')}|{facts.get('content_key')}"
        if cache.get("cache_key") == cache_key and cache.get("summary"):
            return {"ok": True, "data": cache}
        data = summarize_broker_reports(symbol, name, facts)
        data["cache_key"] = cache_key
        if diag:
            detail.setdefault("report_facts", {})["broker_reports"] = facts
            detail.setdefault("report_ai", {})["broker_summary"] = data
            _safe_persist_detail(db, diag, detail, "券商观点总结")
        return {"ok": True, "data": data}
    except Exception as e:
        db.rollback()
        print(f"[Diagnosis API] 券商观点总结失败: {e}")
        return {"ok": False, "error": str(e)}


@router.get("/api/report-ai/market-swap/{symbol:pilot_stock}")
@router.post("/api/report-ai/market-swap/{symbol:pilot_stock}")
def api_report_ai_market_swap(symbol: str, refresh: bool = Query(False), db: Session = Depends(get_db), user: LuminaUser = Depends(require_user)):
    try:
        detail = {}
        diag = db.query(Diagnosis).filter(Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol).order_by(Diagnosis.created_at.desc()).first()
        if diag and diag.detail_json:
            detail = json.loads(diag.detail_json)

        from app.services.report_data_service import build_market_swap_fast
        if refresh:
            from app.services.market_allocation_service import fetch_market_recommended_industries
            fetch_market_recommended_industries(refresh=True)
        modules = build_market_swap_fast(symbol, detail)
        data = {
            "market_metrics_version": 5,
            "allocation_cache_day": datetime.now(__import__('zoneinfo').ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d'),
            "top5": modules.get("top5", []),
            "strategy": modules.get("strategy", {}),
            "market": modules.get("market", {}),
            "swap": modules.get("swap", []),
            "optimize": modules.get("optimize", []),
            "market_allocation_view": (modules.get("facts") or {}).get("market_allocation_view") or {},
        }

        if diag:
            report_ai = detail.setdefault("report_ai", {})
            report_ai.update(data)
            report_facts = detail.setdefault("report_facts", {})
            report_facts.update(modules.get("facts", {}))
            snapshot = report_facts.get("market_snapshot") or {}
            if snapshot:
                report_ai["_snapshot_key"] = f"{snapshot.get('date')}|{snapshot.get('pe')}|{snapshot.get('main_net_flow_20d')}"
            _safe_persist_detail(db, diag, detail, "策略模块")
        return {"ok": True, "data": data}
    except Exception as e:
        db.rollback()
        print(f"[Diagnosis API] 策略模块生成失败: {e}")
        return {"ok": False, "error": str(e)}


@router.get("/api/report-ai/deep-facts/{symbol:pilot_stock}")
def api_report_ai_deep_facts(symbol: str, db: Session = Depends(get_db), user: LuminaUser = Depends(require_user)):
    try:
        from app.services.report_data_service import build_deep_research_facts

        data = build_deep_research_facts(symbol)
        diag = db.query(Diagnosis).filter(Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol).order_by(Diagnosis.created_at.desc()).first()
        if diag:
            detail = json.loads(diag.detail_json) if diag.detail_json else {}
            report_facts = detail.setdefault("report_facts", {})
            report_facts.update(data)
            _safe_persist_detail(db, diag, detail, "深度事实")
        return {"ok": True, "data": data}
    except Exception as e:
        db.rollback()
        print(f"[Diagnosis API] 深度事实生成失败: {e}")
        return {"ok": False, "error": str(e)}


@router.get("/api/report-ai/research-facts/{symbol:pilot_stock}")
def api_report_ai_research_facts(symbol: str, db: Session = Depends(get_db), user: LuminaUser = Depends(require_user)):
    """主营构成与财务趋势快接口，不等待历史行情或任何 LLM。"""
    try:
        from app.services.report_data_service import build_research_core_facts

        data = build_research_core_facts(symbol)
        data["research_facts_fetched_at"] = time.time()
        diag = db.query(Diagnosis).filter(Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol).order_by(Diagnosis.created_at.desc()).first()
        if diag:
            detail = json.loads(diag.detail_json) if diag.detail_json else {}
            detail.setdefault("report_facts", {}).update(data)
            _safe_persist_detail(db, diag, detail, "客观研究事实")
        return {"ok": True, "data": data}
    except Exception as e:
        db.rollback()
        print(f"[Diagnosis API] 客观研究事实生成失败: {e}")
        return {"ok": False, "error": str(e)}


@router.get("/api/report-ai/price-history/{symbol:pilot_stock}")
def api_report_ai_price_history(symbol: str, db: Session = Depends(get_db), user: LuminaUser = Depends(require_user)):
    """历史行情独立接口，供技术模块异步增强。"""
    try:
        from app.services.report_data_service import build_price_history_facts

        data = build_price_history_facts(symbol)
        data["price_history_fetched_at"] = time.time()
        diag = db.query(Diagnosis).filter(Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol).order_by(Diagnosis.created_at.desc()).first()
        if diag:
            detail = json.loads(diag.detail_json) if diag.detail_json else {}
            detail.setdefault("report_facts", {}).update(data)
            _safe_persist_detail(db, diag, detail, "历史行情")
        return {"ok": True, "data": data}
    except Exception as e:
        db.rollback()
        print(f"[Diagnosis API] 历史行情生成失败: {e}")
        return {"ok": False, "error": str(e)}


@router.get("/api/report-ai/techmaster/{symbol:pilot_stock}")
def api_report_ai_techmaster(
    symbol: str,
    period: str = Query("day"),
    refresh: bool = Query(False),
    db: Session = Depends(get_db), user: LuminaUser = Depends(require_user),
):
    """报告页技术形态分析：代理 TechMaster 日线九宫格，避免前端跨域和重复解析流。"""
    try:
        diag = db.query(Diagnosis).filter(Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol).order_by(Diagnosis.created_at.desc()).first()
        detail = json.loads(diag.detail_json) if diag and diag.detail_json else {}
        report_facts = detail.setdefault("report_facts", {})
        cache_key = f"techmaster_{period}"
        cached = report_facts.get(cache_key)
        if cached and cached.get("schema_version") == 4 and time.time() - cached.get("fetched_at", 0) < 300 and cached.get("chart_data") and cached.get("chart_offset") is not None and not refresh:
            # 同一报告内优先复用技术形态快照，用户 init 强刷时再重新拉取 TechMaster。
            return {"ok": True, "data": cached}

        report_ai = detail.get("report_ai") or {}
        market_snapshot = report_facts.get("market_snapshot") or {}
        stock = db.query(Stock).filter(Stock.owner_key == user.owner_key, Stock.symbol == symbol).first()
        name = market_snapshot.get("name") or report_ai.get("_source_name") or (stock.name if stock else "") or ""
        industry_levels = report_ai.get("industry_levels") or {}
        sector_name = (
            market_snapshot.get("industry")
            or report_ai.get("industry")
            or industry_levels.get("level3")
            or industry_levels.get("level2")
            or industry_levels.get("level1")
            or ""
        )
        from app.services.vsignals_techmaster_service import get_panel
        data = _summarize_techmaster_payload(get_panel(symbol, period=period, name=name, refresh=refresh))
        if diag:
            report_facts[cache_key] = data
            _safe_persist_detail(db, diag, detail, "TechMaster技术形态")
        return {"ok": True, "data": data}
    except Exception as e:
        db.rollback()
        print(f"[Diagnosis API] TechMaster 技术形态生成失败: {e}")
        return {"ok": False, "error": str(e)}


@router.post("/api/report-ai/techmaster-conclusion/{symbol:pilot_stock}")
def api_report_ai_techmaster_conclusion(
    symbol: str,
    period: str = Query("day"),
    db: Session = Depends(get_db), user: LuminaUser = Depends(require_user),
):
    """返回 VSignals 原始研判，不再由本机 LLM 二次改写。"""
    try:
        diag = db.query(Diagnosis).filter(Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol).order_by(Diagnosis.created_at.desc()).first()
        detail = json.loads(diag.detail_json) if diag and diag.detail_json else {}
        data = (detail.get("report_facts") or {}).get(f"techmaster_{period}") or {}
        if data.get("schema_version") == 4 and data.get("conclusion"):
            return {"ok": True, "data": {"conclusion": data["conclusion"], "source": "VSignals TechMaster"}}
        if data.get("schema_version") != 4:
            data = _fetch_techmaster_daily(symbol, period=period)
            detail.setdefault("report_facts", {})[f"techmaster_{period}"] = data
        masters = data.get("masters") or []
        if not masters:
            return {"ok": False, "error": "技术形态客观数据尚未就绪"}
        from app.services.vsignals_techmaster_service import get_conclusion
        conclusion = get_conclusion(
            symbol, period=period, name=data.get("name") or "",
            sector_code=data.get("sector_code") or "", sector_name=data.get("sector_name") or "",
        )
        data["conclusion"] = conclusion
        data["llm_conclusion_pending"] = False
        _safe_persist_detail(db, diag, detail, "TechMaster结论")
        return {"ok": True, "data": {"conclusion": conclusion, "source": "VSignals TechMaster"}}
    except Exception as e:
        db.rollback()
        print(f"[Diagnosis API] TechMaster LLM 结论生成失败: {e}")
        return {"ok": False, "error": str(e)}


@router.get("/api/report-ai/swap-curve/{symbol:pilot_stock}")
def api_report_ai_swap_curve(
    symbol: str,
    limit: int = Query(1, ge=1, le=3),
    target_code: str | None = Query(None),
    target_name: str | None = Query(None),
    db: Session = Depends(get_db), user: LuminaUser = Depends(require_user),
):
    try:
        diag = db.query(Diagnosis).filter(Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol).order_by(Diagnosis.created_at.desc()).first()
        detail = json.loads(diag.detail_json) if diag and diag.detail_json else {}
        from app.services.report_data_service import build_swap_curve_comparison

        data = build_swap_curve_comparison(symbol, detail, limit=limit, target_code=target_code, target_name=target_name)
        data["fetched_at"] = time.time()
        if diag:
            report_facts = detail.setdefault("report_facts", {})
            report_facts["swap_curve"] = data
            _safe_persist_detail(db, diag, detail, "换股收益曲线")
        return {"ok": True, "data": data}
    except Exception as e:
        db.rollback()
        print(f"[Diagnosis API] 换股收益曲线生成失败: {e}")
        return {"ok": False, "error": str(e)}


@router.get("/api/report-ai/recommendation-reasons/{symbol:pilot_stock}")
def api_report_ai_recommendation_reasons(symbol: str, db: Session = Depends(get_db), user: LuminaUser = Depends(require_user)):
    try:
        diag = db.query(Diagnosis).filter(Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == symbol).order_by(Diagnosis.created_at.desc()).first()
        detail = json.loads(diag.detail_json) if diag and diag.detail_json else {}
        from app.services.report_data_service import build_llm_recommendation_reasons

        data = build_llm_recommendation_reasons(symbol, detail)
        if diag:
            report_ai = detail.setdefault("report_ai", {})
            if data.get("advice"):
                report_ai["swap_advice"] = data["advice"]
            if data.get("optimize_advice"):
                report_ai["optimize_advice"] = data["optimize_advice"]
            for group in ("swap", "optimize"):
                reason_map = data.get(group) or {}
                items = report_ai.get(group) or []
                for item in items:
                    reason = reason_map.get(item.get("code"))
                    if reason:
                        if group == "swap":
                            item["logic"] = reason
                        else:
                            item["reason"] = reason
            _safe_persist_detail(db, diag, detail, "LLM推荐理由")
        return {"ok": True, "data": data}
    except Exception as e:
        db.rollback()
        print(f"[Diagnosis API] LLM 推荐理由生成失败: {e}")
        return {"ok": False, "error": str(e)}


@router.post("/api/report-ai/ask/{symbol:pilot_stock}")
async def api_report_ai_ask(symbol: str, payload: ReportAskRequest, db: Session = Depends(get_db), user: LuminaUser = Depends(require_user)):
    """报告页问 AI：使用报告缓存、Tavily 检索和商汤 LLM 回答。"""
    try:
        diag = db.query(Diagnosis).filter(Diagnosis.symbol == symbol, Diagnosis.owner_key == user.owner_key).order_by(Diagnosis.created_at.desc()).first()
        detail = json.loads(diag.detail_json) if diag and diag.detail_json else {}
        stock = db.query(Stock).filter(Stock.symbol == symbol, Stock.owner_key == user.owner_key).order_by(Stock.created_at.desc()).first()

        from app.services.report_data_service import build_report_snapshot
        from app.services.vsignals_service import get_quote
        from app.services.report_qa_service import answer_report_question

        from app.services.advisor_user_context import build_user_context
        user_context = build_user_context(db, user, symbol)
        quote = get_quote(symbol) or {}
        market_snapshot = build_report_snapshot(symbol, quote=quote)
        report_facts = detail.setdefault("report_facts", {})
        report_facts["market_snapshot"] = market_snapshot

        return await answer_report_question(
            symbol=symbol,
            question=payload.question,
            stock=stock,
            diag=diag,
            detail=detail,
            quote=market_snapshot,
            use_search=payload.use_search,
            user_context=user_context,
        )
    except Exception as e:
        print(f"[Diagnosis API] 报告问答失败: {e}")
        return {"ok": False, "error": str(e)}


@router.post("/api/report-ai/ask-stream/{symbol:pilot_stock}")
async def api_report_ai_ask_stream(symbol: str, payload: ReportAskRequest, db: Session = Depends(get_db), user: LuminaUser = Depends(require_user)):
    """报告页流式问 AI，返回 NDJSON 事件。"""
    try:
        diag = db.query(Diagnosis).filter(Diagnosis.symbol == symbol, Diagnosis.owner_key == user.owner_key).order_by(Diagnosis.created_at.desc()).first()
        detail = json.loads(diag.detail_json) if diag and diag.detail_json else {}
        stock = db.query(Stock).filter(Stock.symbol == symbol, Stock.owner_key == user.owner_key).order_by(Stock.created_at.desc()).first()

        from app.services.report_data_service import build_report_snapshot
        from app.services.vsignals_service import get_quote
        from app.services.report_qa_service import stream_report_question

        from app.services.advisor_user_context import build_user_context
        user_context = build_user_context(db, user, symbol)
        quote = get_quote(symbol) or {}
        market_snapshot = build_report_snapshot(symbol, quote=quote)
        report_facts = detail.setdefault("report_facts", {})
        report_facts["market_snapshot"] = market_snapshot

        return StreamingResponse(
            stream_report_question(
                symbol=symbol,
                question=payload.question,
                stock=stock,
                diag=diag,
                detail=detail,
                quote=market_snapshot,
                use_search=payload.use_search,
                user_context=user_context,
            ),
            media_type="application/x-ndjson",
        )
    except Exception as e:
        print(f"[Diagnosis API] 报告流式问答失败: {e}")
        return {"ok": False, "error": str(e)}
