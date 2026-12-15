from typing import Dict, Any

def run_sector_analysis(sector_df: Any) -> Dict[str, Any]:
    """
    Simplified Layer 1 + Layer 2 analysis for the industry index.
    """
    from backend.technical_engine import analyze_full_stock
    
    try:
        res = analyze_full_stock(sector_df)
        l1 = res['layer1']
        l2 = res['layer2']
        
        # Sector score
        score = int((l1['layer1_score'] + l2['layer2_score']) / 2)
        
        return {
            'sector_stage': l1['stage'],
            'sector_trend': l1['trend_direction'],
            'sector_volume_state': "放量" if l1['volume_ratio'] >= 1.2 else ("缩量" if l1['volume_ratio'] < 0.8 else "正常"),
            'sector_score': score
        }
    except Exception as e:
        print(f"Error in sector analysis: {e}")
        return {
            'sector_stage': "Stage 1 — 筑底阶段",
            'sector_trend': "横盘",
            'sector_volume_state': "正常",
            'sector_score': 50
        }

def compute_final_verdict(stock_results: Dict[str, Any], sector_results: Dict[str, Any], sector_name: str) -> Dict[str, Any]:
    """
    Aggregates stock and sector signals, resolves conflicts, and generates
    final ratings, position advice, and precise key price levels.
    """
    l1 = stock_results['layer1']
    l2 = stock_results['layer2']
    l3 = stock_results['layer3']
    
    l1_score = l1['layer1_score']
    l2_score = l2['layer2_score']
    l3_score = l3['layer3_score']
    
    sector_score = sector_results['sector_score']
    
    # 4.2 Plate Resonance
    resonance_type = "板块无方向"
    resonance_modifier = 1.0
    
    stock_is_strong = (l1_score + l2_score) / 2 >= 65
    stock_is_weak = (l1_score + l2_score) / 2 <= 40
    sector_is_strong = sector_score >= 65
    sector_is_weak = sector_score <= 40
    
    if stock_is_strong and sector_is_strong:
        resonance_type = "共振看多"
        resonance_modifier = 1.15
    elif stock_is_strong and sector_is_weak:
        resonance_type = "个股独立强势"
        resonance_modifier = 0.90
    elif stock_is_weak and sector_is_strong:
        resonance_type = "个股落后板块"
        resonance_modifier = 0.85
    elif stock_is_weak and sector_is_weak:
        resonance_type = "双弱"
        resonance_modifier = 0.70
        
    # Calculate base confidence
    base_confidence = (l1_score * 0.3) + (l2_score * 0.3) + (l3_score * 0.2) + (sector_score * 0.2)
    
    # Apply plate resonance modifier
    final_confidence = base_confidence * resonance_modifier
    final_confidence = max(0, min(100, int(final_confidence)))
    
    # Defaults
    operation_direction = "观望"
    advice_log = []
    
    stage_num = l1['stage_num']
    trend_dir = l1['trend_direction']
    wyckoff_phase = l2['wyckoff_phase']
    wyckoff_event = l2['wyckoff_key_event']
    darvas_position = l2['darvas_position']
    bollinger_pattern = l3.get('bollinger_pattern', '')
    bullish_structure = wyckoff_phase.startswith("吸筹") or wyckoff_phase.startswith("上涨")
    confirmed_bull_event = wyckoff_event in ("Spring (弹簧回升)", "SOS (强势信号)") or darvas_position in ("向上突破", "强势突破")
    confirmed_bear_event = wyckoff_event in ("UTAD (上冲回落)", "SOW (弱势信号)") or darvas_position in ("向下突破", "向下跌破")
    
    # Hard Rule 7: Stage 4 or confirmed breakdown is banned from Long
    if stage_num == 4:
        operation_direction = "清仓" if trend_dir == "下跌" or confirmed_bear_event else "回避"
        advice_log.append("【硬规则提示】个股处于温斯坦 Stage 4 熊市阶段，绝对禁止做多！")
    elif stage_num >= 3.5 or confirmed_bear_event:
        operation_direction = "清仓" if trend_dir == "下跌" and confirmed_bear_event else "减持"
    elif trend_dir == "上涨" and stage_num >= 2:
        operation_direction = "买入" if final_confidence >= 65 and confirmed_bull_event else "持有"
    elif trend_dir == "上涨" and stage_num >= 1.5:
        operation_direction = "买入" if final_confidence >= 60 and confirmed_bull_event else "持有"
    elif bullish_structure and final_confidence >= 60:
        operation_direction = "轻仓买入"
    elif stage_num in (1, 3) or trend_dir == "横盘":
        operation_direction = "观望"
        
    # 4.3 Conflict Resolution Rules
    # Rule A: Trend vs Position (Trend Bull but confirmed Wyckoff Distribution)
    if trend_dir == "上涨" and wyckoff_phase.startswith("派发"):
        operation_direction = "减持" if confirmed_bear_event else "持有"
        final_confidence = min(final_confidence, 60)
        advice_log.append("【冲突判定】日线趋势看多，但威科夫结构显示派发风险。新买点降级，已有仓位以持有风控或减持为主，技术共振分上限封顶为 60 分。")
        
    # Rule B: Trend Bear but Spring setup in Accumulation
    if trend_dir == "下跌" and wyckoff_event == "Spring (弹簧回升)":
        operation_direction = "轻仓买入"
        advice_log.append("【冲突判定】趋势偏弱，但价格在威科夫积累区间下沿出现 Spring（弹簧/假跌破），支持轻仓试多并严格止损。")
        
    # Hard Rule 8: Low volume breakout check
    if l1['current_price_status'] == "突破" and l1['volume_trend_alignment'] == "无效突破":
        final_confidence = int(final_confidence * 0.85)
        advice_log.append("【硬规则提示】阻力突破缺乏成交量配合（成交量未达均量 1.5 倍），视为疑似假突破，操作建议防守降级。")

    # Bollinger divergence is a risk overlay: it can coexist with an upper-band
    # position, but it should prevent a simple bullish interpretation.
    if "M 顶" in bollinger_pattern:
        final_confidence = min(final_confidence, 65)
        if operation_direction in ("买入", "加仓", "轻仓买入"):
            operation_direction = "持有"
        advice_log.append("【冲突判定】布林相对位置仍处上轨强势区，但价格创新高时相对位置读数未同步创新高，触发潜在 M 顶顶背离。视为短线追高风险，技术共振分上限封顶为 65 分。")
    elif "W 底" in bollinger_pattern:
        advice_log.append("【指标提示】布林相对位置出现潜在 W 底底背离，说明下跌动能衰减，可作为低位止跌观察信号。")

    # 4.4 Trade Strategy Calculations
    close_price = stock_results['last_row']['close']
    atr_val = l3['atr_value']
    
    # Stop loss based on ATR or Darvas box low
    box_parts = l2['darvas_box'].split("~")
    try:
        box_low = float(box_parts[0].strip())
    except:
        box_low = close_price * 0.95
        
    # Standard N=1.5 ATR Stop-loss
    atr_stop = close_price - (1.5 * atr_val)
    stop_loss = round(max(atr_stop, box_low * 0.99), 3)
    
    # Take profit targets (structural Fib levels)
    tp_t1 = round(close_price + (close_price - stop_loss) * 1.5, 3)
    tp_t2 = round(close_price + (close_price - stop_loss) * 2.5, 3)
    
    # Override targets with actual Fibonacci extension levels if available
    fib_ext = l2['fib_key_levels']['extensions']
    if fib_ext.get('1.272') and fib_ext['1.272'] > close_price:
        tp_t1 = fib_ext['1.272']
    if fib_ext.get('1.618') and fib_ext['1.618'] > close_price:
        tp_t2 = fib_ext['1.618']
        
    # Position recommendation based on action and score
    position_rec = "观望 (0%)"
    if operation_direction in ("买入", "加仓", "轻仓买入"):
        if final_confidence >= 75:
            position_rec = "标准仓 (40~60%)"
        elif final_confidence >= 50:
            position_rec = "轻仓 (20~30%)"
        else:
            position_rec = "观望 (0%)"
            operation_direction = "观望"
    elif operation_direction == "持有":
        if final_confidence >= 65:
            position_rec = "持有 (50~70%)"
        elif final_confidence >= 50:
            position_rec = "轻仓持有 (20~40%)"
        else:
            position_rec = "观望 (0%)"
            operation_direction = "观望"
    elif operation_direction == "减持":
        position_rec = "降至 20~30%"
    elif operation_direction in ("清仓", "回避"):
        position_rec = "清仓/回避 (0%)"
            
    # Key Price Table construction
    price_table = [
        {"type": "核心阻力 1", "price": l1['key_resistance'][0] if l1['key_resistance'] else round(close_price * 1.05, 3), "source": "前期高点/箱体上沿"},
        {"type": "核心阻力 2", "price": l1['key_resistance'][1] if len(l1['key_resistance']) > 1 else round(close_price * 1.10, 3), "source": "斐波那契延伸位"},
        {"type": "核心支撑 1", "price": l1['key_support'][0] if l1['key_support'] else round(close_price * 0.95, 3), "source": "斐波那契回调/前低"},
        {"type": "核心支撑 2", "price": l1['key_support'][1] if len(l1['key_support']) > 1 else round(close_price * 0.90, 3), "source": "30周MA/历史密集成交区"},
        {"type": "突破确认价", "price": l1['key_resistance'][0] if l1['key_resistance'] else round(close_price * 1.03, 3), "source": "放量突破上限(需量比 >= 1.5)"},
        {"type": "止损参考价", "price": stop_loss, "source": "ATR 动态止损/箱体下沿"}
    ]
    
    # Confidence Level Text
    confidence_level = "低"
    if final_confidence >= 75:
        confidence_level = "高"
    elif final_confidence >= 50:
        confidence_level = "中"
        
    return {
        'sector_name': sector_name,
        'sector_stage': sector_results['sector_stage'],
        'sector_trend': sector_results['sector_trend'],
        'sector_volume_state': sector_results['sector_volume_state'],
        'resonance_type': resonance_type,
        'resonance_modifier': round(resonance_modifier, 3),
        'sector_score': sector_score,
        'final_confidence': final_confidence,
        'confidence_level': confidence_level,
        'operation_direction': operation_direction,
        'position_rec': position_rec,
        'stop_loss': stop_loss,
        'take_profit_t1': tp_t1,
        'take_profit_t2': tp_t2,
        'price_table': price_table,
        'advice_log': advice_log
    }
