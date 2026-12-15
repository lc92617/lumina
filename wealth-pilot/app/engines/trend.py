"""趋势大师 — 道氏理论
评估维度：均线排列、ADX趋势强度、MACD、多周期共振
"""
import numpy as np
import pandas as pd


def analyze_trend(df: pd.DataFrame) -> dict:
    """
    输入: yfinance 日线 DataFrame (columns: Open, High, Low, Close, Volume)
    输出: {score, label, detail}
    """
    if df.empty or len(df) < 60:
        return {"score": 50, "label": "数据不足", "detail": {}}

    close = df["Close"].values
    high = df["High"].values
    low = df["Low"].values
    scores = {}

    # 1. 均线排列 (权重 30%)
    ma5 = pd.Series(close).rolling(5).mean().iloc[-1]
    ma10 = pd.Series(close).rolling(10).mean().iloc[-1]
    ma20 = pd.Series(close).rolling(20).mean().iloc[-1]
    ma60 = pd.Series(close).rolling(60).mean().iloc[-1]
    ma120 = pd.Series(close).rolling(120).mean().iloc[-1] if len(close) >= 120 else ma60

    # 多头排列得分
    bullish_count = sum([
        ma5 > ma10, ma10 > ma20, ma20 > ma60, ma60 > ma120
    ])
    if bullish_count == 4:
        ma_score = 90
        ma_label = "完美多头排列"
    elif bullish_count >= 3:
        ma_score = 75
        ma_label = "多头排列"
    elif bullish_count >= 2:
        ma_score = 55
        ma_label = "均线交织"
    elif bullish_count == 0:
        ma_score = 15
        ma_label = "空头排列"
    else:
        ma_score = 35
        ma_label = "偏空排列"
    scores["ma"] = {"score": ma_score, "label": ma_label}

    # 2. ADX 趋势强度 (权重 25%)
    adx_val, adx_label = _calc_adx(high, low, close)
    adx_score = min(adx_val * 2, 100) if adx_val > 15 else max(30, adx_val * 2)
    scores["adx"] = {"score": adx_score, "label": adx_label, "value": round(adx_val, 1)}

    # 3. MACD (权重 25%)
    macd_score, macd_label = _calc_macd(close)
    scores["macd"] = {"score": macd_score, "label": macd_label}

    # 4. 多周期共振 (权重 20%)
    resonance_score = _calc_resonance(df)
    scores["resonance"] = {"score": resonance_score, "label": _resonance_label(resonance_score)}

    # 综合
    total = (
        ma_score * 0.30
        + adx_score * 0.25
        + macd_score * 0.25
        + resonance_score * 0.20
    )

    # 趋势标签
    if total >= 80:
        trend_label = "🔺强势上涨"
    elif total >= 65:
        trend_label = "🔺温和上涨"
    elif total >= 45:
        trend_label = "➡️震荡"
    elif total >= 30:
        trend_label = "🔻温和下跌"
    else:
        trend_label = "🔻加速下跌"

    return {
        "score": round(total, 1),
        "label": trend_label,
        "detail": scores,
        "key_levels": {
            "ma5": round(ma5, 2),
            "ma20": round(ma20, 2),
            "ma60": round(ma60, 2),
            "ma120": round(ma120, 2),
        }
    }


def _calc_adx(high, low, close, period=14):
    """计算 ADX"""
    if len(close) < period * 2:
        return 15, "数据不足"

    df = pd.DataFrame({"high": high, "low": low, "close": close})
    df["tr"] = np.maximum(
        df["high"] - df["low"],
        np.maximum(
            abs(df["high"] - df["close"].shift(1)),
            abs(df["low"] - df["close"].shift(1))
        )
    )
    df["atr"] = df["tr"].rolling(period).mean()
    df["up"] = df["high"] - df["high"].shift(1)
    df["down"] = df["low"].shift(1) - df["low"]
    df["plus_dm"] = np.where((df["up"] > df["down"]) & (df["up"] > 0), df["up"], 0)
    df["minus_dm"] = np.where((df["down"] > df["up"]) & (df["down"] > 0), df["down"], 0)
    df["plus_di"] = 100 * (df["plus_dm"].rolling(period).mean() / df["atr"])
    df["minus_di"] = 100 * (df["minus_dm"].rolling(period).mean() / df["atr"])
    df["dx"] = 100 * abs(df["plus_di"] - df["minus_di"]) / (df["plus_di"] + df["minus_di"] + 1e-10)
    adx = df["dx"].rolling(period).mean().iloc[-1]

    if adx > 40:
        label = "强趋势"
    elif adx > 25:
        label = "中等趋势"
    elif adx > 15:
        label = "弱趋势"
    else:
        label = "无趋势(盘整)"
    return adx, label


def _calc_macd(close, fast=12, slow=26, signal=9):
    """计算 MACD 状态"""
    ema_fast = pd.Series(close).ewm(span=fast).mean()
    ema_slow = pd.Series(close).ewm(span=slow).mean()
    dif = ema_fast - ema_slow
    dea = dif.ewm(span=signal).mean()
    macd = 2 * (dif - dea)

    cur_dif = dif.iloc[-1]
    cur_dea = dea.iloc[-1]
    cur_macd = macd.iloc[-1]
    prev_dif = dif.iloc[-2]

    # 金叉/死叉
    if cur_dif > cur_dea and prev_dif <= dea.iloc[-2]:
        label = "金叉"
        score = 80
    elif cur_dif < cur_dea and prev_dif >= dea.iloc[-2]:
        label = "死叉"
        score = 25
    elif cur_dif > cur_dea and cur_dif > 0:
        label = "多头运行"
        score = 70
    elif cur_dif < cur_dea and cur_dif < 0:
        label = "空头运行"
        score = 30
    elif cur_dif > cur_dea:
        label = "零轴下回升"
        score = 50
    else:
        label = "零轴上回调"
        score = 50
    return score, label


def _calc_resonance(df):
    """多周期趋势一致性 (日/周/月 简化版)"""
    close = df["Close"].values
    score = 50

    # 日线趋势 (当前 vs 20日前)
    if len(close) >= 20:
        short_trend = 1 if close[-1] > close[-20] else -1
        # 60日趋势
        if len(close) >= 60:
            mid_trend = 1 if close[-1] > close[-60] else -1
            # 120日趋势
            if len(close) >= 120:
                long_trend = 1 if close[-1] > close[-120] else -1

                if short_trend == mid_trend == long_trend == 1:
                    score = 90
                elif short_trend == mid_trend == long_trend == -1:
                    score = 15
                elif short_trend == mid_trend:
                    score = 65 if short_trend == 1 else 35
                else:
                    score = 50
            else:
                score = 70 if short_trend == mid_trend == 1 else 30 if short_trend == mid_trend == -1 else 50
        else:
            score = 75 if short_trend == 1 else 30
    return score


def _resonance_label(score):
    if score >= 80:
        return "多周期共振向上"
    elif score >= 60:
        return "短期向好"
    elif score >= 40:
        return "周期分歧"
    elif score >= 20:
        return "短期偏弱"
    else:
        return "多周期共振向下"
