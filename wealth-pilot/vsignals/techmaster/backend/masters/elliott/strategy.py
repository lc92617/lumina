from typing import Any, Dict

from backend.masters.base import MasterStrategy, StrategyContext


class ElliottStrategy(MasterStrategy):
    key = "elliott"
    name = "拉尔夫·艾略特"
    layer = "structure"

    def get_data(self, context: StrategyContext) -> Dict[str, Any]:
        l2 = context.full_analysis["layer2"]
        return {
            "primary": l2["elliott_primary"],
            "alternative": l2["elliott_alternative"],
            "waves": l2.get("elliott_waves", []),
            "macro_waves": l2.get("elliott_macro_waves", []),
            "targets": l2.get("elliott_targets", {}),
            "c_targets": l2.get("elliott_c_targets", {}),
            "fib_key_levels": l2["fib_key_levels"],
        }

    def calculate_indicators(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return data

    def generate_conclusion(self, indicators: Dict[str, Any]) -> Dict[str, Any]:
        primary = indicators["primary"]
        signal = "bull" if "推动浪" in primary else "neutral"
        return {"signal": signal, "summary": primary}
