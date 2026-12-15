import pandas as pd
import numpy as np
from typing import Dict, Any, List, Tuple
from scipy.signal import argrelextrema

def calculate_sma(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(window=period).mean()

def calculate_ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()

def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    
    # Avoid division by zero
    rs = gain / loss.replace(0, 1e-9)
    rsi = 100 - (100 / (1 + rs))
    return rsi

def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high = df['High']
    low = df['Low']
    close = df['Close']
    
    prev_close = close.shift(1)
    
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(window=period).mean()
    return atr

def calculate_adx(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high = df['High']
    low = df['Low']
    close = df['Close']
    
    prev_high = high.shift(1)
    prev_low = low.shift(1)
    prev_close = close.shift(1)
    
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    
    up_move = high - prev_high
    down_move = prev_low - low
    
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    
    # Smooth TR and DM using wilder's smoothing (EMA-like)
    smoothed_tr = tr.rolling(window=period).mean() # Fallback simple moving average
    smoothed_plus_dm = pd.Series(plus_dm).rolling(window=period).mean()
    smoothed_minus_dm = pd.Series(minus_dm).rolling(window=period).mean()
    
    plus_di = 100 * (smoothed_plus_dm / smoothed_tr.replace(0, 1e-9))
    minus_di = 100 * (smoothed_minus_dm / smoothed_tr.replace(0, 1e-9))
    
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, 1e-9)
    adx = dx.rolling(window=period).mean()
    return pd.Series(adx, index=df.index)

def detect_swing_points(df: pd.DataFrame, window: int = 5) -> Tuple[List[Tuple[int, float, str]], pd.DataFrame]:
    """
    Detects local Swing Highs and Swing Lows.
    Returns a list of tuples: (index, price, 'high' or 'low')
    """
    highs = df['High'].values
    lows = df['Low'].values
    dates = df['Date'].values
    n = len(df)
    
    swings = []
    
    # Swing indicator columns
    df_swings = df.copy()
    df_swings['Swing_Type'] = None
    df_swings['Swing_Price'] = np.nan
    
    for i in range(window, n - window):
        is_high = True
        is_low = True
        
        for w in range(1, window + 1):
            if highs[i] < highs[i - w] or highs[i] < highs[i + w]:
                is_high = False
            if lows[i] > lows[i - w] or lows[i] > lows[i + w]:
                is_low = False
                
        if is_high:
            swings.append((i, highs[i], 'high', dates[i]))
            df_swings.at[i, 'Swing_Type'] = 'high'
            df_swings.at[i, 'Swing_Price'] = highs[i]
        elif is_low:
            swings.append((i, lows[i], 'low', dates[i]))
            df_swings.at[i, 'Swing_Type'] = 'low'
            df_swings.at[i, 'Swing_Price'] = lows[i]
            
    return swings, df_swings

def find_pivots_v2(prices: np.ndarray, order: int = 3):
    """
    Improved pivot detection from user-provided Elliott Wave logic.
    """
    prices = np.array(prices, dtype=float)
    hi_idx = argrelextrema(prices, np.greater_equal, order=order)[0]
    lo_idx = argrelextrema(prices, np.less_equal,    order=order)[0]

    # Threshold to filter noise
    threshold = (prices.max() - prices.min()) * 0.015

    def filter_extrema(idx_arr, is_high):
        result = []
        for i in idx_arr:
            if len(result) == 0:
                result.append(i)
            else:
                prev_i = result[-1]
                if abs(prices[i] - prices[prev_i]) < threshold:
                    if is_high and prices[i] > prices[prev_i]:
                        result[-1] = i
                    elif not is_high and prices[i] < prices[prev_i]:
                        result[-1] = i
                else:
                    result.append(i)
        return [(int(i), float(prices[i])) for i in result]

    highs = filter_extrema(hi_idx, True)
    lows  = filter_extrema(lo_idx, False)
    return highs, lows

def detect_abc_correction_after(
    typed_pivots: List[Tuple[int, float, str]],
    wave5: Tuple[int, float],
    max_b_price: float = None,
) -> List[Tuple[int, float]]:
    """
    Detect an ABC correction after wave 5.

    A is the first lower pivot after wave 5. B is the highest rebound after A
    (optionally capped below a promoted wave-5 high). C is the lowest low after
    B, so late C-wave extensions are not cut off by the first qualifying low.
    """
    remaining = [p for p in typed_pivots if p[0] > wave5[0]]
    wa = None
    for p in remaining:
        if p[2] == "L" and p[1] < wave5[1]:
            wa = (p[0], p[1])
            break
    if not wa:
        return None

    b_candidates = [
        (p[0], p[1])
        for p in remaining
        if p[0] > wa[0] and p[2] == "H" and p[1] > wa[1] and (max_b_price is None or p[1] < max_b_price)
    ]
    if not b_candidates:
        return None
    wb = max(b_candidates, key=lambda item: item[1])

    c_candidates = [
        (p[0], p[1])
        for p in remaining
        if p[0] > wb[0] and p[2] == "L" and p[1] < wb[1]
    ]
    if not c_candidates:
        return None
    wc = min(c_candidates, key=lambda item: item[1])

    return [wave5, wa, wb, wc]

def detect_impulse_wave_v2(prices: np.ndarray, highs, lows):
    """
    Elliott Wave 5-3 structure recognition.
    Searches across multiple lookbacks to find the most significant structure.
    """
    min_leg_bars = 5
    typed_pivots = sorted(
        [(int(i), float(p), "H") for i, p in highs] + [(int(i), float(p), "L") for i, p in lows],
        key=lambda x: x[0],
    )
    pivots = []
    for pivot in typed_pivots:
        if not pivots:
            pivots.append(pivot)
            continue
        last = pivots[-1]
        if pivot[2] == last[2]:
            if pivot[2] == "H" and pivot[1] > last[1]:
                pivots[-1] = pivot
            elif pivot[2] == "L" and pivot[1] < last[1]:
                pivots[-1] = pivot
        else:
            pivots.append(pivot)

    if len(pivots) < 6:
        return None, None

    best_impulse = None
    best_correction = None
    best_score = -1

    n_pivots = len(pivots)
    # Search through a wider range of recent pivots
    search_range = min(60, n_pivots - 5)
    
    for start_idx in range(n_pivots - search_range, n_pivots - 5):
        if start_idx < 0: continue
        p0 = pivots[start_idx]
        if p0[2] != "L":
            continue
        window = pivots[start_idx:]
        seq = window[:6]
        expected_types = ["L", "H", "L", "H", "L", "H"]
        if len(seq) < 6 or [p[2] for p in seq] != expected_types:
            continue

        try:
            # Check 5-wave impulse: 0(L), 1(H), 2(L), 3(H), 4(L), 5(H)
            w0, w1, w2, w3, w4, w5 = [(p[0], p[1]) for p in seq]

            if min(w1[0] - w0[0], w2[0] - w1[0], w3[0] - w2[0], w4[0] - w3[0], w5[0] - w4[0]) < min_leg_bars:
                continue
            
            # Basic sequence validation
            if not (w0[1] < w1[1] and w2[1] < w1[1] and w3[1] > w2[1]
                    and w4[1] < w3[1] and w5[1] > w4[1]):
                continue

            amp1 = w1[1] - w0[1]
            amp3 = w3[1] - w2[1]
            amp5 = w5[1] - w4[1]

            if amp1 <= 0 or amp3 <= 0 or amp5 <= 0:
                continue

            impulse_bars_to_w4 = w4[0] - w0[0]
            wave5_bars = w5[0] - w4[0]
            full_impulse_bars = w5[0] - w0[0]

            # Reject stale or over-stretched fifth waves. A formal chart label
            # should not keep using a years-old wave 5 after price has moved
            # materially above it, nor accept a fifth leg that dwarfs waves 0-4.
            if wave5_bars > max(120, int(impulse_bars_to_w4 * 3)):
                continue
            post_w5_bars = len(prices) - 1 - w5[0]
            if post_w5_bars > max(120, int(full_impulse_bars * 2.5)) and np.max(prices[w5[0]:]) > w5[1] * 1.01:
                continue

            # Core Elliott Rules
            if w2[1] <= w0[1]: continue # Wave 2 cannot retrace 100% of Wave 1
            if amp3 < amp1 and amp3 < amp5: continue # Wave 3 cannot be shortest
            if w4[1] <= w1[1]: continue # Wave 4 cannot enter Wave 1 area
            if w5[1] <= w3[1]: continue # Wave 5 must (usually) exceed Wave 3
            
            # Scoring based on length and Fibonacci harmony
            # Prefer longer waves (more price coverage)
            total_price_span = w5[1] - w0[1]
            score = (total_price_span / prices.max()) * 10 
            
            r2 = (w1[1] - w2[1]) / amp1
            r4 = (w3[1] - w4[1]) / amp3
            fib_targets = [0.382, 0.5, 0.618]
            for ft in fib_targets:
                if abs(r2 - ft) < 0.1: score += 1.0
                if abs(r4 - ft) < 0.1: score += 1.0

            candidate_impulse = [w0, w1, w2, w3, w4, w5]
            candidate_correction = None

            # Attempt to find ABC correction after Wave 5.
            correction = detect_abc_correction_after(window, w5)
            if correction:
                _, wa, wb, wc = correction
                if wa and wb and wc:
                    # In this simplified charting model, a correction B that
                    # materially exceeds wave 5 can be promoted only when it is
                    # a nearby extension. A much later high belongs to a new
                    # cycle and should invalidate this candidate instead.
                    if wb[1] > w5[1] * 1.01:
                        impulse_bars = w5[0] - w0[0]
                        promotion_bars = wb[0] - w5[0]
                        max_promotion_bars = max(60, int(impulse_bars * 2.5))
                        if promotion_bars > max_promotion_bars:
                            continue
                        promoted_w5 = wb
                        promoted_correction = detect_abc_correction_after(
                            window,
                            promoted_w5,
                            max_b_price=promoted_w5[1],
                        )
                        candidate_impulse = [w0, w1, w2, w3, w4, promoted_w5]
                        candidate_correction = promoted_correction
                    else:
                        candidate_correction = correction

            if score > best_score:
                best_score = score
                best_impulse = candidate_impulse
                best_correction = candidate_correction
        except:
            continue

    return best_impulse, best_correction

def calculate_wave5_targets(
    impulse: List[Tuple[int, float]],
    current_price: float,
    max_high_since_wave4: float,
    max_close_since_wave4: float,
) -> Dict[str, Any]:
    """
    Calculate wave-5 Fibonacci extension targets from the wave-4 low.

    Targets are classified by confirmation quality:
    - held: latest close is still above the target.
    - achieved: price has closed above the target at least once.
    - lost: achieved before, but latest close is back below it.
    - touched: intraday high reached it, but no close confirmed it.
    - next_unreached: first target not reached by intraday high.
    """
    w0, w1, w2, w3, w4, w5 = impulse
    wave1_len = w1[1] - w0[1]
    wave3_len = w3[1] - w2[1]
    raw_targets = [
        ("5=0.618x浪3", w4[1] + wave3_len * 0.618),
        ("5=1.000x浪3", w4[1] + wave3_len),
        ("5=1.000x浪1", w4[1] + wave1_len),
        ("5=1.618x浪1", w4[1] + wave1_len * 1.618),
        ("5=2.618x浪1", w4[1] + wave1_len * 2.618),
        ("5=4.236x浪1", w4[1] + wave1_len * 4.236),
    ]
    ordered_targets = []
    seen_prices = set()
    for label, price in sorted(raw_targets, key=lambda item: item[1]):
        rounded_price = round(float(price), 3)
        if rounded_price in seen_prices:
            continue
        seen_prices.add(rounded_price)
        ordered_targets.append({"label": label, "price": rounded_price})

    held = [target for target in ordered_targets if target["price"] <= current_price]
    achieved = [target for target in ordered_targets if target["price"] <= max_close_since_wave4]
    lost = [target for target in achieved if target["price"] > current_price]
    touched = [
        target
        for target in ordered_targets
        if target["price"] <= max_high_since_wave4 and target["price"] > max_close_since_wave4
    ]
    unreached = [target for target in ordered_targets if target["price"] > max_high_since_wave4]

    return {
        "base": "从第4浪低点按第1浪/第3浪长度做斐波那契扩展",
        "max_high_since_wave4": round(float(max_high_since_wave4), 3),
        "max_close_since_wave4": round(float(max_close_since_wave4), 3),
        "held": held,
        "achieved": achieved,
        "lost": lost,
        "touched": touched,
        "next": unreached[0] if unreached else None,
        "all": ordered_targets,
    }

def calculate_abc_c_targets(
    correction: List[Tuple[int, float]],
    current_price: float,
    min_low_since_b: float,
    min_close_since_b: float,
) -> Dict[str, Any]:
    """
    Calculate downside C-wave observation levels from B using A-wave length.

    For a standard post-impulse correction:
    - A length = wave5 high - A low.
    - C targets are projected downward from B.
    - Targets are observation levels, not deterministic forecasts.
    """
    wave5, wa, wb, wc = correction
    wave_a_len = wave5[1] - wa[1]
    if wave_a_len <= 0:
        return {}

    raw_targets = [
        ("C=0.618xA", wb[1] - wave_a_len * 0.618),
        ("C=1.000xA", wb[1] - wave_a_len),
        ("C=1.272xA", wb[1] - wave_a_len * 1.272),
        ("C=1.618xA", wb[1] - wave_a_len * 1.618),
        ("C=2.000xA", wb[1] - wave_a_len * 2.0),
    ]

    ordered_targets = []
    seen_prices = set()
    for label, price in sorted(raw_targets, key=lambda item: item[1], reverse=True):
        rounded_price = round(float(price), 3)
        if rounded_price in seen_prices:
            continue
        seen_prices.add(rounded_price)
        ordered_targets.append({"label": label, "price": rounded_price})

    achieved = [target for target in ordered_targets if min_close_since_b <= target["price"]]
    held = [target for target in achieved if current_price <= target["price"]]
    lost = [target for target in achieved if current_price > target["price"]]
    touched = [
        target
        for target in ordered_targets
        if min_low_since_b <= target["price"] and min_close_since_b > target["price"]
    ]
    unreached = [target for target in ordered_targets if min_low_since_b > target["price"]]
    next_target = unreached[0] if unreached else None
    downside_pct = None
    if next_target and current_price:
        downside_pct = round(max(0.0, (current_price - next_target["price"]) / current_price * 100), 2)

    return {
        "base": "从B浪高点按A浪长度向下投影C浪观察位",
        "wave_a_length": round(float(wave_a_len), 3),
        "wave5_high": round(float(wave5[1]), 3),
        "a_low": round(float(wa[1]), 3),
        "b_high": round(float(wb[1]), 3),
        "c_low": round(float(wc[1]), 3),
        "min_low_since_b": round(float(min_low_since_b), 3),
        "min_close_since_b": round(float(min_close_since_b), 3),
        "invalidation": {
            "reclaim_b": round(float(wb[1]), 3),
            "break_wave5_high": round(float(wave5[1]), 3),
        },
        "held": held,
        "achieved": achieved,
        "lost": lost,
        "touched": touched,
        "next": next_target,
        "downside_pct_to_next": downside_pct,
        "all": ordered_targets,
    }

def cluster_livermore_levels(swings: List[Tuple[int, float, str, Any]], threshold_pct: float = 0.02) -> Tuple[List[float], List[float]]:
    """
    Groups swing points together to find horizontal key support and resistance lines.
    """
    if not swings:
        return [], []
        
    high_prices = [p for _, p, t, _ in swings if t == 'high']
    low_prices = [p for _, p, t, _ in swings if t == 'low']
    
    def group_levels(prices):
        if not prices:
            return []
        sorted_prices = sorted(prices)
        groups = []
        current_group = [sorted_prices[0]]
        
        for p in sorted_prices[1:]:
            if (p - current_group[-1]) / current_group[-1] <= threshold_pct:
                current_group.append(p)
            else:
                groups.append(np.mean(current_group))
                current_group = [p]
        groups.append(np.mean(current_group))
        return sorted(groups)
        
    resistances = group_levels(high_prices)
    supports = group_levels(low_prices)
    return resistances, supports

def calculate_livermore_metrics(
    current_close: float,
    key_resistance: List[float],
    key_support: List[float],
    volume_ratio: float,
) -> Dict[str, Any]:
    nearest_resistance = key_resistance[0] if key_resistance else None
    nearest_support = key_support[0] if key_support else None

    distance_to_resistance_pct = None
    if nearest_resistance is not None and current_close:
        distance_to_resistance_pct = (nearest_resistance - current_close) / current_close * 100

    distance_to_support_pct = None
    if nearest_support is not None and current_close:
        distance_to_support_pct = (current_close - nearest_support) / current_close * 100

    return {
        "nearest_resistance": round(float(nearest_resistance), 3) if nearest_resistance is not None else None,
        "nearest_support": round(float(nearest_support), 3) if nearest_support is not None else None,
        "distance_to_resistance_pct": round(float(distance_to_resistance_pct), 2) if distance_to_resistance_pct is not None else None,
        "distance_to_support_pct": round(float(distance_to_support_pct), 2) if distance_to_support_pct is not None else None,
        "volume_ratio": round(float(volume_ratio), 3),
        "breakout_volume_required": 1.5,
        "volume_confirmed": bool(volume_ratio >= 1.5),
    }

def run_layer1_trend(df: pd.DataFrame, swings: List[Tuple[int, float, str, Any]], sector_df: pd.DataFrame = None) -> Dict[str, Any]:
    """
    Layer 1: Trend Direction, Weinstein Stage, Livermore Breakouts, Volume Alignment.
    Now with Mansfield RS (Relative Strength).
    """
    n = len(df)
    current_close = df['Close'].iloc[-1]
    current_vol = df['Volume'].iloc[-1]
    
    # 1.1 Dow Trend
    recent_swings = swings[-6:] if len(swings) >= 6 else swings
    trend_direction = "横盘"
    trend_strength = "弱"
    dow_structure_status = "结构不足"
    
    highs = [p for _, p, t, _ in recent_swings if t == 'high']
    lows = [p for _, p, t, _ in recent_swings if t == 'low']
    latest_high = float(highs[-1]) if highs else None
    previous_high = float(highs[-2]) if len(highs) >= 2 else None
    latest_low = float(lows[-1]) if lows else None
    previous_low = float(lows[-2]) if len(lows) >= 2 else None
    high_structure = "无足够高点"
    low_structure = "无足够低点"
    
    if len(highs) >= 2 and len(lows) >= 2:
        hh = highs[-1] > highs[-2]
        hl = lows[-1] > lows[-2]
        lh = highs[-1] < highs[-2]
        ll = lows[-1] < lows[-2]
        high_structure = "HH" if hh else ("LH" if lh else "平高")
        low_structure = "HL" if hl else ("LL" if ll else "平低")
        
        if hh and hl:
            trend_direction = "上涨"
            trend_strength = "强" if current_close > highs[-1] else "中"
            dow_structure_status = "上涨结构有效"
            if current_close < lows[-1]:
                trend_direction = "横盘"
                trend_strength = "弱"
                dow_structure_status = "上涨结构跌破防守"
        elif lh and ll:
            trend_direction = "下跌"
            trend_strength = "强" if current_close < lows[-1] else "中"
            dow_structure_status = "下跌结构有效"
            if current_close > highs[-1]:
                trend_direction = "横盘"
                trend_strength = "弱"
                dow_structure_status = "下跌结构向上失效"
        else:
            dow_structure_status = "高低点交错"
            if lh and current_close < lows[-1]:
                trend_direction = "下跌"
                trend_strength = "强" if previous_low is not None and current_close < previous_low else "中"
                dow_structure_status = "横盘跌破转下跌"
            elif hl and current_close > highs[-1]:
                trend_direction = "上涨"
                trend_strength = "强" if previous_high is not None and current_close > previous_high else "中"
                dow_structure_status = "横盘突破转上涨"
    elif len(highs) >= 2:
        high_structure = "HH" if highs[-1] > highs[-2] else ("LH" if highs[-1] < highs[-2] else "平高")
    elif len(lows) >= 2:
        low_structure = "HL" if lows[-1] > lows[-2] else ("LL" if lows[-1] < lows[-2] else "平低")
            
    # Label swings for Dow Visualization (HH, HL, LH, LL)
    dow_swings = []
    prev_h = None
    prev_l = None
    # Process the last 20 swings for visualization
    for s in swings[-20:]:
        idx, price, stype, date = s
        label = ''
        if stype == 'high':
            if prev_h is not None:
                label = 'HH' if price > prev_h else 'LH'
            prev_h = price
        else:
            if prev_l is not None:
                label = 'HL' if price > prev_l else 'LL'
            prev_l = price
        if label:
            dow_swings.append({'index': int(idx), 'price': float(price), 'label': label, 'type': stype})

    dow_metrics = {
        'latest_high': round(latest_high, 3) if latest_high is not None else None,
        'previous_high': round(previous_high, 3) if previous_high is not None else None,
        'latest_low': round(latest_low, 3) if latest_low is not None else None,
        'previous_low': round(previous_low, 3) if previous_low is not None else None,
        'high_structure': high_structure,
        'low_structure': low_structure,
        'structure_status': dow_structure_status,
        'current_close': round(float(current_close), 3),
        'confirmation_level': None,
        'invalidation_level': None,
    }
    if trend_direction == "上涨":
        dow_metrics['confirmation_level'] = round(latest_high, 3) if latest_high is not None else None
        dow_metrics['invalidation_level'] = round(latest_low, 3) if latest_low is not None else None
    elif trend_direction == "下跌":
        dow_metrics['confirmation_level'] = round(latest_low, 3) if latest_low is not None else None
        dow_metrics['invalidation_level'] = round(latest_high, 3) if latest_high is not None else None
    else:
        dow_metrics['confirmation_level'] = round(latest_high, 3) if latest_high is not None else None
        dow_metrics['invalidation_level'] = round(latest_low, 3) if latest_low is not None else None
            
    # 1.2 Weinstein Stage (Strict Official Methodology)
    df_date = df.copy()
    df_date.set_index('Date', inplace=True)
    df_weekly = df_date.resample('W').agg({
        'Open': 'first',
        'High': 'max',
        'Low': 'min',
        'Close': 'last',
        'Volume': 'sum'
    }).dropna()
    
    stage = "数据不足"
    stage_num = 0
    mansfield_rs_val = 0.0
    weinstein_metrics = {
        "weekly_close": None,
        "ma30w": None,
        "ma30w_slope_pct": None,
        "mansfield_rs": None,
        "weekly_volume_ratio": None,
        "volume_confirmed": False,
        "price_vs_ma_pct": None,
    }
    
    if len(df_weekly) >= 30:
        df_weekly['30W_SMA'] = df_weekly['Close'].rolling(window=30).mean()
        
        # --- Mansfield RS Calculation ---
        # Mansfield RS = ((Current_Price / Index_Price) / SMA(Price/Index_Price, 52) - 1) * 10
        if sector_df is not None and not sector_df.empty:
            s_df = sector_df.copy()
            s_df.set_index('Date', inplace=True)
            s_weekly = s_df.resample('W').agg({'Close': 'last'}).dropna()
            
            # Align timeframes
            combined = pd.concat([df_weekly['Close'], s_weekly['Close']], axis=1, keys=['Stock', 'Sector']).dropna()
            combined['Ratio'] = combined['Stock'] / combined['Sector']
            combined['SMA_Ratio_52'] = combined['Ratio'].rolling(window=min(len(combined), 52)).mean()
            combined['Mansfield_RS'] = (combined['Ratio'] / combined['SMA_Ratio_52'] - 1) * 10
            mansfield_rs_val = combined['Mansfield_RS'].iloc[-1] if not combined.empty else 0.0
            
        curr_w = df_weekly.iloc[-1]
        prev_w = df_weekly.iloc[-2]
        w_sma = curr_w['30W_SMA']
        w_close = curr_w['Close']
        
        # SMA Slope (Weinstein requires Rising for Stage 2, Falling for Stage 4, Flattening for 1/3)
        sma_4w = df_weekly['30W_SMA'].iloc[-4:]
        sma_slope = (sma_4w.iloc[-1] - sma_4w.iloc[0]) / sma_4w.iloc[0]
        
        # Volume Validation: Breakout week vol >= 1.5 * average of previous 4 weeks
        avg_vol_4w = df_weekly['Volume'].iloc[-5:-1].mean()
        vol_surge = curr_w['Volume'] >= avg_vol_4w * 1.5
        weekly_volume_ratio = curr_w['Volume'] / avg_vol_4w if avg_vol_4w > 0 else 1.0
        weinstein_metrics = {
            "weekly_close": round(float(w_close), 3),
            "ma30w": round(float(w_sma), 3) if not pd.isna(w_sma) else None,
            "ma30w_slope_pct": round(float(sma_slope * 100), 3) if not pd.isna(sma_slope) else None,
            "mansfield_rs": round(float(mansfield_rs_val), 3),
            "weekly_volume_ratio": round(float(weekly_volume_ratio), 3),
            "volume_confirmed": bool(vol_surge),
            "price_vs_ma_pct": round(float((w_close - w_sma) / w_sma * 100), 2) if w_sma else None,
        }
        
        # High/Low sequence validation for Stage 2 and 4
        # (Simplified: using the HH/HL/LH/LL from daily swings mapped to weekly context)
        is_uptrend = trend_direction == "上涨"
        is_downtrend = trend_direction == "下跌"

        # --- Weinstein Decision Matrix ---
        
        # Stage 2: Advancing (BUY)
        # 1. Price > 30W SMA
        # 2. SMA Slope > 0 (Rising)
        # 3. Mansfield RS > 0 (Outperforming)
        # 4. HH/HL Sequence established
        if w_close > w_sma and sma_slope > 0.002 and mansfield_rs_val > 0:
            stage = "Stage 2 — 上涨期"
            stage_num = 2
            
        # Stage 4: Declining (SELL/AVOID)
        # 1. Price < 30W SMA
        # 2. SMA Slope < 0 (Falling)
        # 3. Mansfield RS < 0 (Underperforming)
        # 4. LH/LL Sequence established
        elif w_close < w_sma and sma_slope < -0.002 and mansfield_rs_val < 0:
            stage = "Stage 4 — 下跌期"
            stage_num = 4
            
        # Stage 3: Top (DISTRIBUTION)
        # 1. Price crosses SMA back and forth
        # 2. SMA Slope flattens (± 0.002)
        # 3. After a Stage 2 run
        elif abs(sma_slope) <= 0.002 and w_close > df_weekly['Close'].mean():
            stage = "Stage 3 — 筑顶期"
            stage_num = 3
            
        # Stage 1: Basing (ACCUMULATION)
        # 1. Price crosses SMA back and forth
        # 2. SMA Slope flattens (± 0.002)
        # 3. After a Stage 4 decline
        elif abs(sma_slope) <= 0.002 and w_close <= df_weekly['Close'].mean():
            stage = "Stage 1 — 筑底期"
            stage_num = 1
            
        else:
            # Transition states
            if w_close > w_sma:
                stage = "Stage 1-2 突破酝酿"
                stage_num = 1.5
            else:
                stage = "Stage 3-4 破位转弱"
                stage_num = 3.5

    else:
        # Fallback to daily 150 MA
        ma150 = df['Close'].rolling(window=150).mean().iloc[-1]
        ma150_prev = df['Close'].rolling(window=150).mean().iloc[-5]
        slope = (ma150 - ma150_prev) / ma150_prev
        if current_close > ma150 and slope > 0.001:
            stage, stage_num = "Stage 2 — 上涨阶段", 2
        elif current_close < ma150 and slope < -0.001:
            stage, stage_num = "Stage 4 — 下跌阶段", 4
        else:
            stage, stage_num = "阶段转换中", 1.5
        weinstein_metrics = {
            "weekly_close": round(float(current_close), 3),
            "ma30w": round(float(ma150), 3),
            "ma30w_slope_pct": round(float(slope * 100), 3),
            "mansfield_rs": None,
            "weekly_volume_ratio": None,
            "volume_confirmed": False,
            "price_vs_ma_pct": round(float((current_close - ma150) / ma150 * 100), 2) if ma150 else None,
        }
            
    # 1.3 Livermore key levels & breakouts
    r_levels, s_levels = cluster_livermore_levels(swings)
    
    # Keep top 3 nearest
    r_levels = sorted([r for r in r_levels if r > current_close])[:2]
    s_levels = sorted([s for s in s_levels if s < current_close], reverse=True)[:2]
    
    key_resistance = [round(float(r), 3) for r in r_levels]
    key_support = [round(float(s), 3) for s in s_levels]
    
    # 1.4 Volume Breakout check
    vol_ma20 = df['Volume'].rolling(window=20).mean().iloc[-1]
    volume_ratio = current_vol / vol_ma20 if vol_ma20 > 0 else 1.0
    livermore_metrics = calculate_livermore_metrics(current_close, key_resistance, key_support, volume_ratio)
    
    current_price_status = "盘整"
    volume_trend_alignment = "正常"
    
    # Test for breakout / test of resistance / support
    if key_resistance:
        nearest_r = key_resistance[0]
        if current_close >= nearest_r:
            current_price_status = "突破"
            if volume_ratio >= 1.5:
                volume_trend_alignment = "放量突破"
            else:
                volume_trend_alignment = "无效突破"
        elif abs(current_close - nearest_r) / nearest_r < 0.02:
            current_price_status = "压制"
            
    if key_support and current_price_status == "盘整":
        nearest_s = key_support[0]
        if current_close <= nearest_s:
            current_price_status = "跌破"
        elif abs(current_close - nearest_s) / nearest_s < 0.02:
            current_price_status = "回踩/支撑"
            if df['Close'].iloc[-1] > df['Open'].iloc[-1] and volume_ratio < 1.0:
                volume_trend_alignment = "底部缩量止跌"
                
    # Basic score for Layer 1
    # 100: strong bull, 0: strong bear, 50: neutral
    l1_score = 50
    if trend_direction == "上涨":
        l1_score = 75 if trend_strength == "中" else 90
    elif trend_direction == "下跌":
        l1_score = 25 if trend_strength == "中" else 10
        
    # Adjust score based on Weinstein Stage
    if stage_num == 2:
        l1_score = max(l1_score, 75)
    elif stage_num == 4:
        l1_score = min(l1_score, 25)
        
    return {
        'trend_direction': trend_direction,
        'trend_timeframe_alignment': "日线与周线一致" if trend_direction == "上涨" and stage_num == 2 else "存在多周期冲突",
        'trend_strength': trend_strength,
        'stage': stage,
        'stage_num': stage_num,
        'weinstein_metrics': weinstein_metrics,
        'key_resistance': key_resistance,
        'key_support': key_support,
        'current_price_status': current_price_status,
        'volume_trend_alignment': volume_trend_alignment,
        'volume_ratio': round(volume_ratio, 3),
        'livermore_metrics': livermore_metrics,
        'dow_metrics': dow_metrics,
        'dow_swings': dow_swings,
        'layer1_score': l1_score
    }

def _darvas_position_from_box(current_close: float, box_high: float, box_low: float) -> str:
    if box_high <= 0 or box_low <= 0:
        return "盘整"
    breakout_pct = (current_close - box_high) / box_high * 100
    if current_close > box_high:
        if breakout_pct < 1:
            return "等待确认"
        if breakout_pct <= 5:
            return "向上突破"
        if breakout_pct <= 15:
            return "强势突破"
        return "延伸过度"
    if current_close < box_low:
        return "向下跌破"
    if current_close >= box_high * 0.98:
        return "测试箱顶"
    if current_close <= box_low * 1.02:
        return "测试箱底"
    return "箱内震荡"

def _darvas_required_volume_ratio(breakout_pct: float) -> float:
    if breakout_pct < 2:
        return 2.0
    if breakout_pct < 5:
        return 1.5
    return 1.2

def detect_darvas_boxes(
    df: pd.DataFrame,
    confirmation_days: int = 3,
    lookback: int = 240,
    margin: float = 0.003,
    trend_ma: int = 50,
) -> List[Dict[str, Any]]:
    """
    Detect Darvas boxes with the original-style 3-day state machine:
    find a confirmed top in an uptrend, then a confirmed bottom, then monitor
    breakout/breakdown. Pivot confirmation is delayed by N bars to avoid
    future-function style signals.
    """
    n = len(df)
    if n < max(trend_ma, confirmation_days * 2 + 1):
        return []

    highs = df['High'].values
    lows = df['Low'].values
    closes = df['Close'].values
    ma = df['Close'].rolling(trend_ma).mean().values
    start_i = max(confirmation_days * 2, n - lookback)
    boxes = []

    state = 0
    box_high = 0.0
    box_low = 0.0
    top_index = None
    bottom_index = None
    position = 0
    active_stop = 0.0
    active_box_index = None

    for i in range(start_i, n):
        pivot = i - confirmation_days
        if pivot < confirmation_days:
            continue

        is_uptrend = not pd.isna(ma[i]) and closes[i] > ma[i]

        if position and active_stop > 0 and lows[i] < active_stop:
            if active_box_index is not None and active_box_index < len(boxes):
                boxes[active_box_index].update({
                    "event": "breakdown",
                    "breakdown_index": int(i),
                    "end_index": int(i),
                })
            position = 0
            active_stop = 0.0
            active_box_index = None
            state = 0
        for idx in range(len(boxes) - 1, -1, -1):
            candidate = boxes[idx]
            if candidate.get("event") != "formed":
                continue
            if lows[i] < candidate["box_low"] * (1 - margin):
                candidate.update({
                    "event": "breakdown",
                    "breakdown_index": int(i),
                    "end_index": int(i),
                })
                if idx == len(boxes) - 1 and state == 2:
                    state = 0
                break

        if state == 0:
            high_window_start = max(0, i - confirmation_days * 2)
            if is_uptrend and highs[pivot] == np.max(highs[high_window_start:i + 1]):
                box_high = float(highs[pivot])
                top_index = int(pivot)
                state = 1

        elif state == 1:
            if highs[i] > box_high:
                box_high = float(highs[i])
                top_index = int(i)
                continue

            low_window_start = max(top_index if top_index is not None else 0, i - confirmation_days * 2)
            if lows[pivot] == np.min(lows[low_window_start:i + 1]):
                box_low = float(lows[pivot])
                bottom_index = int(pivot)
                if box_low > 0 and box_high > box_low:
                    boxes.append({
                        "start_index": int(min(top_index, bottom_index)),
                        "end_index": int(i),
                        "top_index": int(top_index),
                        "bottom_index": int(bottom_index),
                        "formed_index": int(i),
                        "box_high": box_high,
                        "box_low": box_low,
                        "box_width_pct": (box_high - box_low) / box_low * 100,
                        "top_touches": 1,
                        "bottom_touches": 1,
                        "event": "formed",
                        "darvas_stop_loss": round(float(box_low * (1 - margin)), 3),
                    })
                    state = 2
                else:
                    state = 0

        elif state == 2 and boxes:
            boxes[-1]["end_index"] = int(i)
            if closes[i] > box_high * (1 + margin):
                stop_loss = round(float(box_low * (1 - margin)), 3)
                boxes[-1].update({
                    "event": "breakout",
                    "breakout_index": int(i),
                    "darvas_stop_loss": stop_loss,
                })
                position = 1
                active_stop = stop_loss
                active_box_index = len(boxes) - 1
                state = 0
            elif lows[i] < box_low * (1 - margin):
                boxes[-1].update({
                    "event": "breakdown",
                    "breakdown_index": int(i),
                })
                state = 0

    return boxes

def calculate_darvas_analysis(df: pd.DataFrame) -> Dict[str, Any]:
    n = len(df)
    current_close = float(df['Close'].iloc[-1]) if n else 0.0
    if n < 10:
        return {
            "box_high": 0.0,
            "box_low": 0.0,
            "position": "数据不足",
            "boxes": [],
            "metrics": calculate_darvas_position_metrics(0.0, 0.0, current_close),
        }

    boxes = detect_darvas_boxes(df)
    fallback_used = False
    active_boxes = [box for box in boxes if box.get("event") != "breakdown"]
    if boxes and boxes[-1].get("event") != "breakdown":
        active_box = boxes[-1]
        box_high = float(active_box["box_high"])
        box_low = float(active_box["box_low"])
    else:
        fallback_used = True
        box_high = float(df['High'].iloc[-20:].max())
        box_low = float(df['Low'].iloc[-20:].min())
        active_box = {
            "start_index": int(max(0, n - 20)),
            "end_index": int(n - 1),
            "box_high": box_high,
            "box_low": box_low,
            "box_width_pct": (box_high - box_low) / box_low * 100 if box_low else None,
            "top_touches": None,
            "bottom_touches": None,
            "event": "fallback",
            "darvas_stop_loss": None,
        }

    position = "盘整" if fallback_used else _darvas_position_from_box(current_close, box_high, box_low)
    metrics = calculate_darvas_position_metrics(box_high, box_low, current_close)

    breakout_pct = (current_close - box_high) / box_high * 100 if box_high else None
    breakdown_pct = (current_close - box_low) / box_low * 100 if box_low else None
    volume_ma20 = df['Volume'].rolling(window=20).mean().iloc[-1] if 'Volume' in df else 0.0
    current_volume = float(df['Volume'].iloc[-1]) if 'Volume' in df else 0.0
    volume_ratio = current_volume / volume_ma20 if volume_ma20 and not pd.isna(volume_ma20) else 1.0
    required_volume_ratio = _darvas_required_volume_ratio(breakout_pct if breakout_pct is not None else 0.0)
    volume_confirmed = bool(position in ("向上突破", "强势突破", "延伸过度") and volume_ratio >= required_volume_ratio)

    box_count = 0 if fallback_used else (1 if active_boxes else 0)
    if not fallback_used and len(active_boxes) > 1:
        box_count = 1
        current = active_boxes[-1]
        for prev in reversed(active_boxes[:-1]):
            start_gap = current["start_index"] - prev["end_index"]
            near_prev_top = abs(current["box_low"] - prev["box_high"]) / prev["box_high"] <= 0.05 if prev["box_high"] else False
            if start_gap <= 30 and near_prev_top:
                box_count += 1
                current = prev
            else:
                break

    false_breakout_warning = ""
    if n >= 2 and box_high:
        prev_close = float(df['Close'].iloc[-2])
        if prev_close > box_high and current_close < box_high:
            false_breakout_warning = "前一交易日突破后收回箱体内，警惕假突破"
        elif position == "等待确认":
            false_breakout_warning = "收盘仅小幅越过箱顶，需继续确认"
        elif position in ("向上突破", "强势突破", "延伸过度") and not volume_confirmed:
            false_breakout_warning = "突破量能未达到达瓦斯过滤要求"

    metrics.update({
        "box_start_date": str(pd.to_datetime(df['Date'].iloc[int(active_box["start_index"])]).date()) if 'Date' in df else None,
        "box_end_date": str(pd.to_datetime(df['Date'].iloc[int(active_box["end_index"])]).date()) if 'Date' in df else None,
        "box_width_pct": round(float(active_box["box_width_pct"]), 2) if active_box.get("box_width_pct") is not None else None,
        "top_touches": active_box.get("top_touches"),
        "bottom_touches": active_box.get("bottom_touches"),
        "breakout_pct": round(float(breakout_pct), 2) if breakout_pct is not None else None,
        "breakdown_pct": round(float(breakdown_pct), 2) if breakdown_pct is not None else None,
        "volume_ratio": round(float(volume_ratio), 2),
        "required_volume_ratio": required_volume_ratio,
        "volume_confirmed": volume_confirmed,
        "breakout_quality": position,
        "box_count": box_count,
        "darvas_stop_loss": active_box.get("darvas_stop_loss") if active_box.get("darvas_stop_loss") is not None else (round(float(box_low), 3) if box_low and not fallback_used else None),
        "box_event": active_box.get("event"),
        "breakout_index": active_box.get("breakout_index"),
        "breakdown_index": active_box.get("breakdown_index"),
        "false_breakout_warning": false_breakout_warning,
        "fallback_used": fallback_used,
    })

    return {
        "box_high": box_high,
        "box_low": box_low,
        "position": position,
        "boxes": boxes,
        "metrics": metrics,
    }

def calculate_darvas_box_official(df: pd.DataFrame) -> Tuple[float, float, str]:
    """
    Strict Nicolas Darvas Box State Machine (Professional & Failsafe):
    Identifies the most recent valid structural box within a relevant time window.
    """
    analysis = calculate_darvas_analysis(df)
    return float(analysis["box_high"]), float(analysis["box_low"]), analysis["position"]

def calculate_darvas_position_metrics(box_high: float, box_low: float, current_close: float) -> Dict[str, Any]:
    box_height = box_high - box_low
    if box_height <= 0:
        return {
            "box_low": round(float(box_low), 3),
            "box_high": round(float(box_high), 3),
            "current_close": round(float(current_close), 3),
            "position_pct": None,
            "distance_to_top_pct": None,
            "distance_to_bottom_pct": None,
            "box_height_pct": None,
        }

    position_pct = (current_close - box_low) / box_height * 100
    distance_to_top_pct = (box_high - current_close) / current_close * 100 if current_close else None
    distance_to_bottom_pct = (current_close - box_low) / current_close * 100 if current_close else None
    box_height_pct = box_height / box_low * 100 if box_low else None

    return {
        "box_low": round(float(box_low), 3),
        "box_high": round(float(box_high), 3),
        "current_close": round(float(current_close), 3),
        "position_pct": round(float(position_pct), 1),
        "distance_to_top_pct": round(float(distance_to_top_pct), 2) if distance_to_top_pct is not None else None,
        "distance_to_bottom_pct": round(float(distance_to_bottom_pct), 2) if distance_to_bottom_pct is not None else None,
        "box_height_pct": round(float(box_height_pct), 2) if box_height_pct is not None else None,
    }

def wyckoff_display_label(event_code: str, climax_type: str = "") -> str:
    labels = {
        "SC": "卖压高潮",
        "BC": "追涨高潮",
        "AR_UP": "自动反弹",
        "AR_DOWN": "自动回落",
        "Spring": "假跌破",
        "UTAD": "假突破",
        "SOS": "放量突破",
        "SOW": "破位转弱",
        "EFFORT_RESULT": "量价背离",
    }
    if event_code == "AR":
        return labels["AR_UP"] if climax_type == "SC" else labels["AR_DOWN"]
    return labels.get(event_code, event_code)

def analyze_wyckoff_v2(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Advanced Wyckoff Analysis based on official skill guidelines.
    Detects events: SC/BC, AR, ST, Spring/UTAD, SOS/SOW.
    Identifies phases: A, B, C, D, E.
    """
    n = len(df)
    if n < 60:
        return {"phase": "数据不足", "event": "N/A", "score": 50, "waves": []}

    closes = df['Close'].values
    highs = df['High'].values
    lows = df['Low'].values
    volumes = df['Volume'].values
    avg_vol_20 = df['Volume'].rolling(20).mean().values
    avg_spread_20 = (df['High'] - df['Low']).rolling(20).mean().values

    ma20 = df['Close'].rolling(20).mean()
    ma60 = df['Close'].rolling(60).mean()
    ma60_now = ma60.iloc[-1]
    ma60_prev = ma60.iloc[-20] if n >= 80 else ma60.iloc[0]
    ma60_slope = 0.0 if pd.isna(ma60_now) or pd.isna(ma60_prev) or ma60_prev == 0 else (ma60_now - ma60_prev) / ma60_prev
    latest_close = closes[-1]
    latest_ma20 = ma20.iloc[-1]
    latest_ma60 = ma60.iloc[-1]

    lookback_1y = min(250, n)
    yr_high = df['High'].iloc[-lookback_1y:].max()
    yr_low = df['Low'].iloc[-lookback_1y:].min()
    yr_range = max(float(yr_high - yr_low), 1e-9)
    latest_position = (latest_close - yr_low) / yr_range
    last_5_close = closes[-5:].mean()

    prev_window = df['Close'].iloc[-80:-20] if n >= 100 else df['Close'].iloc[:-20]
    recent_window = df['Close'].iloc[-20:]
    making_recent_high = len(prev_window) > 0 and recent_window.max() > prev_window.max()
    making_recent_low = len(prev_window) > 0 and recent_window.min() < prev_window.min()
    up_environment = (
        not pd.isna(latest_ma20)
        and not pd.isna(latest_ma60)
        and latest_close > latest_ma20 > latest_ma60
        and ma60_slope > 0.01
    )
    down_environment = (
        not pd.isna(latest_ma20)
        and not pd.isna(latest_ma60)
        and latest_close < latest_ma20 < latest_ma60
        and ma60_slope < -0.01
    )
    
    # 1. Detect Climactic Action (SC or BC)
    # A single wide-volume bar is only a candidate. It becomes a Wyckoff
    # structure after a matching AR creates a valid trading range.
    lookback = min(120, n)

    climax_idx = -1
    climax_type = "" # "SC" or "BC"
    event_idx = n - 1
    
    for i in range(n - lookback, n - 5):
        if pd.isna(avg_vol_20[i]) or pd.isna(avg_spread_20[i]) or avg_vol_20[i] <= 0 or avg_spread_20[i] <= 0:
            continue
        if volumes[i] > avg_vol_20[i] * 1.8:
            spread = highs[i] - lows[i]
            if spread > avg_spread_20[i] * 1.5:
                position_at_i = (closes[i] - yr_low) / yr_range
                prior_20_return = (closes[i] - closes[max(0, i - 20)]) / max(closes[max(0, i - 20)], 1e-9)
                # Downward wide spread + high vol = SC
                if (
                    closes[i] < closes[i-1]
                    and (highs[i] - closes[i]) > (closes[i] - lows[i])
                    and (position_at_i <= 0.45 or prior_20_return <= -0.12)
                ):
                    climax_idx = i
                    climax_type = "SC"
                # Upward wide spread + high vol = BC
                elif (
                    closes[i] > closes[i-1]
                    and (closes[i] - lows[i]) > (highs[i] - closes[i])
                    and (position_at_i >= 0.55 or prior_20_return >= 0.18)
                ):
                    climax_idx = i
                    climax_type = "BC"
                    
    # 2. Define Trading Range (TR) based on Climax and AR
    tr_top = -1.0
    tr_bottom = -1.0
    ar_idx = -1
    
    if climax_idx != -1:
        # Find Automatic Rally/Reaction
        for i in range(climax_idx + 1, min(climax_idx + 20, n)):
            if climax_type == "SC": # Look for rally
                if closes[i] > highs[climax_idx]:
                    ar_idx = i
                    tr_top = highs[i]
                    tr_bottom = lows[climax_idx]
            else: # BC, look for reaction
                if closes[i] < lows[climax_idx]:
                    ar_idx = i
                    tr_bottom = lows[i]
                    tr_top = highs[climax_idx]

    valid_tr = False
    if climax_idx != -1 and ar_idx != -1 and tr_top > tr_bottom > 0:
        tr_width = (tr_top - tr_bottom) / max(tr_bottom, 1e-9)
        post = df.iloc[climax_idx:]
        near_top = (post['High'] >= tr_top * 0.985).sum()
        near_bottom = (post['Low'] <= tr_bottom * 1.015).sum()
        valid_tr = tr_width >= 0.025 and (near_top + near_bottom) >= 2
                    
    # 3. Phase & Event Logic
    if up_environment:
        current_phase = "趋势延续"
        current_event = "上涨推进"
    elif down_environment:
        current_phase = "趋势延续"
        current_event = "下跌推进"
    else:
        current_phase = "结构未确认"
        current_event = "盘整蓄势"
    
    # Check for Phase C (Spring or UTAD) in last 20 days
    if valid_tr:
        current_phase = "Phase B (原因积累)"
        current_event = "盘整蓄势"
    for i in range(n - 20, n):
        if valid_tr and lows[i] < tr_bottom:
            # Potential Spring: break bottom and recover
            recovery = any(closes[j] > tr_bottom for j in range(i, n))
            if recovery:
                current_phase = "Phase C (终极测试)"
                current_event = "Spring (弹簧回升)"
                event_idx = i
        if valid_tr and highs[i] > tr_top:
            # Potential UTAD: break top and fail
            failure = any(closes[j] < tr_top for j in range(i, n))
            if failure:
                current_phase = "Phase C (终极测试)"
                current_event = "UTAD (上冲回落)"
                event_idx = i

    # Check for Phase D/E (SOS or SOW)
    if valid_tr and last_5_close > tr_top:
        current_phase = "Phase D/E (趋势脱离)"
        current_event = "SOS (强势信号)"
        event_idx = n - 1
    elif valid_tr and last_5_close < tr_bottom:
        current_phase = "Phase D/E (破位下行)"
        current_event = "SOW (弱势信号)"
        event_idx = n - 1
        
    # Effort vs Result check
    effort_result = "和谐"
    recent_vol = volumes[-1]
    recent_spread = highs[-1] - lows[-1]
    avg_spread_recent = (df['High'] - df['Low']).rolling(10).mean().iloc[-1]
    
    if recent_vol > avg_vol_20[-1] * 1.3 and recent_spread < avg_spread_recent * 0.7:
        effort_result = "背离 (高量窄幅)"
        
    # Determine result. Do not classify "high position" as distribution by
    # itself; distribution/accumulation need a valid TR or confirming event.
    if valid_tr and climax_type == "SC":
        wyckoff_type = "吸筹"
    elif valid_tr and climax_type == "BC":
        wyckoff_type = "派发"
    elif up_environment:
        wyckoff_type = "上涨推进"
    elif down_environment:
        wyckoff_type = "下跌推进"
    elif latest_position >= 0.65:
        wyckoff_type = "高位震荡待确认"
    elif latest_position <= 0.35:
        wyckoff_type = "低位震荡待确认"
    else:
        wyckoff_type = "区间震荡待确认"
        
    # Definitive Event Overrides
    # An SOW or UTAD proves the structure is ultimately Distribution, regardless of how it started.
    if "SOW" in current_event or "UTAD" in current_event:
        wyckoff_type = "派发"
    # An SOS proves it's Accumulation
    elif "SOS" in current_event or "Spring" in current_event:
        wyckoff_type = "吸筹"
        
    if wyckoff_type in ("吸筹", "派发"):
        final_phase = f"{wyckoff_type}结构 — {current_phase}"
    else:
        final_phase = f"{wyckoff_type} — {current_phase}"
    
    # Score
    score = 50
    if wyckoff_type == "吸筹":
        score = 60
        if "Phase C" in current_phase: score = 75
        if "Phase D" in current_phase: score = 85
    elif wyckoff_type == "派发":
        score = 40
        if "Phase C" in current_phase: score = 25
        if "Phase D" in current_phase: score = 15
    elif wyckoff_type == "上涨推进":
        score = 70 if making_recent_high else 65
    elif wyckoff_type == "下跌推进":
        score = 30 if making_recent_low else 35
    elif wyckoff_type == "低位震荡待确认":
        score = 52
    elif wyckoff_type == "高位震荡待确认":
        score = 48

    events = []
    if climax_idx != -1:
        events.append({
            "index": int(climax_idx),
            "price": float(lows[climax_idx] if climax_type == "SC" else highs[climax_idx]),
            "label": wyckoff_display_label(climax_type),
            "type": "climax",
        })
    if ar_idx != -1:
        events.append({
            "index": int(ar_idx),
            "price": float(highs[ar_idx] if climax_type == "SC" else lows[ar_idx]),
            "label": wyckoff_display_label("AR", climax_type),
            "type": "reaction",
        })
    if current_event != "盘整蓄势":
        event_price = closes[event_idx]
        if "Spring" in current_event or "SOW" in current_event:
            event_price = lows[event_idx]
        elif "UTAD" in current_event or "SOS" in current_event:
            event_price = highs[event_idx]
        events.append({
            "index": int(event_idx),
            "price": float(event_price),
            "label": wyckoff_display_label(current_event.split(" ")[0]),
            "type": "current",
        })
    if effort_result != "和谐":
        events.append({
            "index": int(n - 1),
            "price": float(closes[-1]),
            "label": wyckoff_display_label("EFFORT_RESULT"),
            "type": "effort_result",
        })

    return {
        "phase": final_phase,
        "event": current_event,
        "effort_result": effort_result,
        "score": score,
        "tr": (float(tr_bottom), float(tr_top)) if tr_top > 0 else (0.0, 0.0),
        "events": events,
    }

def run_layer2_structure(df: pd.DataFrame, swings: List[Tuple[int, float, str, Any]]) -> Dict[str, Any]:
    """
    Layer 2: Wyckoff Phase, Darvas Box, Elliott Wave Heuristic, Fibonacci Levels.
    """
    current_close = df['Close'].iloc[-1]
    n = len(df)
    
    # 2.1 Darvas Box: valid-box detection plus breakout quality metrics.
    darvas_analysis = calculate_darvas_analysis(df)
    box_high = darvas_analysis["box_high"]
    box_low = darvas_analysis["box_low"]
    darvas_position = darvas_analysis["position"]
    darvas_metrics = darvas_analysis["metrics"]
        
    # 2.2 Wyckoff Phase Detector (Improved V2)
    wyck_results = analyze_wyckoff_v2(df)
    wyckoff_phase = wyck_results['phase']
    wyckoff_key_event = wyck_results['event']
    wyckoff_effort = wyck_results['effort_result']
    wyckoff_tr = wyck_results.get('tr', (0.0, 0.0))
    wyckoff_events = wyck_results.get('events', [])
    l2_score = wyck_results['score']

    # 2.3 Elliott Wave & Trend Path
    elliott_primary = "形态演化中 - 暂未识别到标准波浪"
    elliott_alternative = "正在追踪宏观波峰波谷..."
    elliott_waves = [] 
    elliott_targets = {}
    elliott_c_targets = {}
    
    close_prices = df['Close'].values
    
    # 1. Generate a Macro Trend Path (Covers the whole chart)
    # Using a large order to capture significant trend changes across the 1000+ bars
    macro_h, macro_l = find_pivots_v2(close_prices, order=max(20, len(df) // 30))
    macro_pivots = sorted(macro_h + macro_l, key=lambda x: x[0])
    
    # Macro path is a visual reference only. It must not be mixed with formal
    # Elliott labels, otherwise the chart can show invalid sequences.
    elliott_macro_waves = [
        {'index': int(p[0]), 'price': float(p[1]), 'label': f'[{i+1}]'} 
        for i, p in enumerate(macro_pivots)
    ]
    
    # 2. Try to find the most significant Elliott Impulse/Correction
    # We check multiple scales to find the best fit
    best_imp = None
    best_corr = None
    for order in [15, 8, 4]:
        h_v2, l_v2 = find_pivots_v2(close_prices, order=order)
        imp, corr = detect_impulse_wave_v2(close_prices, h_v2, l_v2)
        if imp:
            best_imp, best_corr = imp, corr
            break
            
    if best_imp:
        w0, w1, w2, w3, w4, w5 = best_imp
        if not best_corr:
            w5_idx = int(w5[0])
            post_w5_closes = df['Close'].iloc[w5_idx:]
            if not post_w5_closes.empty:
                max_close_since_w5 = float(post_w5_closes.max())
                if max_close_since_w5 > float(w5[1]) * 1.01:
                    promoted_idx = int(post_w5_closes.idxmax())
                    promoted_w5 = (promoted_idx, max_close_since_w5)
                    promoted_wave5_bars = promoted_idx - int(w4[0])
                    max_wave5_bars = max(120, int((int(w4[0]) - int(w0[0])) * 3))
                    if promoted_wave5_bars <= max_wave5_bars:
                        best_imp = [w0, w1, w2, w3, w4, promoted_w5]
                        w0, w1, w2, w3, w4, w5 = best_imp
                    else:
                        best_imp = None
        if not best_imp:
            elliott_primary = "形态演化中 - 暂未识别到标准波浪"
            elliott_waves = []
        else:
            # Create a clean formal Elliott sequence. Use one path only:
            # origin-1-2-3-4-5 or origin-1-2-3-4-5-A-B-C. The origin
            # stays unlabeled on the chart to avoid implying a "wave 0".
            e_points = [
                {'index': int(w0[0]), 'price': float(w0[1]), 'label': ''},
                {'index': int(w1[0]), 'price': float(w1[1]), 'label': '1'},
                {'index': int(w2[0]), 'price': float(w2[1]), 'label': '2'},
                {'index': int(w3[0]), 'price': float(w3[1]), 'label': '3'},
                {'index': int(w4[0]), 'price': float(w4[1]), 'label': '4'},
                {'index': int(w5[0]), 'price': float(w5[1]), 'label': '5'},
            ]
            if best_corr:
                _, wa, wb, wc = best_corr
                e_points.extend([
                    {'index': int(wa[0]), 'price': float(wa[1]), 'label': 'A'},
                    {'index': int(wb[0]), 'price': float(wb[1]), 'label': 'B'},
                    {'index': int(wc[0]), 'price': float(wc[1]), 'label': 'C'},
                ])
                b_idx = int(wb[0])
                c_window = df.iloc[b_idx:]
                min_low_since_b = c_window['Low'].min()
                min_close_since_b = c_window['Close'].min()
                elliott_c_targets = calculate_abc_c_targets(
                    best_corr,
                    current_close,
                    min_low_since_b,
                    min_close_since_b,
                )
                next_c_target = elliott_c_targets.get("next")
                achieved_c_targets = elliott_c_targets.get("achieved", [])
                lost_c_targets = elliott_c_targets.get("lost", [])
                touched_c_targets = elliott_c_targets.get("touched", [])
                deepest_confirmed = achieved_c_targets[-1] if achieved_c_targets else None
                if next_c_target:
                    distance_text = ""
                    if elliott_c_targets.get("downside_pct_to_next") is not None:
                        distance_text = f"，距当前约 {elliott_c_targets['downside_pct_to_next']}%"
                    if deepest_confirmed:
                        elliott_primary = (
                            f"5浪推动完成，目前处于C浪调整；已收盘确认 {deepest_confirmed['price']}（{deepest_confirmed['label']}），"
                            f"下一C浪观察位 {next_c_target['price']}（{next_c_target['label']}）{distance_text}；"
                            f"若重新站上B浪高点 {elliott_c_targets['invalidation']['reclaim_b']}，则C浪延伸假设失效"
                        )
                    elif touched_c_targets:
                        touch_target = touched_c_targets[-1]
                        elliott_primary = (
                            f"5浪推动完成，目前处于C浪调整；盘中触及 {touch_target['price']}（{touch_target['label']}）但未收盘确认，"
                            f"下一C浪观察位 {next_c_target['price']}（{next_c_target['label']}）{distance_text}；"
                            f"若重新站上B浪高点 {elliott_c_targets['invalidation']['reclaim_b']}，则C浪延伸假设失效"
                        )
                    else:
                        elliott_primary = (
                            f"5浪推动完成，目前处于C浪调整初段；下一C浪观察位 {next_c_target['price']}（{next_c_target['label']}）{distance_text}；"
                            f"若重新站上B浪高点 {elliott_c_targets['invalidation']['reclaim_b']}，则C浪延伸假设失效"
                        )
                elif lost_c_targets:
                    reclaim_target = lost_c_targets[-1]
                    elliott_primary = (
                        f"5浪推动完成，C浪目标曾被收盘确认后反弹，当前重新回到 {reclaim_target['price']}（{reclaim_target['label']}）上方；"
                        f"观察能否站稳并收复B浪高点 {elliott_c_targets['invalidation']['reclaim_b']}"
                    )
                elif deepest_confirmed:
                    elliott_primary = (
                        f"5浪推动完成，目前处于深度C浪调整；常规C浪观察位已全部收盘确认，"
                        f"需改用前低防守和反弹是否收复B浪高点 {elliott_c_targets['invalidation']['reclaim_b']} 判断"
                    )
                else:
                    elliott_primary = "5浪推动完成，目前处于调整浪 ABC 阶段"
            else:
                wave4_idx = int(w4[0])
                wave5_window = df.iloc[wave4_idx:]
                max_high_since_wave4 = wave5_window['High'].max()
                max_close_since_wave4 = wave5_window['Close'].max()
                elliott_targets = calculate_wave5_targets(
                    best_imp,
                    current_close,
                    max_high_since_wave4,
                    max_close_since_wave4,
                )
                next_target = elliott_targets.get("next")
                lost_targets = elliott_targets.get("lost", [])
                touched_targets = elliott_targets.get("touched", [])
                achieved_count = len(elliott_targets.get("achieved", []))
                if lost_targets:
                    reclaim_target = lost_targets[-1]
                    if next_target:
                        elliott_primary = (
                            f"推动浪第 5 浪扩展后回落，曾收盘确认 {achieved_count} 个扩展目标，"
                            f"但当前跌回 {reclaim_target['price']}（{reclaim_target['label']}）下方；"
                            f"观察能否重新收复该位并突破阶段高点 {round(max_high_since_wave4, 3)}，"
                            f"否则按第 5 浪冲高回落处理。上方未触及扩展位 {next_target['price']}（{next_target['label']}）"
                        )
                    else:
                        elliott_primary = (
                            f"推动浪第 5 浪强延伸后回落，常规扩展目标曾被收盘确认，"
                            f"但当前跌回 {reclaim_target['price']}（{reclaim_target['label']}）下方；"
                            f"观察能否重新收复该位，否则需按冲高回落和跟踪止盈处理"
                        )
                elif touched_targets:
                    touch_target = touched_targets[-1]
                    if next_target:
                        elliott_primary = (
                            f"推动浪第 5 浪运行中，已收盘确认 {achieved_count} 个扩展目标，"
                            f"盘中触及 {touch_target['price']}（{touch_target['label']}）但未收盘站稳；"
                            f"观察能否放量收复该位，确认后再看 {next_target['price']}（{next_target['label']}）"
                        )
                    else:
                        elliott_primary = (
                            f"推动浪第 5 浪运行中，已收盘确认 {achieved_count} 个扩展目标，"
                            f"盘中触及最后常规扩展位但未收盘站稳，需观察收盘确认和回撤风险"
                        )
                elif next_target:
                    elliott_primary = (
                        f"推动浪第 5 浪运行中，已越过 {achieved_count} 个常规扩展目标，"
                        f"下一扩展观察位 {next_target['price']}（{next_target['label']}）"
                    )
                else:
                    elliott_primary = "推动浪第 5 浪强延伸，常规扩展目标均已越过，需改用跟踪止盈和风险控制"

            elliott_waves = e_points
    else:
        # No formal Elliott count. Keep macro swings separate so the frontend
        # does not mistake broad swing references for Elliott wave labels.
        elliott_waves = []

    # 2.4 Wyckoff Specific Visualization
    # Find recent significant pivots (Phase C/D/E usually happens at the end)
    wyckoff_v2_h, wyckoff_v2_l = find_pivots_v2(close_prices, order=10)
    w_pivots = sorted(wyckoff_v2_h + wyckoff_v2_l, key=lambda x: x[0])
    wyckoff_waves = [{'index': int(p[0]), 'price': float(p[1]), 'label': ''} for p in w_pivots]
    
    # Label the VERY LATEST event on the chart
    if len(wyckoff_waves) > 0:
        wyckoff_waves[-1]['label'] = wyckoff_key_event
    
    # 2.5 Fibonacci levels based on recent major swing
    # Find major swing in the last 150 days
    df_fib = df.iloc[-min(150, n):]
    swing_high = df_fib['High'].max()
    swing_low = df_fib['Low'].min()
    
    diff = swing_high - swing_low
    fib_retracements = {
        '0.236': round(swing_high - diff * 0.236, 3),
        '0.382': round(swing_high - diff * 0.382, 3),
        '0.500': round(swing_high - diff * 0.500, 3),
        '0.618': round(swing_high - diff * 0.618, 3),
        '0.786': round(swing_high - diff * 0.786, 3)
    }
    
    fib_extensions = {
        '1.000': round(swing_high, 3),
        '1.272': round(swing_high + diff * 0.272, 3),
        '1.618': round(swing_high + diff * 0.618, 3)
    }
    
    # Detect price confluence zones (where Fib levels match Darvas or swing points within 1%)
    confluences = []
    all_levels = list(fib_retracements.values()) + list(fib_extensions.values())
    all_levels.append(box_low)
    all_levels.append(box_high)
    
    for level in set(all_levels):
        matches = 0
        sources = []
        for name, val in fib_retracements.items():
            if abs(level - val) / val <= 0.01:
                matches += 1
                sources.append(f"Fib {name} 回调")
        for name, val in fib_extensions.items():
            if abs(level - val) / val <= 0.01:
                matches += 1
                sources.append(f"Fib {name} 延伸")
        if abs(level - box_low) / box_low <= 0.01:
            matches += 1
            sources.append("箱体下沿")
        if abs(level - box_high) / box_high <= 0.01:
            matches += 1
            sources.append("箱体上沿")
            
        if matches >= 2:
            confluences.append({
                'price': round(level, 3),
                'sources': list(set(sources))
            })

    # Basic score for Layer 2: buying setup attractiveness
    l2_score = 50
    if wyckoff_phase.startswith("吸筹"):
        l2_score = 65
        if wyckoff_key_event == "Spring (弹簧回升)":
            l2_score = 80
        elif wyckoff_key_event == "SOS (强势信号)":
            l2_score = 85
    elif wyckoff_phase.startswith("上涨"):
        l2_score = 75
    elif wyckoff_phase.startswith("派发"):
        l2_score = 35
    elif wyckoff_phase.startswith("下跌"):
        l2_score = 30
    elif wyckoff_phase.startswith("低位"):
        l2_score = 52
    elif wyckoff_phase.startswith("高位"):
        l2_score = 48
        
    if darvas_position in ("向上突破", "强势突破"):
        l2_score += 10
    elif darvas_position == "延伸过度":
        l2_score += 5
    elif darvas_position in ("向下突破", "向下跌破"):
        l2_score -= 15
        
    l2_score = max(0, min(100, l2_score))
    
    return {
        'wyckoff_phase': wyckoff_phase,
        'wyckoff_key_event': wyckoff_key_event,
        'wyckoff_effort': wyckoff_effort,
        'wyckoff_tr': {
            'bottom': round(float(wyckoff_tr[0]), 3),
            'top': round(float(wyckoff_tr[1]), 3),
        },
        'wyckoff_events': wyckoff_events,
        'wyckoff_waves': wyckoff_waves,
        'darvas_box': f"{round(box_low, 2)} ~ {round(box_high, 3)}",
        'darvas_position': darvas_position,
        'darvas_metrics': darvas_metrics,
        'elliott_primary': elliott_primary,
        'elliott_alternative': elliott_alternative,
        'elliott_waves': elliott_waves,
        'elliott_macro_waves': elliott_macro_waves,
        'elliott_targets': elliott_targets,
        'elliott_c_targets': elliott_c_targets,
        'fib_key_levels': {
            'retracements': fib_retracements,
            'extensions': fib_extensions
        },
        'price_confluence_zones': confluences[:3],
        'layer2_score': l2_score
    }

def calculate_mfi(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """
    Money Flow Index (MFI) - A volume-weighted RSI proxy.
    """
    tp = (df['High'] + df['Low'] + df['Close']) / 3.0
    mf = tp * df['Volume']
    
    # Sign of money flow
    pos_mf = pd.Series(0.0, index=df.index)
    neg_mf = pd.Series(0.0, index=df.index)
    
    for i in range(1, len(df)):
        if tp.iloc[i] > tp.iloc[i-1]:
            pos_mf.iloc[i] = mf.iloc[i]
        elif tp.iloc[i] < tp.iloc[i-1]:
            neg_mf.iloc[i] = mf.iloc[i]
            
    mfr = pos_mf.rolling(window=period).sum() / neg_mf.rolling(window=period).sum().replace(0, 1e-9)
    return 100 - (100 / (1 + mfr))

def run_layer3_indicators(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Layer 3: Bollinger Bands, RSI, ADX, ATR, 10-day EMA.
    Upgraded with Bollinger 'Rational Analysis' and MFI.
    """
    close = df['Close']
    current_close = close.iloc[-1]
    n = len(df)
    
    # Bollinger Bands (20, 2)
    bb_mid = calculate_sma(close, 20)
    bb_std = close.rolling(window=20).std()
    bb_upper = bb_mid + 2 * bb_std
    bb_lower = bb_mid - 2 * bb_std
    
    bandwidth = (bb_upper - bb_lower) / bb_mid * 100
    percent_b = (close - bb_lower) / (bb_upper - bb_lower).replace(0, 1e-9)
    
    bw_val = bandwidth.iloc[-1]
    pb_val = percent_b.iloc[-1] * 100
    
    # 3.1 Squeeze Detection (Bollinger Rule 19)
    # A squeeze occurs when bandwidth reaches a 6-month (125-day) low
    bw_125_min = bandwidth.rolling(window=125).min().iloc[-1]
    is_squeeze = bw_val <= bw_125_min * 1.05 # Within 5% of 6-month low
    
    bb_state = "正常"
    if is_squeeze:
        bb_state = "低波动挤压 (Squeeze)"
    elif bw_val > bandwidth.rolling(window=125).mean().iloc[-1] * 1.5:
        bb_state = "高波动扩张"
        
    # 3.2 %b Position & Patterns (Bollinger Rules 15-16)
    pb_state = "中轨盘整"
    if pb_val > 100: pb_state = "超突上轨 (Continuation)"
    elif pb_val >= 80: pb_state = "上轨强势区"
    elif pb_val > 20 and pb_val < 80: pb_state = "带内震荡"
    elif pb_val <= 0: pb_state = "超跌下轨 (Continuation)"
    else: pb_state = "下轨弱势区"
    
    # 3.3 MFI (Money Flow Index) for Rational Analysis (Bollinger Method II)
    mfi = calculate_mfi(df, 10)
    mfi_val = mfi.iloc[-1]
    
    # 3.4 Pattern Recognition: W-Bottoms and M-Tops with %b Divergence
    pattern = "无明确形态"
    # W-Bottom: New price low but higher %b
    if pb_val < 20:
        prev_low_pb = percent_b.iloc[-20:-5].min() * 100
        prev_low_price = close.iloc[-20:-5].min()
        if current_close < prev_low_price and pb_val > prev_low_pb:
            pattern = "潜在 W 底 (底背离)"
    # M-Top: New price high but lower %b
    elif pb_val > 80:
        prev_high_pb = percent_b.iloc[-20:-5].max() * 100
        prev_high_price = close.iloc[-20:-5].max()
        if current_close > prev_high_price and pb_val < prev_high_pb:
            pattern = "潜在 M 顶 (顶背离)"
            
    # RSI (14)
    rsi = calculate_rsi(close, 14)
    rsi_val = rsi.iloc[-1]
    rsi_signal = "中性"
    if rsi_val > 70: rsi_signal = "超买"
    elif rsi_val < 30: rsi_signal = "超卖"
    
    # ADX (14) & ATR (14)
    adx = calculate_adx(df, 14)
    adx_val = adx.iloc[-1] if not pd.isna(adx.iloc[-1]) else 20.0
    adx_state = "趋势明确" if adx_val > 25 else ("无趋势/横盘" if adx_val < 15 else "趋势不明显")
    
    atr = calculate_atr(df, 14)
    atr_val = atr.iloc[-1]
    atr_ma20 = atr.rolling(window=20).mean().iloc[-1]
    atr_state = "波动率扩张" if atr_val > 1.5 * atr_ma20 else "正常"
    
    # 10 EMA (Schwartz rules)
    ema10 = calculate_ema(close, 10)
    ema10_val = ema10.iloc[-1]
    ema10_prev = ema10.iloc[-2]
    
    ema10_direction = "走平"
    slope_ema = (ema10_val - ema10_prev) / ema10_prev
    if slope_ema > 0.002: ema10_direction = "向上"
    elif slope_ema < -0.002: ema10_direction = "向下"
    ema10_position = "稳站EMA上方" if current_close > ema10_val * 1.015 else ("跌落EMA下方" if current_close < ema10_val * 0.985 else "在EMA附近缠绕")
    ema10_distance_pct = (current_close - ema10_val) / ema10_val * 100 if ema10_val else 0.0
    
    # Calculate Score
    l3_score = 50
    # Method II: Trend Following (%b > 0.8 + MFI > 80)
    if pb_val > 80 and mfi_val > 80: l3_score += 25
    elif pb_val < 20 and mfi_val < 20: l3_score -= 25
    
    # Add EMA & Pattern weight
    if current_close > ema10_val and ema10_direction == "向上": l3_score += 10
    if "W 底" in pattern: l3_score += 15
    if "M 顶" in pattern: l3_score -= 15
        
    l3_score = max(0, min(100, l3_score))
    
    return {
        'bollinger_bandwidth': f"{round(bw_val, 3)}% ({bb_state})",
        'bollinger_percent_b': f"{round(pb_val, 3)}% ({pb_state})",
        'bollinger_pattern': pattern,
        'bollinger_metrics': {
            'middle': round(float(bb_mid.iloc[-1]), 3),
            'upper': round(float(bb_upper.iloc[-1]), 3),
            'lower': round(float(bb_lower.iloc[-1]), 3),
            'bandwidth_pct': round(float(bw_val), 3),
            'percent_b': round(float(pb_val), 3),
            'state': bb_state,
            'position_state': pb_state,
            'mfi': round(float(mfi_val), 1),
        },
        'mfi_value': round(mfi_val, 1),
        'rsi_value': round(rsi_val, 1),
        'rsi_signal': rsi_signal,
        'adx_value': round(adx_val, 1),
        'adx_state': adx_state,
        'atr_value': round(atr_val, 3),
        'atr_state': atr_state,
        'wilder_metrics': {
            'rsi': round(float(rsi_val), 1),
            'rsi_upper': 70,
            'rsi_lower': 30,
            'adx': round(float(adx_val), 1),
            'adx_trend_threshold': 25,
            'atr': round(float(atr_val), 3),
            'atr_ma20': round(float(atr_ma20), 3) if not pd.isna(atr_ma20) else None,
            'atr_state': atr_state,
        },
        'ema10_position': ema10_position,
        'ema10_direction': ema10_direction,
        'schwartz_metrics': {
            'ema10': round(float(ema10_val), 3),
            'ema10_prev': round(float(ema10_prev), 3),
            'ema10_slope_pct': round(float(slope_ema * 100), 3),
            'distance_to_ema10_pct': round(float(ema10_distance_pct), 2),
            'position': ema10_position,
            'direction': ema10_direction,
        },
        'layer3_score': l3_score
    }

def analyze_full_stock(df: pd.DataFrame, sector_df: pd.DataFrame = None) -> Dict[str, Any]:
    """
    Executes all three technical analysis layers for a given stock DataFrame.
    """
    # Pre-checks
    if len(df) < 50:
        raise ValueError("Data series length too short. Need at least 50 periods.")
        
    swings, df_swings = detect_swing_points(df, window=5)
    
    l1 = run_layer1_trend(df, swings, sector_df)
    l2 = run_layer2_structure(df, swings)
    l3 = run_layer3_indicators(df)
    
    return {
        'layer1': l1,
        'layer2': l2,
        'layer3': l3,
        'last_row': {
            'date': df['Date'].iloc[-1].strftime('%Y-%m-%d'),
            'open': df['Open'].iloc[-1],
            'high': df['High'].iloc[-1],
            'low': df['Low'].iloc[-1],
            'close': df['Close'].iloc[-1],
            'volume': int(df['Volume'].iloc[-1])
        }
    }
