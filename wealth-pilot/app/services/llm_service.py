"""商汤 SenseNova LLM — 风控结论总结（DeepSeek V4 Flash，非推理模型）"""
from __future__ import annotations
from openai import OpenAI
from app.config import SENSENOVA_API_KEY, SENSENOVA_BASE_URL, get_next_sensenova_key

from app.config import MODEL_NAME

MODEL = MODEL_NAME

# 行业特性参考 — 避免一刀切误判
INDUSTRY_CONTEXT = {
    "银行": "银行业天然高杠杆（资产负债率>90%为行业常态），核心看不良率、拨备覆盖率、净息差而非杠杆率。现金流关注净息差收入质量。",
    "非银金融": "金融企业高杠杆属行业特征，重点看ROE、资产质量、监管指标而非资产负债率。保险看偿付能力充足率，券商看净资本。",
    "房地产": "房企高杠杆是行业特性，核心看三条红线指标（剔除预收款资产负债率、净负债率、现金短债比），而非绝对杠杆水平。",
    "建筑装饰": "建筑企业普遍高杠杆（垫资模式），重点看应收账款周转、经营性现金流是否覆盖利息，而非绝对负债率。",
    "公用事业": "重资产行业负债率偏高属正常，核心看现金流稳定性、分红能力和资产折旧匹配度。",
    "钢铁": "钢铁行业重资产高杠杆为常态，重点看吨钢利润、产能利用率、库存周期和铁矿石成本传导。",
    "煤炭": "资源型行业重资产高负债正常，核心看煤价周期、长协比例、现金流和分红。",
    "石油石化": "重资产高杠杆行业特征，重点看油价周期、炼化利差和现金流稳定性。",
    "交通运输": "航空/航运高杠杆属行业特征，重点看客座率/运价、油价和汇率敏感度。",
    "医药生物": "创新药企业研发投入大、利润波动大属行业特性。重点看管线进度、专利悬崖、医保谈判价格。",
    "电子": "科技行业高研发投入、盈利波动大属正常。重点看技术迭代、客户集中度和存货周转。",
    "计算机": "软件企业轻资产，高应收和现金流季节性是行业特征。重点看合同负债（预收款）和续费率。",
    "食品饮料": "消费品核心看品牌护城河、渠道库存、预收款和现金流质量。高ROE是优质消费股的正常特征。",
    "汽车": "车企重资产、高投入属行业特征，核心看车型周期、新能源转型进度和库存系数。",
}


def _get_client() -> OpenAI:
    """按请求从通用四 Key 池随机选择，避免单 Key 热点。"""
    return OpenAI(base_url=SENSENOVA_BASE_URL, api_key=get_next_sensenova_key())


def _get_industry_context(industry: str) -> str:
    """根据行业名匹配行业特性说明"""
    if not industry:
        return ""
    for key, context in INDUSTRY_CONTEXT.items():
        if key in industry:
            return f"\n【行业背景参考】{industry}行业特性：{context}\n（注意：以上行业特性在评估风险时需结合行业均值做比较，不要机械套用全市场标准。）\n"
    return ""


def summarize_risk(code: str, name: str, industry: str,
                   finance_items: list[str], opinion_items: list[str],
                   stock_news: list[str], industry_news: list[str]) -> str:
    """
    用 LLM 将四大数据源的风控信息总结为 ≤200 字简短结论。
    结合行业背景避免误判（如金融企业高杠杆为常态）。
    """
    if not any([finance_items, opinion_items, stock_news, industry_news]):
        return "暂无足够数据进行风控评估，建议保持关注。"

    industry_tip = _get_industry_context(industry)
    
    # 动态获取行业配置策略
    from app.services.industry_strategy import format_strategy_for_llm
    strategy_prompt = format_strategy_for_llm(industry)

    prompt = f"""你是首席风控官。以下是{name}({code})的四维度风控数据，请直接给出≤200字的风控结论。
{industry_tip}
{strategy_prompt}
结论格式（严格遵守）：
核心风险：xxx
整体评级：xxx
操作建议：xxx

【财务风险扫描】
{chr(10).join(finance_items[:8]) if finance_items else '无异常'}

【舆情事件】
{chr(10).join(opinion_items[:5]) if opinion_items else '无重大舆情'}

【个股消息面】
{chr(10).join(stock_news[:5]) if stock_news else '无相关新闻'}

【行业动态】
{chr(10).join(industry_news[:5]) if industry_news else '无行业新闻'}

直接输出结论："""

    try:
        client = _get_client()
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": "你是首席风控官。评估风险必须结合行业特性，不要一刀切。格式：核心风险→整体评级→操作建议。不超过200字。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
            max_tokens=300,
            extra_body={"thinking": {"type": "disabled"}, "reasoning_effort": "none"},
        )
        content = resp.choices[0].message.content
        if not content or len(content.strip()) < 10:
            return _fallback_summary(finance_items, opinion_items)
        return content.strip()[:300]
    except Exception as e:
        print(f"[LLM] 风控总结失败: {e}")
        return _fallback_summary(finance_items, opinion_items)


def _fallback_summary(finance_items: list[str], opinion_items: list[str]) -> str:
    """LLM 不可用时的规则兜底"""
    parts = []
    risk_count = len([x for x in finance_items if "🔴" in x])
    if risk_count >= 3:
        parts.append("财务风险项较多，建议深度审查财报异常科目")
    elif risk_count >= 1:
        parts.append("存在个别财务风险项，建议跟踪关注")
    else:
        parts.append("财务扫描未发现重大异常")

    neg_count = len([x for x in opinion_items if "⚠" in x])
    if neg_count >= 2:
        parts.append("近期负面舆情较多，注意市场情绪冲击")
    elif neg_count == 1:
        parts.append("存在个别负面舆情，保持关注")
    else:
        parts.append("舆情面整体平稳")

    return "；".join(parts) + "。"


def _percent_value(value) -> float | None:
    try:
        return float(str(value).replace("%", "").replace("+", "").strip())
    except (TypeError, ValueError):
        return None


def _fallback_swap_advice(symbol: str, swap: list[dict]) -> str:
    candidates = [item for item in (swap or []) if item.get("code") and item.get("code") != symbol]
    def relative_return(item: dict) -> float:
        value = _percent_value(item.get("relative_return"))
        return value if value is not None else -999

    ranked = sorted(
        candidates,
        key=relative_return,
        reverse=True,
    )
    if not ranked:
        return f"暂不建议换出 {symbol}。当前没有足够的同行业候选数据支持替换，先按原有仓位管理，等候选的估值、盈利预期和相对收益数据补齐后再判断。"
    best = ranked[0]
    name = best.get("name") or best.get("code")
    relative = _percent_value(best.get("relative_return"))
    target = best.get("target_return")
    if relative is not None and relative >= 8:
        return f"可优先比较{name}（{best.get('code')}）的估值、盈利预期和趋势；经投顾审核后再决定是否调整仓位。"
    return f"继续持有 {symbol}，现阶段暂不换股。候选中{name}（{best.get('code')}）相对更值得跟踪，但与当前标的的预期优势还不够明显；待相对收益优势扩大且趋势同步转强后再做切换。"


def _fallback_optimize_advice(symbol: str, optimize: list[dict]) -> str:
    candidates = [item for item in (optimize or []) if item.get("code") and item.get("code") != symbol]
    if not candidates:
        return f"保持 {symbol} 当前配置，暂不做跨行业调优。市场风格候选数据不足，无法证明切换后的风险收益更好。"

    def candidate_score(item: dict) -> float:
        score = _percent_value(item.get("score")) or 0
        tech = _percent_value(item.get("tech_score")) or 0
        relative = _percent_value(item.get("relative_return")) or 0
        return score * 0.45 + tech * 0.35 + max(-30, min(50, relative)) * 0.20

    best = max(candidates, key=candidate_score)
    name = best.get("name") or best.get("code")
    score = _percent_value(best.get("score"))
    tech = _percent_value(best.get("tech_score"))
    relative = _percent_value(best.get("relative_return"))
    if score is not None and tech is not None and score >= 70 and tech >= 60 and relative is not None and relative >= 10:
        return f"可关注{name}（{best.get('code')}），其综合评分{best.get('score')}、技术评分{best.get('tech_score')}；跨行业切换须结合流动性和风险承受能力审核。"
    return f"保持 {symbol} 当前配置，暂不做跨行业调优。{name}（{best.get('code')}）在现有候选中相对较强，但综合评分、技术强度和相对收益尚未同时形成足够优势。"


def _extract_json_object(content: str) -> dict:
    """兼容模型在 JSON 前后附带说明、代码块或思考文本。"""
    import json

    cleaned = (content or "").strip()
    start = cleaned.find("{")
    if start < 0:
        raise ValueError("LLM response does not contain a JSON object")
    data, _ = json.JSONDecoder().raw_decode(cleaned[start:])
    if not isinstance(data, dict):
        raise ValueError("LLM response JSON is not an object")
    return data


def _validated_swap_advice(
    advice: str,
    symbol: str,
    swap: list[dict],
    optimize: list[dict],
    current: dict,
) -> str:
    """拦截跨分组推荐及模型自行补充的交易参数。"""
    import json
    import re

    fallback = _fallback_swap_advice(symbol, swap)
    advice = (advice or "").strip()
    if not advice or not any(action in advice[:30] for action in ("继续持有", "暂不换股", "优先换入")):
        return fallback

    swap_codes = {str(item.get("code") or "") for item in swap}
    for item in optimize or []:
        code = str(item.get("code") or "")
        name = str(item.get("name") or "")
        if code not in swap_codes and ((code and code in advice) or (name and name in advice)):
            return fallback

    unsupported_actions = ("仓位", "止损", "支撑位", "分批", "加仓", "卖出", "现价", "跌破")
    if any(word in advice for word in unsupported_actions):
        return fallback

    source = json.dumps({"symbol": symbol, "current": current, "swap": swap}, ensure_ascii=False)
    allowed_numbers = set(re.findall(r"\d+(?:\.\d+)?", source))
    advice_numbers = set(re.findall(r"\d+(?:\.\d+)?", advice))
    if not advice_numbers.issubset(allowed_numbers):
        return fallback
    return advice


def _validated_optimize_advice(
    advice: str,
    symbol: str,
    swap: list[dict],
    optimize: list[dict],
    current: dict,
) -> str:
    """调优结论只能引用市场风格候选及已提供的数据。"""
    import json
    import re

    fallback = _fallback_optimize_advice(symbol, optimize)
    advice = (advice or "").strip()
    actions = ("保持", "暂不调优", "暂不做跨行业调优", "优先调优至")
    if not advice or not any(action in advice[:35] for action in actions):
        return fallback

    optimize_codes = {str(item.get("code") or "") for item in optimize}
    for item in swap or []:
        code = str(item.get("code") or "")
        name = str(item.get("name") or "")
        if code not in optimize_codes and ((code and code in advice) or (name and name in advice)):
            return fallback

    unsupported_actions = ("仓位", "止损", "支撑位", "分批", "加仓", "卖出", "现价", "跌破")
    if any(word in advice for word in unsupported_actions):
        return fallback

    source = json.dumps({"symbol": symbol, "current": current, "optimize": optimize}, ensure_ascii=False)
    allowed_numbers = set(re.findall(r"\d+(?:\.\d+)?", source))
    advice_numbers = set(re.findall(r"\d+(?:\.\d+)?", advice))
    if not advice_numbers.issubset(allowed_numbers):
        return fallback
    return advice


def generate_recommendation_reasons(
    symbol: str,
    swap: list[dict],
    optimize: list[dict],
    current: dict | None = None,
) -> dict:
    """生成候选理由，以及有明确动作指向的换股结论。"""
    candidates = []
    for group, items in (("swap", swap or []), ("optimize", optimize or [])):
        for item in items[:3]:
            code = item.get("code")
            if not code:
                continue
            candidates.append({
                "group": group,
                "code": code,
                "name": item.get("name"),
                "industry": item.get("industry", ""),
                "pe": item.get("pe", ""),
                "growth": item.get("growth", ""),
                "score": item.get("score", ""),
                "tech_score": item.get("tech_score", ""),
                "fund_score": item.get("fund_score", ""),
                "valuation_score": item.get("valuation_score", ""),
                "rule_reason": item.get("logic") or item.get("reason") or "",
            })
    if not candidates:
        return {
            "swap": {},
            "optimize": {},
            "advice": _fallback_swap_advice(symbol, swap),
            "optimize_advice": _fallback_optimize_advice(symbol, optimize),
        }

    import json
    advice_seed = _fallback_swap_advice(symbol, swap)
    optimize_advice_seed = _fallback_optimize_advice(symbol, optimize)
    prompt = f"""你是A股投顾研究员。请基于当前标的 {symbol} 与候选标的的行业、估值、成长、技术评分和规则理由，给出换股参考，并重写每个候选的推荐理由。禁止输出目标空间、相对当前收益或预期收益差等估算值。
要求：
1. 每个候选输出一段 35-70 字中文；
2. 不要只复述“榜单/排名靠前”，要写清楚换股或调优的核心逻辑、适用条件和主要约束；
2.1 每个候选至少引用一个不同的具体变量，例如PE、技术评分、资金持仓评分、估值分析评分或行业来源；避免连续候选使用相同句式；
2.2 禁用套话：“需待相对收益由负转正且趋势转强后再跟踪切换”“待市场风格确认后再考虑换入”“排名靠前所以推荐”；
3. advice 只评价 swap 组的申万同行业候选，严禁推荐 optimize 组标的；以“建议底稿”的动作结论为准，只用大白话补充依据和数据缺口，不得改变持有/换股结论；
4. advice 禁止编造仓位比例、买卖价格、止损位、支撑位或分批方案；只依据输入数据，不得编造资金流和盈利增速；
5. optimize_advice 只评价 optimize 组的跨行业市场风格候选，严禁推荐 swap 组标的；以“调优建议底稿”的动作结论为准，说明具体标的、数据依据和停止调优的条件；
6. 只输出 JSON，格式为 {{"advice": "换股结论", "optimize_advice": "市场风格调优结论", "swap": {{"代码": "理由"}}, "optimize": {{"代码": "理由"}}}}。

建议底稿：
{advice_seed}

调优建议底稿：
{optimize_advice_seed}

当前标的数据：
{json.dumps(current or {}, ensure_ascii=False)}

候选数据：
{json.dumps(candidates, ensure_ascii=False)}
"""
    try:
        client = _get_client()
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": "你是严谨的A股策略研究员，只输出可解析JSON。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.55,
            max_tokens=2000,
            extra_body={"thinking": {"type": "disabled"}, "reasoning_effort": "none"},
        )
        content = (resp.choices[0].message.content or "").strip()
        data = _extract_json_object(content)
        return {
            "advice": _validated_swap_advice(
                str(data.get("advice") or ""), symbol, swap, optimize, current or {}
            ),
            "optimize_advice": _validated_optimize_advice(
                str(data.get("optimize_advice") or ""), symbol, swap, optimize, current or {}
            ),
            "swap": data.get("swap") if isinstance(data.get("swap"), dict) else {},
            "optimize": data.get("optimize") if isinstance(data.get("optimize"), dict) else {},
        }
    except Exception as e:
        print(f"[LLM] 推荐理由生成失败: {e}")
        return {
            "swap": {},
            "optimize": {},
            "advice": _fallback_swap_advice(symbol, swap),
            "optimize_advice": _fallback_optimize_advice(symbol, optimize),
        }


def generate_report_ai_data(
    code: str,
    name: str,
    industry: str,
    tech_info: dict,
    fund_info: dict,
    risk_info: dict,
    quote_info: dict,
    briefing_info: dict | None = None,
    wealth_rating: dict | None = None,
    eastmoney_info: dict | None = None,
    westock_info: dict | None = None,
    market_trend: dict | None = None,
    westock_risk: dict | None = None,
    vsignals_risk: dict | None = None,
    screener_results: list | None = None,
    westock_news: list | None = None
) -> dict:
    """
    极速模式：不调用大模型，直接整合现有接口数据。
    无法直接提供的数据标记为需LLM提炼。
    """
    import json

    # 提取真实的公司工商简介
    real_brief_intro = ""
    if briefing_info:
        real_brief_intro = briefing_info.get("introduction") or briefing_info.get("basic") or "暂无公司简介"

    business_scope = ""
    if eastmoney_info and eastmoney_info.get("businessScope"):
        business_scope = eastmoney_info.get("businessScope")
    elif briefing_info:
        business_scope = briefing_info.get("businessScope") or "暂无数据"

    concepts = []
    if industry and industry != "通用行业":
        concepts.append(industry)
    
    if eastmoney_info and eastmoney_info.get("concepts"):
        filtered = [c for c in eastmoney_info["concepts"] if c != industry]
        concepts.extend(filtered)
    elif not concepts:
        concepts.append("【待LLM补充具体概念】")

    # 提取 VSignals 官方财富评级数据
    actual_radar = None
    if wealth_rating:
        try:
            # Map factors: [估值, 质量, 安全, 成长, 预期, 趋势]
            val_score = int(wealth_rating.get("估值因子") or 50)
            qual_score = int(wealth_rating.get("质量因子") or 50)
            safe_factor = int(wealth_rating.get("安全因子") or 0)
            safe_score = max(0, min(100, 50 + safe_factor))
            gro_score = int(wealth_rating.get("成长因子") or 50)
            exp_score = int(wealth_rating.get("预期因子") or 50)
            tre_score = int(wealth_rating.get("趋势因子") or 50)
            actual_radar = [val_score, qual_score, safe_score, gro_score, exp_score, tre_score]
        except Exception as ex:
            print(f"[LLM] Mapping wealth rating failed: {ex}")

    curr_price = quote_info.get("price", 0)
    ict = tech_info.get("position", {}).get("ict", {})
    sup_val = ict.get("support") or round(curr_price * 0.95, 2)
    res_val = ict.get("resistance") or round(curr_price * 1.05, 2)

    # 提取 VSignals 财务扫描风险
    fast_risks = []
    
    if vsignals_risk and vsignals_risk.get("perspectives"):
        finance_perspectives = vsignals_risk.get("perspectives", [])
        for p in finance_perspectives:
            p_name = p.get("name", "风险项")
            details = p.get("details", [])
            if details:
                # take the latest year description
                latest = sorted(details, key=lambda x: str(x.get("year", "")), reverse=True)[0]
                desc = latest.get("description", "")
                # remove hash markers if any
                desc = desc.replace("#{", "").replace("}#", "")
                fast_risks.append({"title": p_name, "desc": desc, "icon": "⚠️"})
                if len(fast_risks) >= 3:
                    break
    else:
        # Fallback to old cached risk_info if vsignals_risk is missing
        finance_perspectives = risk_info.get("detail", {}).get("finance", {}).get("perspectives", [])
        for p in finance_perspectives:
            p_name = p.get("name", "风险项")
            details = p.get("details", [])
            if details:
                latest = sorted(details, key=lambda x: str(x.get("year", "")), reverse=True)[0]
                desc = latest.get("description", "").replace("#{", "").replace("}#", "")
                fast_risks.append({"title": p_name, "desc": desc, "icon": "⚠️"})
                if len(fast_risks) >= 3:
                    break
                
    official_items = risk_info.get("detail", {}).get("official", {}).get("items", [])
    for ev in official_items:
        if "⚠" in ev or "🔴" in ev:
            fast_risks.append({"title": "近期风险事件", "desc": ev.replace("⚠ ", "").replace("🔴 ", ""), "icon": "🚨"})
            if len(fast_risks) >= 3:
                break

    # Parse MCP query results for highlights and additional risks
    fast_highlights = []
    if westock_news:
        for news in westock_news:
            title = news.get("title", "")
            if len(title) > 40:
                title = title[:37] + "..."
            fast_highlights.append({
                "title": title,
                "desc": f"来源: {news.get('source', '网络新闻')} | 时间: {news.get('time', '--')}",
                "icon": "📰"
            })
    
    if not fast_highlights:
        fast_highlights = [
            { "title": "【需LLM提炼】", "desc": "等待大模型结合基本面深度生成看点...", "icon": "🚀" }
        ]

    if westock_risk:
        if westock_risk.get("SpecialTrade") == 1:
            fast_risks.append({"title": "退市/ST预警", "desc": "该股票目前处于特别处理（ST或*ST）状态，面临较高的退市风险。", "icon": "🚫"})
        
        pledge_str = westock_risk.get("SharesPledge")
        if pledge_str:
            try:
                import json
                pledge_data = json.loads(pledge_str)
                pledge_ratio = float(pledge_data.get("PledgeRatio", 0))
                if pledge_ratio > 30:
                    fast_risks.append({"title": "高比例质押", "desc": f"大股东股权质押比例达 {pledge_ratio}%，若股价大幅下挫可能引发平仓风险。", "icon": "⚠️"})
            except Exception:
                pass
                
        if westock_risk.get("SharesUnlock"):
            fast_risks.append({"title": "近期解禁抛压", "desc": "近期存在大规模限售股解禁事件，容易对股价短期走势形成流动性抛压。", "icon": "📉"})

    if not fast_risks:
        fast_risks = [{"title": "基本面健康", "desc": "当前财务与舆情数据未扫描到明显的风险预警项。", "icon": "✅"}]

    # 提取 Westock 高阶指标
    westock_top5 = []
    short_signal = "技术信号由当前趋势计算..."
    long_target = f"¥{quote_info.get('target_low', '--')} - ¥{quote_info.get('target_high', '--')}" if quote_info.get('target_low') else "--"
    long_logic = "--"
    short_eval = "【需LLM研判】等待结合技术面给出短期策略"
    
    if westock_info:
        # 技术指标
        macd = westock_info.get("MACD")
        rsi = westock_info.get("RSI")
        signals = []
        if macd and float(macd) > 0: signals.append("MACD多头")
        elif macd and float(macd) < 0: signals.append("MACD空头")
        
        if rsi:
            if float(rsi) > 80: signals.append("RSI超买")
            elif float(rsi) < 20: signals.append("RSI超卖")
            
        if signals:
            short_signal = "当前指标: " + " / ".join(signals)
            short_eval = f"根据最新腾讯自选股指标，{'多头占优' if '多头' in short_signal else '空头占优'}。注意均线与成交量配合。"

        # 筹码集中度
        profit_rate = westock_info.get("ChipProfitRate")
        avg_cost = westock_info.get("ChipAvgCost")
        if profit_rate is not None and avg_cost is not None:
            westock_top5.append({
                "title": f"筹码分布: 获利盘 {float(profit_rate):.1f}%, 平均成本 {float(avg_cost):.2f}元",
                "level": "核心指标"
            })
            
        # 机构目标价与评级
        target_avg = westock_info.get("TargetPriceAvg")
        buy_cnt = westock_info.get("RatingBuyCnt")
        if target_avg and buy_cnt:
            long_target = f"¥{target_avg} (机构一致预期)"
            long_logic = f"共有 {buy_cnt} 家机构近期给出买入评级"
            westock_top5.append({
                "title": f"机构预期: 一致目标价 {target_avg}元，买入评级 {buy_cnt} 家",
                "level": "基本面参考"
            })
            
    market_data = {
        "trend": "【需LLM研判】等待结合市场行情生成大盘观点",
        "main1": "--",
        "main2": "--",
        "defense": "--",
        "position_control": "--",
        "position_ai": "--",
        "position_dividend": "--",
        "add_condition": "无"
    }
    if market_trend:
        chg = float(market_trend.get("ChangePCT") or 0)
        vol = float(market_trend.get("TurnoverValue") or 0) / 100000000 # 亿元
        trend_desc = f"上证指数最新变动 {chg}%，成交额约 {vol:.0f} 亿元。"
        if chg > 1:
            trend_desc += " 大盘呈现强势上攻态势，市场情绪高涨，做多动能充沛。"
            pos = "7-8成"
        elif chg < -1:
            trend_desc += " 大盘处于显著调整阶段，避险情绪升温，建议防守。"
            pos = "3-4成"
        else:
            trend_desc += " 大盘处于震荡整理期，资金博弈激烈，主线轮动加快。"
            pos = "5-6成"
        market_data["trend"] = trend_desc
        market_data["position_control"] = pos

    swap_data = []
    if screener_results:
        for item in screener_results:
            name = item.get("SecuName") or item.get("StockName") or "--"
            swap_data.append({
                "name": name,
                "code": item.get("SecuCode", "--"),
                "pe": f"{item.get('PE_TTM', '--')}x",
                "growth": "--", # 纯筛选接口不含远期预估
                "cap": f"{float(item.get('TotalMV') or 0)/100000000:.1f}亿",
                "logic": f"同属 {item.get('SW1Name', '--')}，市盈率更低，当前具备较强性价比与估值优势。"
            })

    top5 = westock_top5 if westock_top5 else [{ "title": "【需LLM总结】等待提炼核心关注事项...", "level": "重点关注" }]

    fast_data = {
        "company_intro": real_brief_intro,
        "business_scope": business_scope,
        "concepts": concepts,
        "highlights": fast_highlights,
        "risks": fast_risks[:6],
        "radar": actual_radar if actual_radar else [50, 50, 50, 50, 50, 50],
        "top5": top5,
        "strategy": {
            "short": {
                "eval": short_eval,
                "dir": "--",
                "support": f"¥{sup_val}",
                "resistance": f"¥{res_val}",
                "signal": short_signal,
                "warning": "暂无预警"
            },
            "long": {
                "eval": "【需LLM研判】等待结合基本面给出中长期逻辑",
                "dir": "--",
                "logic": long_logic,
                "anchor": "--",
                "target": long_target
            },
            "band": {
                "buy": "--",
                "target1": "--",
                "target2": "--",
                "stop": "--",
                "pos": "--",
                "rhythm": "【需LLM给出建仓节奏】"
            }
        },
        "market": market_data,
        "swap": swap_data,
        "optimize": [],
        "wealth_rating": wealth_rating
    }
    return fast_data
