"""基本面诊断引擎
三维评分：行业环境(30%) + 自身位置(30%) + 成长盈利(40%)
"""
from __future__ import annotations
import numpy as np
import pandas as pd


def analyze_fundamental(info: dict, df: pd.DataFrame | None = None) -> dict:
    """
    info: yfinance ticker.info 字典
    df: 历史价格 DataFrame
    """
    scores = {}

    # 1. 行业环境 (30%) — 基于估值指标
    industry_score, industry_detail = _industry_env(info)
    scores["industry"] = {"score": industry_score, "detail": industry_detail}

    # 2. 自身位置 (30%) — 估值位置
    valuation_score, valuation_detail = _valuation_position(info)
    scores["valuation"] = {"score": valuation_score, "detail": valuation_detail}

    # 3. 成长盈利 (40%)
    growth_score, growth_detail = _growth_profit(info)
    scores["growth"] = {"score": growth_score, "detail": growth_detail}

    total = industry_score * 0.30 + valuation_score * 0.30 + growth_score * 0.40

    if total >= 75:
        label = "🟢 优质标的"
    elif total >= 55:
        label = "🟡 中性标的"
    else:
        label = "🔴 谨慎标的"

    return {
        "score": round(total, 1),
        "label": label,
        "detail": scores,
    }


def _industry_env(info: dict) -> tuple:
    """行业环境评分 — 基于可获取的行业指标"""
    sector = info.get("sector", "未知")
    industry = info.get("industry", "未知")

    detail = {"板块": sector, "行业": industry}

    # 用公司基本面代理行业判断
    pe = info.get("trailingPE") or info.get("forwardPE") or 0
    pb = info.get("priceToBook") or 0
    beta = info.get("beta", 1)

    score = 50
    reasons = []
    if pe and pe > 0:
        if pe < 15:
            score += 15
            reasons.append(f"PE仅{pe:.1f}倍，低于行业中枢")
        elif pe < 25:
            score += 5
        elif pe > 50:
            score -= 10
            reasons.append(f"PE高达{pe:.1f}倍，行业估值承压")
    if pb and pb > 0:
        if pb < 1.5:
            score += 10
            reasons.append(f"PB {pb:.1f}倍，资产折价明显")
        elif pb > 5:
            score -= 5
    if beta:
        if beta < 0.8:
            score += 5
        elif beta > 1.5:
            score -= 5
            reasons.append(f"Beta {beta:.1f}，波动高于行业均值")

    score = max(20, min(90, score))

    if score >= 70:
        label = "景气上行"
    elif score >= 50:
        label = "景气平稳"
    else:
        label = "景气承压"

    if not reasons:
        reasons.append("行业指标处于中性区间")
    detail["label"] = label
    detail["理由"] = "；".join(reasons[:3])
    return score, detail


def _valuation_position(info: dict) -> tuple:
    """自身估值位置"""
    pe = info.get("trailingPE") or info.get("forwardPE") or 0
    pb = info.get("priceToBook") or 0
    ps = info.get("priceToSalesTrailing12Months") or 0
    peg = info.get("pegRatio") or 0
    dividend_yield = info.get("dividendYield", 0) or 0

    detail = {
        "市盈率(PE)": f"{pe:.1f}" if pe else "--",
        "市净率(PB)": f"{pb:.2f}" if pb else "--",
        "市销率(PS)": f"{ps:.2f}" if ps else "--",
        "PEG": f"{peg:.2f}" if peg else "--",
        "股息率": f"{dividend_yield*100:.2f}%" if dividend_yield else "--",
    }

    score = 50
    reasons = []
    if pe and pe > 0:
        if pe < 12:
            score += 20
            reasons.append(f"PE {pe:.1f}倍处于历史低位")
        elif pe < 20:
            score += 10
            reasons.append(f"PE {pe:.1f}倍估值合理")
        elif pe > 40:
            score -= 15
            reasons.append(f"PE {pe:.1f}倍偏高，需业绩消化")
        elif pe > 30:
            score -= 5

    if pb and pb > 0:
        if pb < 1:
            score += 10
            reasons.append(f"PB {pb:.2f}倍破净边缘")
        elif pb > 6:
            score -= 10

    if peg and peg > 0:
        if peg < 0.8:
            score += 15
            reasons.append(f"PEG {peg:.2f}成长性价比高")
        elif peg < 1.2:
            score += 5
        elif peg > 2:
            score -= 10
            reasons.append(f"PEG {peg:.2f}成长透支")

    if dividend_yield and dividend_yield > 0.02:
        score += 8
        reasons.append(f"股息率{dividend_yield*100:.1f}%提供安全垫")

    score = max(15, min(90, score))

    if score >= 70:
        label = "低估区域"
    elif score >= 50:
        label = "估值合理"
    elif score >= 30:
        label = "偏高估值"
    else:
        label = "高估区域"

    if not reasons:
        reasons.append("估值指标处于中性区间")
    detail["label"] = label
    detail["理由"] = "；".join(reasons[:3])
    return score, detail


def _growth_profit(info: dict) -> tuple:
    """成长盈利能力"""
    revenue_growth = info.get("revenueGrowth", 0) or 0
    earnings_growth = info.get("earningsGrowth", 0) or 0
    roe = info.get("returnOnEquity", 0) or 0
    profit_margin = info.get("profitMargins", 0) or 0
    gross_margin = info.get("grossMargins", 0) or 0
    debt_to_equity = info.get("debtToEquity", 0) or 0

    detail = {
        "营收增速": f"{revenue_growth*100:.1f}%",
        "盈利增速": f"{earnings_growth*100:.1f}%",
        "ROE": f"{roe*100:.1f}%" if roe else "--",
        "净利率": f"{profit_margin*100:.1f}%" if profit_margin else "--",
        "毛利率": f"{gross_margin*100:.1f}%" if gross_margin else "--",
        "负债权益比": f"{debt_to_equity:.1f}" if debt_to_equity else "--",
    }

    score = 50
    reasons = []
    if revenue_growth:
        if revenue_growth > 0.2:
            score += 20
            reasons.append(f"营收增速{revenue_growth*100:.1f}%高速扩张")
        elif revenue_growth > 0.1:
            score += 10
            reasons.append(f"营收增速{revenue_growth*100:.1f}%稳健增长")
        elif revenue_growth < -0.1:
            score -= 15
            reasons.append(f"营收下滑{abs(revenue_growth)*100:.1f}%需警惕")
    if earnings_growth:
        if earnings_growth > 0.25:
            score += 20
            reasons.append(f"盈利增速{earnings_growth*100:.1f}%利润爆发")
        elif earnings_growth > 0.1:
            score += 10
        elif earnings_growth < -0.2:
            score -= 15
            reasons.append(f"盈利下滑{abs(earnings_growth)*100:.1f}%")
    if roe:
        if roe > 0.2:
            score += 15
            reasons.append(f"ROE {roe*100:.1f}%回报优秀")
        elif roe > 0.1:
            score += 5
        elif roe < 0:
            score -= 10
            reasons.append("ROE为负，盈利能力不足")
    if debt_to_equity:
        if debt_to_equity > 150:
            score -= 15
            reasons.append(f"负债权益比{debt_to_equity:.0f}%偏高")
        elif debt_to_equity > 80:
            score -= 5
    if profit_margin:
        if profit_margin > 0.2:
            score += 10
            reasons.append(f"净利率{profit_margin*100:.1f}%竞争力强")
        elif profit_margin < 0.05:
            score -= 5

    score = max(15, min(95, score))

    if score >= 75:
        label = "🟢 高速成长"
    elif score >= 55:
        label = "🟡 稳健增长"
    elif score >= 35:
        label = "🟠 增长放缓"
    else:
        label = "🔴 盈利承压"

    if not reasons:
        reasons.append("成长指标处于中性区间")
    detail["label"] = label
    detail["理由"] = "；".join(reasons[:3])
    return score, detail
