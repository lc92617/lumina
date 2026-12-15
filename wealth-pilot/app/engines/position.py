"""位置大师 — ICT 机构交易 + 波浪理论 双引擎
ICT 微观: OrderBlock / FVG / BOS/ChoCh / 流动性池
波浪宏观: 浪型识别 / 斐波那契扩展 / 交替法则
"""
import numpy as np
import pandas as pd


def analyze_position(df: pd.DataFrame) -> dict:
    """
    位置大师综合诊断 = ICT(50%) + 波浪(50%)
    """
    if df.empty or len(df) < 60:
        return {"score": 50, "label": "数据不足", "ict": {}, "wave": {}}

    ict_result = analyze_ict(df)
    wave_result = analyze_wave(df)

    total = ict_result["score"] * 0.5 + wave_result["score"] * 0.5

    # 综合位置标签
    close = df["Close"].iloc[-1]
    high_52w = df["High"].tail(252).max() if len(df) >= 252 else df["High"].max()
    low_52w = df["Low"].tail(252).min() if len(df) >= 252 else df["Low"].min()
    pct_52w = (close - low_52w) / (high_52w - low_52w) * 100 if high_52w != low_52w else 50

    if pct_52w < 25:
        zone = "📗安全区(低位)"
    elif pct_52w < 50:
        zone = "📒中性区(中低位)"
    elif pct_52w < 75:
        zone = "📒中性区(中高位)"
    else:
        zone = "📕风险区(高位)"

    return {
        "score": round(total, 1),
        "label": zone,
        "pct_52w": round(pct_52w, 1),
        "ict": ict_result,
        "wave": wave_result,
    }


# ==================== ICT 微观 ====================

def analyze_ict(df: pd.DataFrame) -> dict:
    close = df["Close"].values
    high = df["High"].values
    low = df["Low"].values
    volume = df["Volume"].values
    scores = {}

    # 1. 结构分析 BOS/ChoCh (30%)
    bos_score, bos_label = _detect_structure(high, low, close)
    scores["structure"] = {"score": bos_score, "label": bos_label}

    # 2. 公允价值缺口 FVG (25%)
    fvg_score, fvg_label = _detect_fvg(high, low, close)
    scores["fvg"] = {"score": fvg_score, "label": fvg_label}

    # 3. 订单块 OrderBlock (25%)
    ob_score, ob_levels = _detect_order_block(high, low, close, volume)
    scores["order_block"] = {"score": ob_score, "levels": ob_levels}

    # 4. 斐波那契回撤 (20%)
    fib_score, fib_levels = _calc_fib_levels(high, low, close)
    scores["fib"] = {"score": fib_score, "levels": fib_levels}

    total = (
        bos_score * 0.30
        + fvg_score * 0.25
        + ob_score * 0.25
        + fib_score * 0.20
    )

    # 支撑阻力
    support, resistance = _find_sr(high, low, close)

    return {
        "score": round(total, 1),
        "label": bos_label,
        "detail": scores,
        "support": support,
        "resistance": resistance,
    }


def _detect_structure(high, low, close):
    """检测 BOS (Break of Structure) / ChoCh (Change of Character)"""
    n = len(close)
    if n < 20:
        return 50, "数据不足"

    # 最近20根K线找波段高低点
    recent_high = high[-20:].max()
    recent_low = low[-20:].min()
    prev_high = high[-40:-20].max() if n >= 40 else recent_high
    prev_low = low[-40:-20].min() if n >= 40 else recent_low

    cur = close[-1]
    is_bullish = cur > recent_high * 0.98  # 突破近期高点 → BOS
    is_bearish = cur < recent_low * 1.02   # 跌破近期低点 → BOS

    # 简单 ChoCh 检测：趋势中反向突破前低/前高
    trend_up = close[-1] > close[-20]
    if trend_up and cur < prev_low:
        label = "⚠ ChoCh 转空"
        score = 25
    elif not trend_up and cur > prev_high:
        label = "📈 ChoCh 转多"
        score = 75
    elif is_bullish and trend_up:
        label = "🚀 BOS 突破向上"
        score = 85
    elif is_bearish and not trend_up:
        label = "📉 BOS 跌破向下"
        score = 20
    elif trend_up:
        label = "📈 上升结构延续"
        score = 70
    else:
        label = "📉 下降结构延续"
        score = 35

    return score, label


def _detect_fvg(high, low, close):
    """检测公允价值缺口 FVG (Fair Value Gap)"""
    n = len(close)
    if n < 5:
        return 50, "数据不足"

    fvg_count = 0
    for i in range(-5, -1):
        # 上涨 FVG: 当前最低 > 前前最高
        if low[i] > high[i-2]:
            fvg_count += 1
        # 下跌 FVG: 当前最高 < 前前最低
        elif high[i] < low[i-2]:
            fvg_count += 1

    if fvg_count >= 3:
        label = "多个 FVG，回补压力大"
        score = 35
    elif fvg_count == 2:
        label = "存在 FVG，关注回补"
        score = 45
    elif fvg_count == 1:
        label = "个别 FVG"
        score = 55
    else:
        label = "无 FVG，价格连续"
        score = 70

    return score, label


def _detect_order_block(high, low, close, volume):
    """检测订单块 (简化版：高成交量密集区)"""
    n = len(close)
    if n < 20:
        return 50, []

    # 找最近20根K线中成交量最大的位置
    vol_series = pd.Series(volume[-20:])
    max_vol_idx = vol_series.idxmax()
    ob_price = close[-20 + max_vol_idx]

    cur = close[-1]
    # 如果当前价在 OB 上方，OB 是支撑；反之是阻力
    if cur > ob_price:
        ob_type = "支撑"
        score = 75
    elif cur < ob_price:
        ob_type = "阻力"
        score = 35
    else:
        ob_type = "当前区域"
        score = 50

    return score, [{"price": round(ob_price, 2), "type": ob_type, "volume_rank": "最高"}]


def _calc_fib_levels(high, low, close):
    """斐波那契回撤位计算"""
    n = len(close)
    if n < 60:
        return 50, []

    # 用最近60根K线的高低点
    h = high[-60:].max()
    l = low[-60:].min()
    cur = close[-1]
    diff = h - l
    if diff == 0:
        return 50, []

    levels = {
        0.236: h - diff * 0.236,
        0.382: h - diff * 0.382,
        0.5: h - diff * 0.5,
        0.618: h - diff * 0.618,
        0.786: h - diff * 0.786,
    }

    # 判断当前位置
    if cur <= levels[0.786]:
        score = 80  # 深度回撤，反弹概率高
        zone = "深度回撤区"
    elif cur <= levels[0.618]:
        score = 70
        zone = "0.618 黄金位"
    elif cur <= levels[0.5]:
        score = 60
        zone = "0.5 中位"
    elif cur <= levels[0.382]:
        score = 50
        zone = "0.382 浅回调"
    elif cur <= levels[0.236]:
        score = 40
        zone = "接近前高"
    else:
        score = 25
        zone = "突破前高/创新高"

    fib_list = [{"ratio": k, "price": round(v, 2)} for k, v in sorted(levels.items())]
    return score, fib_list


def _find_sr(high, low, close):
    """找最近的支撑和阻力"""
    n = len(close)
    if n < 20:
        return round(low[-1], 2), round(high[-1], 2)

    recent_highs = pd.Series(high[-20:])
    recent_lows = pd.Series(low[-20:])

    # 简单方法：近期最高/最低作为阻力/支撑
    support = round(recent_lows.min(), 2)
    resistance = round(recent_highs.max(), 2)
    return support, resistance


# ==================== 波浪理论 ====================

def analyze_wave(df: pd.DataFrame) -> dict:
    """波浪理论宏观分析"""
    close = df["Close"].values
    high = df["High"].values
    low = df["Low"].values
    n = len(close)

    if n < 100:
        return {"score": 50, "label": "数据不足", "detail": {}}

    scores = {}

    # 1. 浪型识别 (40%)
    wave_result = _identify_wave(high, low, close)
    scores["wave_pattern"] = wave_result

    # 2. 斐波那契扩展目标 (30%)
    ext_result = _calc_fib_extension(high, low, close)
    scores["fib_targets"] = ext_result

    # 3. 波浪通道 (15%)
    channel_score = _calc_wave_channel(high, low, close)
    scores["channel"] = {"score": channel_score}

    # 4. 交替法则验证 (15%)
    alternation_score = _check_alternation(high, low, close)
    scores["alternation"] = {"score": alternation_score}

    total = (
        wave_result["score"] * 0.40
        + ext_result["score"] * 0.30
        + channel_score * 0.15
        + alternation_score * 0.15
    )

    return {
        "score": round(total, 1),
        "label": wave_result["label"],
        "detail": scores,
        "targets": ext_result.get("targets", []),
    }


def _identify_wave(high, low, close):
    """简化版波浪识别"""
    n = len(close)
    # 用价格走势判断大方向
    ma20 = pd.Series(close).rolling(20).mean().values
    ma60 = pd.Series(close).rolling(60).mean().values

    cur = close[-1]
    trend_20 = "up" if close[-1] > close[-20] else "down"
    trend_60 = "up" if close[-1] > close[-60] else "down"

    # 找近期高低点转折
    swings = _find_swings(high, low)

    if trend_60 == "up" and trend_20 == "up":
        # 上升趋势中 → 判断是推动浪还是调整
        if cur > ma60[-1] * 1.05:
            label = "推动浪 3 中段"
            score = 80
            wave_info = "主升浪，动能充沛"
        elif cur > ma60[-1]:
            label = "推动浪 1 或 5"
            score = 70
            wave_info = "上升推动中"
        else:
            label = "浪 2/4 回调"
            score = 55
            wave_info = "调整浪，关注支撑"
    elif trend_60 == "down" and trend_20 == "down":
        if cur < ma60[-1] * 0.95:
            label = "C 浪下跌"
            score = 20
            wave_info = "主跌浪，风险较大"
        elif cur < ma60[-1]:
            label = "A 浪下跌"
            score = 35
            wave_info = "下跌初期"
        else:
            label = "B 浪反弹"
            score = 45
            wave_info = "下跌中反弹，注意前高阻力"
    else:
        label = "浪型转换中"
        score = 50
        wave_info = "方向不明确"

    return {"score": score, "label": label, "info": wave_info}


def _find_swings(high, low):
    """找价格摆动点"""
    swings = []
    n = len(high)
    for i in range(10, n - 10):
        # 局部高点
        if high[i] == max(high[i-5:i+6]):
            swings.append({"type": "high", "idx": i, "price": high[i]})
        # 局部低点
        if low[i] == min(low[i-5:i+6]):
            swings.append({"type": "low", "idx": i, "price": low[i]})
    return swings


def _calc_fib_extension(high, low, close):
    """斐波那契扩展目标位"""
    n = len(close)
    if n < 60:
        return {"score": 50, "targets": []}

    h = high[-60:].max()
    l = low[-60:].min()
    cur = close[-1]
    diff = h - l

    targets = [
        {"ratio": 1.0, "price": round(h, 2), "desc": "前高"},
        {"ratio": 1.272, "price": round(l + diff * 1.272, 2), "desc": "浪3目标"},
        {"ratio": 1.618, "price": round(l + diff * 1.618, 2), "desc": "浪3强目标"},
        {"ratio": 2.0, "price": round(l + diff * 2.0, 2), "desc": "浪5目标"},
        {"ratio": 2.618, "price": round(l + diff * 2.618, 2), "desc": "浪5极限"},
    ]

    # 当前价相对于各目标的位置
    above_1 = cur > h
    score = 70 if not above_1 else 40  # 未过前高 = 还有上升空间

    return {"score": score, "targets": targets}


def _calc_wave_channel(high, low, close):
    """波浪通道评估"""
    n = len(close)
    if n < 60:
        return 50

    # 简单通道：用最近60日的线性回归通道
    x = np.arange(60)
    y = close[-60:]
    coeff = np.polyfit(x, y, 1)
    midline = np.polyval(coeff, x)

    cur = close[-1]
    mid = midline[-1]
    upper = mid + (high[-60:].max() - low[-60:].min()) * 0.5
    lower = mid - (high[-60:].max() - low[-60:].min()) * 0.5

    if cur > upper:
        return 40  # 突破上轨，可能延长
    elif cur < lower:
        return 35  # 跌破下轨，弱势
    else:
        return 60  # 通道内运行


def _check_alternation(high, low, close):
    """交替法则验证 (简化)"""
    n = len(close)
    if n < 60:
        return 50

    # 简单判断：如果近期的两个回调段幅度差异明显 → 交替成立
    swings = _find_swings(high, low)
    if len(swings) < 4:
        return 50

    # 找最近两个同向波动
    corrections = []
    for i in range(1, len(swings)):
        if swings[i]["type"] == swings[i-1]["type"]:
            continue
        pct = abs(swings[i]["price"] - swings[i-1]["price"]) / swings[i-1]["price"]
        corrections.append(pct)

    if len(corrections) >= 2:
        ratio = max(corrections[-2:]) / (min(corrections[-2:]) + 1e-10)
        if 0.3 < ratio < 0.7 or ratio > 1.5:
            return 75  # 交替明显
    return 50
