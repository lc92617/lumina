from typing import Any, Dict

from backend.masters.base import MasterStrategy, StrategyContext


class LivermoreStrategy(MasterStrategy):
    key = "livermore"
    name = "杰西·利弗莫尔"
    layer = "trend"

    def get_data(self, context: StrategyContext) -> Dict[str, Any]:
        l1 = context.full_analysis["layer1"]
        return {
            "current_price_status": l1["current_price_status"],
            "key_resistance": l1["key_resistance"],
            "key_support": l1["key_support"],
            "volume_trend_alignment": l1["volume_trend_alignment"],
            "volume_ratio": l1["volume_ratio"],
            "metrics": l1.get("livermore_metrics", {}),
        }

    def calculate_indicators(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return data

    def generate_conclusion(self, indicators: Dict[str, Any]) -> Dict[str, Any]:
        status = indicators["current_price_status"]
        signal = "bull" if status == "突破" else ("bear" if status == "跌破" else "neutral")
        return {
            "signal": signal,
            "summary": f"价格状态为{status}，量价配合为{indicators['volume_trend_alignment']}。",
        }
