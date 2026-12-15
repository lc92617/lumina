from typing import Any, Dict

from backend.masters.base import MasterStrategy, StrategyContext


class WilderStrategy(MasterStrategy):
    key = "wilder"
    name = "韦尔斯·怀尔德"
    layer = "momentum"

    def get_data(self, context: StrategyContext) -> Dict[str, Any]:
        l3 = context.full_analysis["layer3"]
        return {
            "rsi_value": l3["rsi_value"],
            "rsi_signal": l3["rsi_signal"],
            "adx_value": l3["adx_value"],
            "adx_state": l3["adx_state"],
            "atr_value": l3["atr_value"],
            "atr_state": l3["atr_state"],
            "metrics": l3.get("wilder_metrics", {}),
        }

    def calculate_indicators(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return data

    def generate_conclusion(self, indicators: Dict[str, Any]) -> Dict[str, Any]:
        rsi_signal = indicators["rsi_signal"]
        signal = "bull" if "超卖" in rsi_signal or "底部" in rsi_signal else ("bear" if "超买" in rsi_signal or "顶部" in rsi_signal else "neutral")
        return {
            "signal": signal,
            "summary": f"RSI 为{indicators['rsi_value']}（{rsi_signal}），ADX 显示{indicators['adx_state']}。",
        }
