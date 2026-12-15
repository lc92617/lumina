"""LangChain Tools for Huitou AI Stock Diagnosis & Report Analysis Data"""
import json
import re
from typing import Dict, Any, Optional
from langchain_core.tools import tool
from tools.vsignals_tools import resolve_code

@tool
def get_stock_diagnosis_summary(symbol_or_name: str) -> str:
    """获取指定股票或简称的整体 AI 诊断综合评分、五维雷达评分（估值、质量、安全、成长、预期、趋势）、公司简介、主营业务及概念板块。
    输入可为股票代码（如 '600519.SH'）或股票简称（如 '贵州茅台'/'宁德时代'）。
    """
    symbol = resolve_code(symbol_or_name)
    try:
        from app.services.vsignals_service import get_company_briefing, get_wealth_rating, get_stock_concepts, get_quote
        from app.services.westock_client import get_westock_snapshot
        
        quote = get_quote(symbol) or {}
        briefing = get_company_briefing(symbol) or {}
        wealth = get_wealth_rating(symbol) or {}
        concepts = get_stock_concepts(symbol) or []
        snapshot = get_westock_snapshot(symbol) or {}

        summary = {
            "symbol": symbol,
            "name": briefing.get("name") or snapshot.get("name") or symbol,
            "price": quote.get("price") or snapshot.get("price"),
            "change_pct": quote.get("change_pct") or snapshot.get("change_pct"),
            "pe": quote.get("pe") or snapshot.get("pe"),
            "market_cap": quote.get("market_cap") or snapshot.get("market_cap"),
            "wealth_radar": {
                "估值因子": wealth.get("估值因子", 50),
                "质量因子": wealth.get("质量因子", 50),
                "安全因子": wealth.get("安全因子", 50),
                "成长因子": wealth.get("成长因子", 50),
                "预期因子": wealth.get("预期因子", 50),
                "趋势因子": wealth.get("趋势因子", 50),
                "综合评分": wealth.get("综合评分", 50),
            },
            "company_intro": briefing.get("introduction") or briefing.get("basic") or "暂无简介",
            "business_scope": briefing.get("businessScope") or briefing.get("mainBusiness") or "暂无主营数据",
            "concepts": concepts[:10],
        }
        return json.dumps(summary, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"symbol": symbol, "error": f"获取诊断快照失败: {str(e)}"}, ensure_ascii=False)


@tool
def get_technical_and_wave_analysis(symbol_or_name: str) -> str:
    """获取股票的技术面分析、均线趋势、波段支撑位/阻力位、ICT 位置分析、缠论结构以及大师策略信号。
    输入可为股票代码（如 '300308.SZ'）或股票简称（如 '中际旭创'）。
    """
    symbol = resolve_code(symbol_or_name)
    try:
        import pandas as pd
        from app.services.vsignals_service import get_kline_data
        from app.engines.trend import analyze_trend
        from app.engines.position import analyze_position
        from app.engines.momentum import analyze_momentum
        
        kline = get_kline_data(symbol, period="day", count=250)
        chart_data = kline.get("chart_data", [])
        if not kline.get("available") or not chart_data:
            return json.dumps({"symbol": symbol, "error": "暂无历史 K 线行情数据"}, ensure_ascii=False)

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

        res = {
            "symbol": symbol,
            "trend_score": trend.get("score"),
            "trend_label": trend.get("label"),
            "moving_averages": trend.get("ma_status", {}),
            "macd_signal": trend.get("macd_status", {}),
            "position_score": position.get("score"),
            "support_levels": position.get("support_levels", []),
            "resistance_levels": position.get("resistance_levels", []),
            "wave_structure": position.get("wave", {}),
            "momentum_score": momentum.get("score"),
            "rsi": momentum.get("rsi"),
            "volatility": momentum.get("volatility"),
        }
        return json.dumps(res, ensure_ascii=False, default=str)
    except Exception as e:
        return json.dumps({"symbol": symbol, "error": f"技术面分析失败: {str(e)}"}, ensure_ascii=False)


@tool
def get_fundamental_and_valuation_data(symbol_or_name: str) -> str:
    """获取股票的基本面分析、估值分位数、营收增长率、净利润同比、ROE、主营构成及行业估值对比数据。
    输入可为股票代码（如 '600519.SH'）或股票简称（如 '贵州茅台'）。
    """
    symbol = resolve_code(symbol_or_name)
    try:
        from app.services.westock_client import get_westock_finance_statement, get_westock_rating, get_westock_snapshot
        from app.services.vsignals_service import get_stock_info

        info = get_stock_info(symbol) or {}
        snapshot = get_westock_snapshot(symbol) or {}
        rating = get_westock_rating(symbol) or {}
        finance = get_westock_finance_statement(symbol) or {}

        res = {
            "symbol": symbol,
            "pe_ttm": snapshot.get("pe") or info.get("trailingPE"),
            "pb": snapshot.get("pb") or info.get("priceToBook"),
            "dividend_yield": info.get("dividendYield"),
            "roe": rating.get("roe") or info.get("returnOnEquity"),
            "revenue_yoy": rating.get("revenue_yoy"),
            "net_profit_yoy": rating.get("net_profit_yoy"),
            "main_business_income": finance.get("main_business"),
            "industry_valuation_rank": rating.get("valuation_rank"),
        }
        return json.dumps(res, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"symbol": symbol, "error": f"基本面数据获取失败: {str(e)}"}, ensure_ascii=False)


@tool
def get_financial_and_sentiment_risk_scan(symbol_or_name: str) -> str:
    """获取股票的财务异常扫描、负面舆情监控、公司问询与重大事件风险评估。
    输入可为股票代码（如 '600519.SH'）或股票简称。
    """
    symbol = resolve_code(symbol_or_name)
    try:
        from app.engines.risk import analyze_risk_fast
        from app.services.vsignals_service import get_company_briefing

        briefing = get_company_briefing(symbol) or {}
        name = briefing.get("name") or symbol
        risk = analyze_risk_fast(symbol, name=name, industry="")

        res = {
            "symbol": symbol,
            "risk_score": risk.get("score"),
            "risk_label": risk.get("label"),
            "finance_risk_items": risk.get("detail", {}).get("finance", {}).get("items", []),
            "sentiment_risk_items": risk.get("detail", {}).get("sentiment", {}).get("items", []),
            "official_notices": risk.get("detail", {}).get("official", {}).get("items", []),
        }
        return json.dumps(res, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"symbol": symbol, "error": f"风控扫描失败: {str(e)}"}, ensure_ascii=False)


@tool
def get_stock_swap_and_peer_recommendations(symbol_or_name: str) -> str:
    """获取同行业优质对标标的、调仓/换股建议对比、相对超额收益及目标收益预测。
    当用户询问“同行业有更好标的吗”、“该换什么股”、“同板块对比”时使用此工具。
    """
    symbol = resolve_code(symbol_or_name)
    try:
        from app.services.report_data_service import build_market_swap_fast
        modules = build_market_swap_fast(symbol, {})

        res = {
            "symbol": symbol,
            "same_sector_top_peers": modules.get("swap", []),
            "market_style_candidates": modules.get("optimize", []),
            "strategy_recommendation": modules.get("strategy", {}),
            "position_control_advice": modules.get("market", {}),
        }
        return json.dumps(res, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"symbol": symbol, "error": f"调仓/换股对标数据获取失败: {str(e)}"}, ensure_ascii=False)


@tool
def get_stock_comparison_data(symbols_or_names: str) -> str:
    """批量获取 2 只或多只股票的核心行情快照、估值 PE、市值、20日主力资金流向与机构一致预期目标价对比数据。
    当用户询问两只或多只股票对比（例如“对比贵州茅台和迎驾贡酒”、“贵州茅台与心脉医疗市场风格对比”）时必须优先调用此工具，获取全部对比股票的权威真实数据，不得在表格中填'待查'。
    """
    raw_tokens = re.split(r"[,，\s]+", symbols_or_names.strip())
    symbols = []
    for t in raw_tokens:
        if t:
            code = resolve_code(t)
            if code and code not in symbols:
                symbols.append(code)

    try:
        from app.services.report_data_service import build_report_snapshot
        results = []
        for sym in symbols[:4]:
            snap = build_report_snapshot(sym)
            results.append(snap)
        return json.dumps({"comparison": results}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": f"股票对比数据获取失败: {str(e)}"}, ensure_ascii=False)


REPORT_TOOLS = [
    get_stock_diagnosis_summary,
    get_technical_and_wave_analysis,
    get_fundamental_and_valuation_data,
    get_financial_and_sentiment_risk_scan,
    get_stock_swap_and_peer_recommendations,
    get_stock_comparison_data,
]
