"""势能大师 — 威科夫理论
评估维度：量价关系、威科夫阶段、资金流向(OBV/MFI)、RSI动能
"""
import numpy as np
import pandas as pd


def analyze_momentum(df: pd.DataFrame) -> dict:
    if df.empty or len(df) < 30:
        return {"score": 50, "label": "数据不足", "detail": {}}

    close = df["Close"].values
    high = df["High"].values
    low = df["Low"].values
    volume = df["Volume"].values
    scores = {}

    # 1. 量价关系 (30%)
    vp_score, vp_label = _volume_price_relation(close, volume)
    scores["volume_price"] = {"score": vp_score, "label": vp_label}

    # 2. 威科夫阶段 (25%)
    wyckoff_score, wyckoff_label = _wyckoff_phase(high, low, close, volume)
    scores["wyckoff"] = {"score": wyckoff_score, "label": wyckoff_label}

    # 3. OBV 资金流向 (20%)
    obv_score, obv_label = _calc_obv(close, volume)
    scores["obv"] = {"score": obv_score, "label": obv_label}

    # 4. RSI 动能 (25%)
    rsi_score, rsi_label, rsi_val = _calc_rsi_state(close)
    scores["rsi"] = {"score": rsi_score, "label": rsi_label, "value": rsi_val}

    total = (
        vp_score * 0.30
        + wyckoff_score * 0.25
        + obv_score * 0.20
        + rsi_score * 0.25
    )

    return {
        "score": round(total, 1),
        "label": wyckoff_label,
        "detail": scores,
    }


def _volume_price_relation(close, volume, window=10):
    """量价关系分析"""
    n = len(close)
    if n < window * 2:
        return 50, "数据不足"

    # 最近两个窗口
    cur_close = close[-window:].mean()
    prev_close = close[-2*window:-window].mean()
    cur_vol = volume[-window:].mean()
    prev_vol = volume[-2*window:-window].mean()

    price_change = (cur_close - prev_close) / prev_close
    vol_change = (cur_vol - prev_vol) / (prev_vol + 1)

    if price_change > 0.01 and vol_change > 0.1:
        label = "📈 价涨量增(健康)"
        score = 80
    elif price_change > 0.01 and vol_change < -0.1:
        label = "⚠ 价涨量缩(背离)"
        score = 55
    elif price_change < -0.01 and vol_change > 0.1:
        label = "📉 价跌量增(抛压)"
        score = 30
    elif price_change < -0.01 and vol_change < -0.1:
        label = "🔻 价跌量缩(观望)"
        score = 45
    else:
        label = "➡️ 量价平稳"
        score = 60
    return score, label


def _wyckoff_phase(high, low, close, volume):
    """威科夫阶段识别 (简化版)"""
    n = len(close)
    if n < 40:
        return 50, "数据不足"

    # 趋势判断
    ma20 = pd.Series(close).rolling(20).mean().values
    cur = close[-1]
    trend_20 = "up" if cur > ma20[-1] else "down"
    trend_40 = "up" if cur > ma20[-20] else "down"

    # 量变化
    vol_10 = volume[-10:].mean()
    vol_20 = volume[-20:].mean()
    vol_up = vol_10 > vol_20 * 1.1

    # 波动率
    recent_range = (high[-10:].max() - low[-10:].min()) / close[-1]

    if trend_20 == "up" and trend_40 == "up" and vol_up:
        label = "📈 上涨推进"
        score = 78
    elif trend_20 == "up" and not vol_up:
        label = "📈 上涨减速"
        score = 65
    elif trend_20 == "down" and trend_40 == "down" and vol_up:
        label = "📉 下跌推进"
        score = 25
    elif trend_20 == "down" and not vol_up:
        label = "📉 下跌减速"
        score = 40
    elif recent_range < 0.03 and not vol_up:
        label = "📦 吸筹/派发区"
        score = 55 if trend_40 == "up" else 45
    else:
        label = "🔄 阶段转换"
        score = 50

    return score, label


def _calc_obv(close, volume):
    """OBV 能量潮"""
    n = len(close)
    if n < 20:
        return 50, "数据不足"

    obv = [0]
    for i in range(1, n):
        if close[i] > close[i-1]:
            obv.append(obv[-1] + volume[i])
        elif close[i] < close[i-1]:
            obv.append(obv[-1] - volume[i])
        else:
            obv.append(obv[-1])

    obv_arr = np.array(obv)
    obv_ma5 = pd.Series(obv_arr).rolling(5).mean().values
    obv_ma20 = pd.Series(obv_arr).rolling(20).mean().values

    # OBV 趋势
    if obv_ma5[-1] > obv_ma20[-1] and obv_arr[-1] > obv_arr[-5]:
        label = "📈 资金持续流入"
        score = 75
    elif obv_ma5[-1] < obv_ma20[-1] and obv_arr[-1] < obv_arr[-5]:
        label = "📉 资金持续流出"
        score = 30
    elif obv_ma5[-1] > obv_ma20[-1]:
        label = "💰 资金偏流入"
        score = 62
    else:
        label = "💸 资金偏流出"
        score = 42
    return score, label


def _calc_rsi_state(close, period=14):
    """RSI 动能分析"""
    n = len(close)
    if n < period + 5:
        return 50, "数据不足", 50

    delta = np.diff(close)
    gain = np.where(delta > 0, delta, 0)
    loss = np.where(delta < 0, -delta, 0)

    avg_gain = pd.Series(gain).rolling(period).mean().values
    avg_loss = pd.Series(loss).rolling(period).mean().values

    rs = avg_gain / (avg_loss + 1e-10)
    rsi = 100 - (100 / (1 + rs))

    rsi_cur = rsi[-1]
    rsi_prev = rsi[-5]

    # 背离检测
    close_5 = close[-5:].max()
    close_20 = close[-20:].max()

    if rsi_cur > 80:
        label = "🔥 严重超买"
        score = 20
    elif rsi_cur > 70:
        label = "⚠ 超买区域"
        score = 35
    elif rsi_cur < 20:
        label = "❄ 严重超卖"
        score = 85
    elif rsi_cur < 30:
        label = "💧 超卖区域"
        score = 70
    elif rsi_cur > 60 and rsi_cur > rsi_prev:
        label = "📈 动能增强"
        score = 65
    elif rsi_cur < 40 and rsi_cur < rsi_prev:
        label = "📉 动能减弱"
        score = 40
    else:
        label = "➡️ 动能中性"
        score = 52

    return score, label, round(rsi_cur, 1)
