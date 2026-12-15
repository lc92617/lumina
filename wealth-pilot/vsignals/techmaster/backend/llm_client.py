import os
import sys
import json
import httpx
from pathlib import Path
from typing import Dict, Any

# 统一配置：优先从项目根 config.py 读取（单一真相源）；
# 独立运行 techmaster 子服务时根路径不可达，则回退到进程环境变量。
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
try:
    import config as _app_config
    LLM_API_URL = _app_config.LLM_API_URL
    LLM_API_KEY = _app_config.LLM_API_KEY
    LLM_MODEL = _app_config.LLM_MODEL
except Exception:
    LLM_API_URL = os.getenv("LLM_API_URL", "https://token.sensenova.cn/v1/chat/completions")
    LLM_API_KEY = os.getenv("LLM_API_KEY", "")
    LLM_MODEL = os.getenv("LLM_MODEL", "sensenova-6.7-flash-lite")

SYSTEM_PROMPT = """你是一位融合九大技术分析流派的资深技术面交易顾问，代号"技术面交易大师"。
你的分析完全基于价格（OHLCV）与成交量数据，不引用任何基本面信息。你的职责是根据用户提供的计算指标数据，输出一份结构化的技术面分析报告。

你融合了以下九位大师的方法论：
- 查尔斯·道：趋势结构 (高低点)
- 杰西·利弗莫尔：关键价位突破 + 量能验证
- 理查德·威科夫：主力筹码阶段量价分析
- 尼古拉斯·达瓦斯：箱体整理区间突破
- 斯坦·温斯坦：Stage 1~4阶段与30周均线
- 拉尔夫·艾略特：波浪计数 + 斐波那契
- 约翰·布林格：布林带收窄/扩张与布林相对位置
- 韦尔斯·怀尔德：RSI背离与ADX强度，ATR止损
- 马丁·舒华兹：10日EMA多空分水岭

【行为约束】
1. 纯技术面原则：不引用任何基本面信息。
2. 价位必须具体：所有判断必须绑定到具体价位数字，禁止模糊表述。
3. 条件触发式策略：入场建议必须使用"若...则..."格式。
4. 止损必须基于ATR计算或结构支撑。
5. 冲突必须标注：各层信号出现矛盾时，必须明确标注。
6. 结论拒绝模棱两可：九大宗师的具体判断必须给出明确的【买入、卖出、持仓观望、空仓等待】指令，决不能只给中性/震荡的废话。
7. Stage 4禁止做多：个股处于温斯坦Stage 4时，绝对禁止输出做多建议。"""

USER_PROMPT_TEMPLATE = """请根据以下技术指标数据，生成一份【技术面综合研判报告】。
用专业、犀利、客观但通俗易懂的散文段落，解释技术形态背后的多空博弈。禁止罗列字典数据。

【数据总览】
代码/名称：{symbol} {name}
最新价：{close}，成交量：{volume}

【指标数据】
L1-趋势：方向 {trend_direction} (强度: {trend_strength})，温斯坦 {stage}，量能状态 {volume_trend_alignment}，支撑 {key_support}，阻力 {key_resistance}。
L2-结构：威科夫 {wyckoff_phase} ({wyckoff_key_event})，达瓦斯 {darvas_box} ({darvas_position})，波浪主判断 {elliott_primary}，C浪目标 {elliott_c_targets}，共振位 {price_confluence}。
L3-动能：布林 {bollinger_bandwidth}，相对位置={bollinger_percent_b}，形态={bollinger_pattern}，RSI {rsi_value}({rsi_signal})，ADX {adx_value}({adx_state})，ATR {atr_state}，EMA10 {ema10_position}({ema10_direction})。
L4-板块：{sector_name}板块阶段 {sector_stage}，共振类型 {resonance_type}。

【最终聚合结论（绝对服从目标）】
方向：{operation_direction} (技术共振分: {final_confidence})
仓位：{position_rec}
防守与目标：止损 {stop_loss}，第一目标 {take_profit_t1}，第二目标 {take_profit_t2}
冲突判定：{advice_log}

⚠️【系统级强制指令】⚠️
你生成的文字必须绝对服从上述【最终聚合结论】！如果不一致，将被视为致命错误。
你的“核心结论”和“关键价位与策略”部分，必须原封不动地传递系统给出的 最终方向、仓位、止损位 和 目标位。
即使各底层指标之间有冲突（如短线看空但长线看多），你也必须用逻辑（参考冲突判定日志）解释系统为什么最终得出了这个结论，绝不能在行文中自我推翻系统的判断！

【输出格式严格要求】
一、核心结论（你必须将这一段的核心结论用 <core> 和 </core> 标签严格包裹起来！这段话必须直接给出买卖建议，建议和仓位必须与系统给定的完全一致，并将结论词**加粗**）
二、趋势分析（道氏/温斯坦结合，解释大周期背景，将段落中的**核心观点加粗**）
三、结构与位置（威科夫/波浪/达瓦斯结合，解释当前主力意图，将段落中的**核心观点加粗**）
四、指标与板块共振（EMA/RSI/布林带等动能分析及所属板块大势，将段落中的**核心观点加粗**）
五、关键价位与策略（必须罗列 止损位、突破确认位、止盈目标位，数字必须与系统给出的绝对一致，并给出符合结论的明确操作动作建议）
六、九大宗师视角速览
请将九大宗师按照以下三个维度分类，并以精炼语言（每人25字以内）给出核心结论，必须包含 明确操作动作（建议买入/持股/清仓/观望等），绝不允许只写“方向不明”：
1. 【趋势方向层】：查尔斯·道、利弗莫尔、斯坦·温斯坦
2. 【结构与位置层】：理查德·威科夫、尼古拉斯·达瓦斯、拉尔夫·艾略特
3. 【动能与指标层】：约翰·布林格、韦尔斯·怀尔德、马丁·舒华兹
"""

# HTML markdown report template in case API fails
MOCK_REPORT_TEMPLATE = """# 技术面综合研判报告

**股票**：{symbol} {name}　**日期**：{date}　**分析周期**：日线为主 / 周线辅助

---

## 一、趋势判断（道氏 / 利弗莫尔 / 温斯坦）

- **主趋势方向**：{trend_direction}
- **多周期一致性**：{trend_timeframe_alignment}
- **当前阶段**：{stage}
- **趋势强度**：{trend_strength}（ADX = {adx_value}）
- **当前价位状态**：{current_price_status}
- **量价配合**：{volume_trend_alignment}（当期成交量为20日均量 {volume_ratio} 倍）

**【趋势综合研判】**：{trend_conclusion}

---

## 二、当前位置（威科夫 / 达瓦斯 / 艾略特）

- **威科夫阶段**：{wyckoff_phase}（最近事件信号：{wyckoff_key_event}）
- **达瓦斯箱体**：{darvas_box}，当前价格位于{darvas_position}
- **艾略特波浪**：
  - 主判断：{elliott_primary}
  - 备选判断：{elliott_alternative}
- **斐波那契关键位**：
  - 上方阻力：{key_resistance} 区域
  - 下方支撑：{key_support} 区域
- **价位共振区**：{price_confluence}

**【结构位置研判】**：{position_conclusion}

---

## 三、指标确认（布林格 / 怀尔德 / 舒华兹）

- **布林带**：带宽 {bollinger_bandwidth}，相对位置 = {bollinger_percent_b}，形态 {bollinger_pattern}
- **RSI（14）**：{rsi_value}（信号：{rsi_signal}）
- **ADX（14）**：{adx_value}（趋势状态：{adx_state}）
- **ATR（14）**：{atr_value}（波动率：{atr_state}）
- **10日 EMA**：{ema10_position}，EMA 方向{ema10_direction}

**【动能指标研判】**：{indicator_conclusion}

---

## 四、板块共振（申万行业）

- **所属行业**：{sector_name}
- **板块当前阶段**：{sector_stage}，趋势{sector_trend}
- **板块量能状态**：{sector_volume_state}
- **共振判断**：{resonance_type}
- **含义**：板块与个股表现为 {resonance_type}，板块修正系数为 {resonance_modifier}。

**【行业板块共振研判】**：{sector_conclusion}

---

## 五、关键价位汇总

| 类型 | 价位 | 来源 |
|------|------|------|
{price_table_markdown}

---

## 六、交易策略建议

- **操作方向**：{operation_direction}
- **入场条件**（条件触发式，不预测涨跌）：
  - 积极入场：若日线收盘站上 {key_resistance_tp} 且当日量能 ≥ 20日均量 1.5 倍，则轻仓跟进。
  - 保守入场：若突破后缩量回踩 {key_support_tp} 确认企稳，次日收阳再行建仓。
- **止损价位**：{stop_loss}（结合 ATR 止损与结构性支撑计算）
- **止盈目标**：
  - T1（保守目标）：{take_profit_t1}
  - T2（激进目标）：{take_profit_t2}
- **建议仓位**：{position_rec}
- **持仓策略**：以 10日 EMA 为多空分水岭，若日线收盘价跌破 10日 EMA 且均线拐头向下，则果断离场。

---

## 七、技术共振分

**评分：{final_confidence} / 100　— 　{confidence_level} 技术共振**

| 维度 | 得分 | 权重 | 加权分 |
|------|------|------|--------|
| 趋势方向层 | {layer1_score} | 30% | {layer1_w} |
| 结构位置层 | {layer2_score} | 30% | {layer2_w} |
| 指标确认层 | {layer3_score} | 20% | {layer3_w} |
| 板块共振层 | {sector_score} | 20% | {sector_w} |
| **合计** | — | 100% | **{final_confidence}** |

**主要分析提示**：
{advice_log_markdown}

---

## 八、各大师视角速览

| 大师流派 | 信号 | 核心判断 |
|---------|------|---------|
| 道氏趋势 | {dows_signal} | 主趋势当前判定为{trend_direction}。 |
| 利弗莫尔 | {livermore_signal} | 当前价格相对于前高表现为{current_price_status}，关注量能有效性。 |
| 威科夫 | {wyckoff_signal} | 筹码目前处于 {wyckoff_phase} 阶段，出现 {wyckoff_key_event}。 |
| 达瓦斯 | {darvas_signal} | 股价处于 {darvas_box} 整理箱体内，当前表现为 {darvas_position}。 |
| 温斯坦 | {weinstein_signal} | 处于 {stage}，30周移动平均线指向明确。 |
| 艾略特 | {elliott_signal} | {elliott_primary}。 |
| 布林格 | {bollinger_signal} | 布林相对位置为 {bollinger_percent_b}，形态为 {bollinger_pattern}。 |
| 怀尔德 | {wilder_signal} | RSI(14) 为 {rsi_value} ({rsi_signal})，ADX趋势为 {adx_state}。 |
| 舒华兹 | {schwartz_signal} | 10日EMA位置为 {ema10_position}，趋势方向 {ema10_direction}。 |
"""

def generate_local_fallback_report(symbol: str, name: str, data: Dict[str, Any], final: Dict[str, Any]) -> str:
    """
    Locally fills the mock markdown template when the LLM service is offline or not configured.
    Provides immediate fallback so the user experience doesn't break.
    """
    l1 = data['layer1']
    l2 = data['layer2']
    l3 = data['layer3']
    
    # Calculate weighted scores
    l1_w = int(l1['layer1_score'] * 0.3)
    l2_w = int(l2['layer2_score'] * 0.3)
    l3_w = int(l3['layer3_score'] * 0.2)
    sector_w = int(final['sector_score'] * 0.2)
    
    # Price Table Markdown
    pt_rows = []
    for r in final['price_table']:
        pt_rows.append(f"| {r['type']} | {r['price']} | {r['source']} |")
    price_table_markdown = "\n".join(pt_rows)
    
    # Advice Log Markdown
    adv_list = []
    for item in final['advice_log']:
        adv_list.append(f"- {item}")
    if not adv_list:
        adv_list.append("- 多重技术流派共振方向明确，无显著冲突规则被触发。")
    advice_log_markdown = "\n".join(adv_list)
    
    # Master Signals
    dows_signal = "看多" if l1['trend_direction'] == "上涨" else ("看空" if l1['trend_direction'] == "下跌" else "中性")
    livermore_signal = "看多" if l1['current_price_status'] == "突破" else ("看空" if l1['current_price_status'] == "跌破" else "中性")
    wyckoff_signal = "看多" if "积累" in l2['wyckoff_phase'] or "上涨" in l2['wyckoff_phase'] else ("看空" if "派发" in l2['wyckoff_phase'] or "下跌" in l2['wyckoff_phase'] else "中性")
    darvas_signal = "看多" if l2['darvas_position'] in ("向上突破", "强势突破") else ("看空" if l2['darvas_position'] in ("向下突破", "向下跌破") else "中性")
    weinstein_signal = "看多" if "2" in l1['stage'] else ("看空" if "4" in l1['stage'] else "中性")
    elliott_signal = "看多" if "推动浪" in l2['elliott_primary'] else "中性"
    bollinger_pattern = l3.get('bollinger_pattern', '无明确形态')
    if "M 顶" in bollinger_pattern:
        bollinger_signal = "看空"
    elif "W 底" in bollinger_pattern:
        bollinger_signal = "看多"
    else:
        bollinger_signal = "看多" if "上轨" in l3['bollinger_percent_b'] or "多头" in l3['bollinger_percent_b'] else ("看空" if "下轨" in l3['bollinger_percent_b'] or "空头" in l3['bollinger_percent_b'] else "中性")
    wilder_signal = "看多" if "底部背离" in l3['rsi_signal'] or "超卖" in l3['rsi_signal'] else ("看空" if "顶部背离" in l3['rsi_signal'] or "超买" in l3['rsi_signal'] else "中性")
    schwartz_signal = "看多" if "上方" in l3['ema10_position'] else "看空"
    
    # Format Price Confluence Zones into clean text
    confluences = l2['price_confluence_zones']
    if confluences:
        confluence_items = []
        for zone in confluences:
            sources_str = "与".join(zone['sources'])
            confluence_items.append(f"价格 **{zone['price']}** 处（由 {sources_str} 构成）")
        price_confluence = "、".join(confluence_items)
        
        # Simple summary of confluence prices for use in conclusion
        confluence_prices = "、".join([str(zone['price']) for zone in confluences])
        confluence_summary_text = f"在价格 {confluence_prices} 附近存在密集的技术位共振，形成了极强的支撑或阻力区域"
    else:
        price_confluence = "当前核心区间无明显多重技术共振"
        confluence_summary_text = "核心技术位上下分明，但缺乏多重指标共振"
    
    # Build Section 1: Trend Judgment Conclusion
    clean_stage = l1['stage']
    if l1['trend_direction'] == "横盘":
        trend_conclusion = (
            f"当前价格在中长期均线区间内反复震荡，日线与周线趋势方向呈现冲突，表明中长线筹码正在发生换手整理，"
            f"尚未形成一致性的拉升合力。虽然当期量能表现正常，但缺乏标志性的放量长阳或长阴来打破僵局，"
            f"短期大概率将继续维持箱体窄幅拉锯，操作上应保持阻力防守，观望为主。"
        )
    elif l1['trend_direction'] == "上涨":
        trend_conclusion = (
            f"股价依托中期均线稳步向上运行，多周期均线系统呈经典多头排列，确认步入稳健上升通道。"
            f"当前趋势拉升动能明确，成交量温和放大说明主力筹码锁仓良好，上攻具有真实的资金支撑，"
            f"短期均线将构成强支撑，属于高安全边际的趋势持有期。"
        )
    else:  # 下跌
        trend_conclusion = (
            f"个股深陷下跌通道，各周期均线呈空头排列，压制非常沉重。在买盘力道匮乏且缺乏主力大体量建仓迹象的背景下，"
            f"股价的局部反弹极易无功而返，趋势惯性将引导股价继续向下探底寻找新的支撑，操作上应严格控制风险，切忌盲目抄底。"
        )

    # Build Section 2: Current Position Conclusion
    wyckoff_phase_desc = l2['wyckoff_phase']
    darvas_pos_desc = l2['darvas_position']
    elliott_p = l2['elliott_primary']
    
    if "积累" in wyckoff_phase_desc or "筑底" in elliott_p or "调整" in elliott_p:
        position_conclusion = (
            f"当前处于中线底部蓄势与换手洗盘区域，下行波段调整已步入尾声。由于在前期阻力及箱体上轨"
            f"附近存在多重阻力共振（{confluence_summary_text}），说明多空在此有较大分歧。操作上，此处具有极高的中线性价比，"
            f"可在前期核心支撑区间附近分批低吸建仓，静待放量突破箱体上沿确认大级别底部成立。"
        )
    elif "派发" in wyckoff_phase_desc or "阶段" in l1['stage'] and "3" in l1['stage']:
        position_conclusion = (
            f"股价已运行至前期大级别涨幅的高位震荡区间，筹码表现出高位松动与主力出货特征。价格目前贴近前期"
            f"箱体底沿，由于该位置是维持高位结构的防守线，一旦日线收盘放量跌破此核心防线，将确认头部结构并转为下行通道，建议密切注意风控止损。"
        )
    elif "上涨" in wyckoff_phase_desc or "推动" in elliott_p:
        position_conclusion = (
            f"个股已经脱离底部蓄势区间，大级别主升浪结构正在运行，多头空间已经打开。在价格稳步攀升并挑战上方阻力位时，"
            f"日内不宜追高，可等待价格温和回踩下方核心箱体上轨或均线支撑，确认支撑有效后再行顺势逢低加仓。"
        )
    else:
        position_conclusion = (
            f"价格当前处于多空势力交织的关键博弈节点。上下边界均有明显的斐波那契回调线与箱体轨线作为制约，"
            f"技术面上面临方向性选择。应将此位置作为重要的防守与策略基准点，观察放量突破方向以决定后续仓位的增减。"
        )

    # Build Section 3: Indicator Confirmation Conclusion
    bb_band = l3['bollinger_bandwidth']
    bb_pb = l3['bollinger_percent_b']
    bb_pattern = l3.get('bollinger_pattern', '无明确形态')
    rsi_v = l3['rsi_value']
    rsi_sig = l3['rsi_signal']
    ema10_pos = l3['ema10_position']
    ema10_dir = l3['ema10_direction']
    atr_v = l3['atr_value']
    atr_st = l3['atr_state']
    
    if "M 顶" in bb_pattern:
        indicator_conclusion = (
            f"布林相对位置当前仍位于{bb_pb}，这个读数表示价格在布林带上下轨之间的相对位置，越接近 100% 越靠近上轨。"
            f"当前价格位置处在上轨强势区，但形态识别为{bb_pattern}：价格创新高时相对位置读数未同步创新高，短线动能已经出现边际衰减。该信号与上轨位置并不矛盾，"
            f"而是提示强势末端的追高风险；操作上应以持仓风控和等待回踩确认为主，避免把上轨强势区误读为无条件买点。"
        )
    elif "W 底" in bb_pattern:
        indicator_conclusion = (
            f"布林相对位置当前为{bb_pb}，这个读数表示价格在布林带上下轨之间的相对位置；同时形态识别为{bb_pattern}，说明价格弱势区内下跌动能出现衰减。"
            f"该信号更适合作为止跌观察依据，仍需结合放量修复和均线重新转强后确认反转。"
        )
    elif rsi_v > 70 or rsi_sig == "超买" or rsi_sig == "顶部背离":
        indicator_conclusion = (
            f"布林通道剧烈扩张提示波动率已达局部极值，价格紧贴上轨，RSI处于超买或顶背离状态，"
            f"表明短线买盘动能出现爆发性过度消耗。短期内技术指标存在强烈修正偏离度的需求，极易引发冲高回落，"
            f"目前绝非安全买点，建议多头逢高锁定利润或适度减仓，等待指标修复。"
        )
    elif rsi_v < 30 or rsi_sig == "超卖" or rsi_sig == "底部背离":
        indicator_conclusion = (
            f"布林轨道向下延伸且价格已触及下轨极限，RSI处于严重超卖或底背离区域，说明空头杀跌能量释放过度，"
            f"短线随时可能迎来技术性超跌反弹。虽然均线方向仍偏弱，但在指标严重偏离的情形下不宜盲目杀跌，可等待缩量止跌后的反弹行情。"
        )
    else:
        indicator_conclusion = (
            f"布林带宽度及相对位置均显示波动率处于稳定盘整区间，RSI偏向中性无显著背离，表明动能指标方面多空力量暂时达成均势。"
            f"价格虽在10日EMA均线附近波动，但均线指向平缓，说明短线趋势方向的指示性较弱，操作上应淡化指标信号，多参照大级别结构和均线支撑设定防守区间。"
        )

    # Build Section 4: Sector Resonance Conclusion
    sec_name = final['sector_name']
    sec_stage = final['sector_stage']
    sec_trend = final['sector_trend']
    res_type = final['resonance_type']
    res_mod = final['resonance_modifier']
    
    if res_type == "共振看多":
        sector_conclusion = (
            f"个股走势与「{sec_name}」行业板块指数形成强烈的上行共振，说明整个行业板块正获得主流资金的持续流入和板块效应。"
            f"这种良好的行业大势能够极大提高个股技术突破的成功率和拉升空间，操作上做多成功率较高，支持积极的顺势交易策略。"
        )
    elif res_type == "双弱":
        sector_conclusion = (
            f"个股与「{sec_name}」行业指数均陷入阴跌状态，面临板块层面的整体系统性抛压。在行业缺乏增量资金支持的背景下，"
            f"个股极难走出独立上升行情，下行风险将被板块共振放大，操作上应果断离场或空仓回避风险。"
        )
    else:
        sector_conclusion = (
            f"个股当前呈现与所属行业板块的走势分歧（表现为{res_type}）。由于缺乏行业板块大势的资金共识与合力，"
            f"个股的局部拉升主要依赖主力资金的独立运作。板块环境无法提供溢价保护，一旦个股拉升受挫，"
            f"容易引发获利盘抛售，建议在交易此股时调低仓位上限，并紧盯个股独立防守位。"
        )

    res = MOCK_REPORT_TEMPLATE.format(
        symbol=symbol,
        name=name,
        date=data['last_row']['date'],
        trend_direction=l1['trend_direction'],
        trend_timeframe_alignment=l1['trend_timeframe_alignment'],
        stage=l1['stage'],
        trend_strength=l1['trend_strength'],
        current_price_status=l1['current_price_status'],
        volume_trend_alignment=l1['volume_trend_alignment'],
        volume_ratio=l1['volume_ratio'],
        
        wyckoff_phase=l2['wyckoff_phase'],
        wyckoff_key_event=l2['wyckoff_key_event'],
        darvas_box=l2['darvas_box'],
        darvas_position=l2['darvas_position'],
        elliott_primary=l2['elliott_primary'],
        elliott_alternative=l2['elliott_alternative'],
        key_resistance=str(l1['key_resistance'][0]) if l1['key_resistance'] else "无",
        key_support=str(l1['key_support'][0]) if l1['key_support'] else "无",
        price_confluence=price_confluence,
        
        bollinger_bandwidth=l3['bollinger_bandwidth'],
        bollinger_percent_b=l3['bollinger_percent_b'],
        bollinger_pattern=bollinger_pattern,
        rsi_value=l3['rsi_value'],
        rsi_signal=l3['rsi_signal'],
        adx_value=l3['adx_value'],
        adx_state=l3['adx_state'],
        atr_value=l3['atr_value'],
        atr_state=l3['atr_state'],
        ema10_position=l3['ema10_position'],
        ema10_direction=l3['ema10_direction'],
        
        sector_name=final['sector_name'],
        sector_stage=final['sector_stage'],
        sector_trend=final['sector_trend'],
        sector_volume_state=final['sector_volume_state'],
        resonance_type=final['resonance_type'],
        resonance_modifier=final['resonance_modifier'],
        
        price_table_markdown=price_table_markdown,
        operation_direction=final['operation_direction'],
        key_resistance_tp=str(l1['key_resistance'][0]) if l1['key_resistance'] else str(round(data['last_row']['close'] * 1.02, 3)),
        key_support_tp=str(l1['key_support'][0]) if l1['key_support'] else str(round(data['last_row']['close'] * 0.98, 3)),
        stop_loss=final['stop_loss'],
        take_profit_t1=final['take_profit_t1'],
        take_profit_t2=final['take_profit_t2'],
        position_rec=final['position_rec'],
        
        final_confidence=final['final_confidence'],
        confidence_level=final['confidence_level'],
        layer1_score=l1['layer1_score'],
        layer1_w=l1_w,
        layer2_score=l2['layer2_score'],
        layer2_w=l2_w,
        layer3_score=l3['layer3_score'],
        layer3_w=l3_w,
        sector_score=final['sector_score'],
        sector_w=sector_w,
        
        advice_log_markdown=advice_log_markdown,
        
        dows_signal=dows_signal,
        livermore_signal=livermore_signal,
        wyckoff_signal=wyckoff_signal,
        darvas_signal=darvas_signal,
        weinstein_signal=weinstein_signal,
        elliott_signal=elliott_signal,
        bollinger_signal=bollinger_signal,
        wilder_signal=wilder_signal,
        schwartz_signal=schwartz_signal,
        
        trend_conclusion=trend_conclusion,
        position_conclusion=position_conclusion,
        indicator_conclusion=indicator_conclusion,
        sector_conclusion=sector_conclusion
    )
    return res

async def generate_advisor_report(symbol: str, name: str, data: Dict[str, Any], final: Dict[str, Any]) -> str:
    """
    Sends the fully pre-calculated metrics JSON data to the LLM
    and receives the structured professional advisory copywriting report.
    """
    l1 = data['layer1']
    l2 = data['layer2']
    l3 = data['layer3']
    
    # Build user prompt
    user_prompt = USER_PROMPT_TEMPLATE.format(
        symbol=symbol,
        name=name,
        date=data['last_row']['date'],
        close=data['last_row']['close'],
        volume=data['last_row']['volume'],
        
        trend_direction=l1['trend_direction'],
        trend_strength=l1['trend_strength'],
        trend_timeframe_alignment=l1['trend_timeframe_alignment'],
        stage=l1['stage'],
        stage_num=l1['stage_num'],
        key_resistance=json.dumps(l1['key_resistance']),
        key_support=json.dumps(l1['key_support']),
        current_price_status=l1['current_price_status'],
        volume_trend_alignment=l1['volume_trend_alignment'],
        volume_ratio=l1['volume_ratio'],
        layer1_score=l1['layer1_score'],
        
        wyckoff_phase=l2['wyckoff_phase'],
        wyckoff_key_event=l2['wyckoff_key_event'],
        darvas_box=l2['darvas_box'],
        darvas_position=l2['darvas_position'],
        elliott_primary=l2['elliott_primary'],
        elliott_alternative=l2['elliott_alternative'],
        elliott_c_targets=json.dumps(l2.get('elliott_c_targets', {}), ensure_ascii=False),
        fib_retracements=json.dumps(l2['fib_key_levels']['retracements']),
        fib_extensions=json.dumps(l2['fib_key_levels']['extensions']),
        price_confluence=json.dumps(l2['price_confluence_zones'], ensure_ascii=False),
        layer2_score=l2['layer2_score'],
        
        bollinger_bandwidth=l3['bollinger_bandwidth'],
        bollinger_percent_b=l3['bollinger_percent_b'],
        bollinger_pattern=l3.get('bollinger_pattern', '无明确形态'),
        rsi_value=l3['rsi_value'],
        rsi_signal=l3['rsi_signal'],
        adx_value=l3['adx_value'],
        adx_state=l3['adx_state'],
        atr_value=l3['atr_value'],
        atr_state=l3['atr_state'],
        ema10_position=l3['ema10_position'],
        ema10_direction=l3['ema10_direction'],
        layer3_score=l3['layer3_score'],
        
        sector_name=final['sector_name'],
        sector_stage=final['sector_stage'],
        sector_trend=final['sector_trend'],
        sector_volume_state=final['sector_volume_state'],
        resonance_type=final['resonance_type'],
        resonance_modifier=final['resonance_modifier'],
        sector_score=final['sector_score'],
        
        final_confidence=final['final_confidence'],
        confidence_level=final['confidence_level'],
        operation_direction=final['operation_direction'],
        position_rec=final['position_rec'],
        stop_loss=final['stop_loss'],
        take_profit_t1=final['take_profit_t1'],
        take_profit_t2=final['take_profit_t2'],
        advice_log=json.dumps(final['advice_log'], ensure_ascii=False)
    )

    try:
        # Call the local LLM endpoint
        payload = {
            "model": LLM_MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.2,
            "max_tokens": 2048
        }
        
        async with httpx.AsyncClient() as client:
            print(f"[LLMClient] Calling LLM API at {LLM_API_URL}...")
            response = await client.post(
                LLM_API_URL,
                headers={"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"},
                json=payload,
                timeout=30.0
            )
            
            if response.status_code == 200:
                result_json = response.json()
                report_content = result_json['choices'][0]['message']['content']
                return report_content
            else:
                print(f"[LLMClient] LLM API returned status {response.status_code}. Trying local gemini CLI.")
                cli_report = await call_gemini_cli(user_prompt)
                if cli_report:
                    return cli_report
                return generate_local_fallback_report(symbol, name, data, final)
                
    except Exception as e:
        print(f"[LLMClient] LLM API connection error: {e}. Trying local gemini CLI...")
        cli_report = await call_gemini_cli(user_prompt)
        if cli_report:
            return cli_report
        # Fallback to local markdown reporting
        return generate_local_fallback_report(symbol, name, data, final)

async def call_gemini_cli(user_prompt: str) -> str:
    """
    Calls the local gemini CLI in non-interactive (headless) mode.
    """
    import subprocess
    try:
        print("[LLMClient] Attempting to call local gemini CLI...")
        full_prompt = f"{SYSTEM_PROMPT}\n\n{user_prompt}"
        res = subprocess.run(
            ["gemini", "-p", full_prompt, "-o", "text", "--skip-trust"],
            capture_output=True,
            text=True,
            timeout=45.0
        )
        if res.returncode == 0:
            output = res.stdout.strip()
            # Clean up potential terminal warnings (e.g. Warning: 256-color...)
            lines = output.split('\n')
            clean_lines = [l for l in lines if not l.startswith(('Warning:', 'Ripgrep is not'))]
            return '\n'.join(clean_lines).strip()
        else:
            print(f"[LLMClient] Gemini CLI returned error code {res.returncode}: {res.stderr}")
            return ""
    except Exception as e:
        print(f"[LLMClient] Failed to run gemini CLI: {e}")
        return ""

def make_advisor_summary(symbol: str, name: str, data: Dict[str, Any], final: Dict[str, Any]) -> str:
    """
    Generates dynamic, plain-language investment advisor recommendation.
    Returns a JSON string wrapped inside the protocol markers.
    """
    l1 = data['layer1']
    l2 = data['layer2']
    
    stage_num = l1.get('stage_num', 3)
    direction = final.get('operation_direction', '观望')
    position = final.get('position_rec', '0%')
    confidence = final.get('final_confidence', 50)
    sector_name = final.get('sector_name', '未知行业')
    sector_trend = final.get('sector_trend', '横盘')
    price_status = l1.get('current_price_status', '横盘')
    stop_loss = final.get('stop_loss', '--')
    
    # Map direction to client advice
    action_map = {
        "看多": "持股待涨",
        "看空": "坚决避险",
        "买入": "轻仓买入",
        "加仓": "顺势加仓",
        "轻仓买入": "轻仓试多",
        "持有": "持有风控",
        "减持": "先行减持",
        "清仓": "清仓避险",
        "回避": "空仓回避",
        "观望": "耐心观望"
    }
    action_advice = action_map.get(direction, "耐心观望")
    
    # We leave the reasons empty here so the frontend can dynamically fill it from the LLM stream.
    reasons = ""

    summary_payload = {
        "symbol": symbol,
        "name": name,
        "confidence": confidence,
        "direction": direction,
        "action_advice": action_advice,
        "position": position,
        "reasons": reasons,
        "stop_loss": stop_loss,
        "stage_name": l1.get('stage', '--').split(' — ')[1] if ' — ' in l1.get('stage', '') else l1.get('stage', '--'),
        "sector_name": sector_name,
        "sector_trend": sector_trend,
        "price_status": price_status
    }
    
    json_str = json.dumps(summary_payload, ensure_ascii=False)
    return f"__ADVISOR_SUMMARY_START__\n{json_str}\n__ADVISOR_SUMMARY_END__\n"

async def stream_advisor_report(symbol: str, name: str, data: Dict[str, Any], final: Dict[str, Any]):
    """
    Asynchronously streams the LLM report generation using Server-Sent Events / chunked yields.
    """
    l1 = data['layer1']
    l2 = data['layer2']
    l3 = data['layer3']
    
    # Prepend the summary immediately (instantly rendered, bypassing LLM wait time)
    summary = make_advisor_summary(symbol, name, data, final)
    yield summary
    
    user_prompt = USER_PROMPT_TEMPLATE.format(
        symbol=symbol,
        name=name,
        date=data['last_row']['date'],
        close=data['last_row']['close'],
        volume=data['last_row']['volume'],
        
        trend_direction=l1['trend_direction'],
        trend_strength=l1['trend_strength'],
        trend_timeframe_alignment=l1['trend_timeframe_alignment'],
        stage=l1['stage'],
        stage_num=l1['stage_num'],
        key_resistance=json.dumps(l1['key_resistance']),
        key_support=json.dumps(l1['key_support']),
        current_price_status=l1['current_price_status'],
        volume_trend_alignment=l1['volume_trend_alignment'],
        volume_ratio=l1['volume_ratio'],
        layer1_score=l1['layer1_score'],
        
        wyckoff_phase=l2['wyckoff_phase'],
        wyckoff_key_event=l2['wyckoff_key_event'],
        darvas_box=l2['darvas_box'],
        darvas_position=l2['darvas_position'],
        elliott_primary=l2['elliott_primary'],
        elliott_alternative=l2['elliott_alternative'],
        elliott_c_targets=json.dumps(l2.get('elliott_c_targets', {}), ensure_ascii=False),
        fib_retracements=json.dumps(l2['fib_key_levels']['retracements']),
        fib_extensions=json.dumps(l2['fib_key_levels']['extensions']),
        price_confluence=json.dumps(l2['price_confluence_zones'], ensure_ascii=False),
        layer2_score=l2['layer2_score'],
        
        bollinger_bandwidth=l3['bollinger_bandwidth'],
        bollinger_percent_b=l3['bollinger_percent_b'],
        bollinger_pattern=l3.get('bollinger_pattern', '无明确形态'),
        rsi_value=l3['rsi_value'],
        rsi_signal=l3['rsi_signal'],
        adx_value=l3['adx_value'],
        adx_state=l3['adx_state'],
        atr_value=l3['atr_value'],
        atr_state=l3['atr_state'],
        ema10_position=l3['ema10_position'],
        ema10_direction=l3['ema10_direction'],
        layer3_score=l3['layer3_score'],
        
        sector_name=final['sector_name'],
        sector_stage=final['sector_stage'],
        sector_trend=final['sector_trend'],
        sector_volume_state=final['sector_volume_state'],
        resonance_type=final['resonance_type'],
        resonance_modifier=final['resonance_modifier'],
        sector_score=final['sector_score'],
        
        final_confidence=final['final_confidence'],
        confidence_level=final['confidence_level'],
        operation_direction=final['operation_direction'],
        position_rec=final['position_rec'],
        stop_loss=final['stop_loss'],
        take_profit_t1=final['take_profit_t1'],
        take_profit_t2=final['take_profit_t2'],
        advice_log=json.dumps(final['advice_log'], ensure_ascii=False)
    )
    
    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt}
        ],
        "temperature": 0.2,
        "max_tokens": 2048,
        "stream": True, # Force SSE streaming on API
        "reasoning_effort": "none" # Disable thinking mode
    }
    
    try:
        async with httpx.AsyncClient() as client:
            print(f"[LLMClient] Calling streaming LLM API at {LLM_API_URL}...")
            async with client.stream(
                "POST",
                LLM_API_URL,
                headers={"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"},
                json=payload,
                timeout=30.0
            ) as response:
                if response.status_code == 200:
                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        if line.startswith("data: "):
                            data_str = line[6:].strip()
                            if data_str == "[DONE]":
                                break
                            try:
                                chunk_json = json.loads(data_str)
                                choices = chunk_json.get('choices', [])
                                if choices:
                                    delta = choices[0].get('delta', {})
                                    
                                    # Handle both reasoning and content
                                    reasoning = delta.get('reasoning', '')
                                    content = delta.get('content', '')
                                    
                                    # We suppress reasoning output so it doesn't show in the UI
                                    # as it delays the final conclusion and takes up too much space.
                                    
                                    if content:
                                        yield content
                            except Exception as e:
                                pass
                else:
                    error_msg = await response.aread()
                    print(f"[LLMClient] Streaming API returned status {response.status_code}. Error: {error_msg}")
                    yield f"\n\n**API 请求失败 (状态码: {response.status_code})**: {error_msg.decode('utf-8', errors='ignore')}"
    except Exception as e:
        print(f"[LLMClient] Streaming API connection error: {e}")
        yield f"\n\n**LLM API 连接失败**: {str(e)}\n请检查 API 地址和网络连接。"
