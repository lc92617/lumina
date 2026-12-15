"""首席风控官 — 整合 VSignals 三大数据源 + LLM 总结

数据源：
1. get_financial_risk   — VSignals 财务风险扫描（在建工程转固、商誉、现金流异常等）
2. get_opinion_events    — VSignals 舆情事件（减持/违规/立案等）
3. search_news           — VSignals search-tool 舆情搜索（个股+行业消息面）

评分体系：财务风险(40%) + 舆情事件(30%) + 消息面情绪(30%)
LLM 总结：商汤 SenseNova 将四维数据源浓缩为 ≤200 字直接结论
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from app.services.vsignals_service import (
    get_financial_risk,
    get_opinion_events,
    get_stock_news,
    search_news,
)
from app.services.llm_service import summarize_risk


def analyze_risk_fast(code: str, name: str = "", industry: str = "") -> dict:
    """
    风险识别诊断（专注于财务扫描和重大公告风险）
    """
    with ThreadPoolExecutor(max_workers=4) as executor:
        # 1. 财务风险扫描
        f1 = executor.submit(get_financial_risk, code)
        # 2. 重大公告/风险事件
        f2 = executor.submit(get_opinion_events, code, name)

        finance = f1.result()
        official_events = f2.result()
        stock_news = {"score": 50, "items": []}
        industry_news = {"score": 50, "label": "--", "items": []}

    # 综合风险评分：财务风险(60%) + 公告事件(40%)
    # 注意：这里的逻辑改为纯粹的风险识别，不包含一般新闻的情绪分
    risk_total = finance["score"] * 0.60 + official_events["score"] * 0.40

    # 风险等级
    if risk_total >= 70:
        risk_level = "🟢 低风险"
    elif risk_total >= 50:
        risk_level = "🟡 关注"
    elif risk_total >= 35:
        risk_level = "🟠 警示"
    else:
        risk_level = "🔴 高风险"

    return {
        "score": round(risk_total, 1),
        "label": risk_level,
        "detail": {
            "finance": finance,
            "official": official_events,
            "stock_news": stock_news,
            "industry_news": industry_news,
        },
        "suggestions": _generate_risk_suggestions(risk_total, finance, official_events),
        "llm_summary": "", 
    }

def _generate_risk_suggestions(total, finance, official) -> list[str]:
    """生成专业的风险识别建议"""
    tips = []
    if finance["score"] < 50:
        tips.append("🔴 财务风险较高，请注意财报中的异常科目")
    elif finance["score"] < 70:
        tips.append("🟡 财务存在需关注项，建议跟踪审计意见")

    if official.get("negative_count", 0) >= 1:
        tips.append("⚠ 近期存在负面公告或风险事件，请核实影响面")
    
    if total >= 70:
        tips.append("✅ 风险识别：该标的目前基本面及合规性状态稳健")
    else:
        tips.append("💡 风险提示：建议控制仓位，防范潜在雷点")
    return tips


def complete_risk_llm(code: str, name: str = "", industry: str = "", risk_data: dict | None = None) -> str:
    """
    补全 LLM 风控总结（供异步调用）
    返回 llm_summary 字符串
    """
    if risk_data is None:
        risk_data = {}
    detail = risk_data.get("detail", {})
    finance_items = detail.get("finance", {}).get("items", [])
    opinion_items = detail.get("official", {}).get("items", [])
    stock_items = detail.get("stock_news", {}).get("items", [])
    industry_items = detail.get("industry_news", {}).get("items", [])

    try:
        return summarize_risk(code, name, industry, finance_items, opinion_items, stock_items, industry_items)
    except Exception:
        return ""


def analyze_risk(code: str, name: str = "", industry: str = "") -> dict:
    """
    首席风控官完整诊断（含LLM，向后兼容）
    """
    result = analyze_risk_fast(code, name, industry)
    # 补 LLM 总结
    result["llm_summary"] = complete_risk_llm(code, name, industry, result)
    return result


def _generate_suggestions(total, finance, opinion, stock_news, industry_news) -> list[str]:
    """生成风控建议"""
    tips = []

    if finance["score"] < 50:
        tips.append("🔴 财务风险较高，建议深度审视财报，关注异常科目")
    elif finance["score"] < 65:
        tips.append("🟡 财务有需关注项，建议定期跟踪财务扫描结果")

    if opinion.get("negative_count", 0) >= 2:
        tips.append("⚠ 近期负面舆情较多，注意短期市场情绪冲击")
    elif opinion.get("negative_count", 0) >= 1:
        tips.append("📌 存在个别负面舆情，保持关注")

    if stock_news["label"].startswith("🔴"):
        tips.append("📉 个股消息面偏负面，注意短期波动风险")
    elif stock_news["label"].startswith("🟢"):
        tips.append("📈 个股消息面偏正面")

    if industry_news["label"].startswith("🔴"):
        tips.append("🏭 行业消息面承压，关注政策/景气度变化")
    elif industry_news["label"].startswith("🟢"):
        tips.append("🏭 行业消息面偏正面，景气度向好")

    if total >= 70:
        tips.append("✅ 综合风控评估：低风险，可正常持有")
    elif total >= 50:
        tips.append("💡 综合风控评估：中等风险，建议控制仓位，关注变化")
    elif total >= 35:
        tips.append("⚠ 综合风控评估：偏高风险，建议减仓或设止损")
    else:
        tips.append("🚨 综合风控评估：高风险，强烈建议止损/清仓")

    return tips
