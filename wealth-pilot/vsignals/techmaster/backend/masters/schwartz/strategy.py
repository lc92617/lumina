from typing import Any, Dict

from backend.masters.base import MasterStrategy, StrategyContext


class SchwartzStrategy(MasterStrategy):
    key = "schwartz"
    name = "马丁·舒华兹"
    layer = "momentum"

    def get_data(self, context: StrategyContext) -> Dict[str, Any]:
        l3 = context.full_analysis["layer3"]
        return {
            "ema10_position": l3["ema10_position"],
            "ema10_direction": l3["ema10_direction"],
            "metrics": l3.get("schwartz_metrics", {}),
        }

    def calculate_indicators(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return data

    def generate_conclusion(self, indicators: Dict[str, Any]) -> Dict[str, Any]:
        position = indicators["ema10_position"]
        signal = "bull" if "上方" in position else ("bear" if "下方" in position else "neutral")
        return {
            "signal": signal,
            "summary": f"10 日 EMA 位置为{position}，均线方向{indicators['ema10_direction']}。",
        }
