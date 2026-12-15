from typing import Any, Dict

from backend.masters.base import MasterStrategy, StrategyContext


class WeinsteinStrategy(MasterStrategy):
    key = "weinstein"
    name = "斯坦·温斯坦"
    layer = "trend"

    def get_data(self, context: StrategyContext) -> Dict[str, Any]:
        l1 = context.full_analysis["layer1"]
        return {
            "stage": l1["stage"],
            "stage_num": l1["stage_num"],
            "metrics": l1.get("weinstein_metrics", {}),
        }

    def calculate_indicators(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return data

    def generate_conclusion(self, indicators: Dict[str, Any]) -> Dict[str, Any]:
        stage_num = indicators["stage_num"]
        signal = "bull" if stage_num == 2 else ("bear" if stage_num >= 3.5 else "neutral")
        return {"signal": signal, "summary": f"温斯坦阶段为{indicators['stage']}。"}
