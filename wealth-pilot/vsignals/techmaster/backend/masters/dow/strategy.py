from typing import Any, Dict

from backend.masters.base import MasterStrategy, StrategyContext


class DowStrategy(MasterStrategy):
    key = "dow"
    name = "查尔斯·道"
    layer = "trend"

    def get_data(self, context: StrategyContext) -> Dict[str, Any]:
        l1 = context.full_analysis["layer1"]
        return {
            "trend_direction": l1["trend_direction"],
            "trend_strength": l1["trend_strength"],
            "metrics": l1.get("dow_metrics", {}),
            "dow_swings": l1.get("dow_swings", []),
        }

    def calculate_indicators(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return data

    def generate_conclusion(self, indicators: Dict[str, Any]) -> Dict[str, Any]:
        direction = indicators["trend_direction"]
        signal = "bull" if direction == "上涨" else ("bear" if direction == "下跌" else "neutral")
        metrics = indicators.get("metrics", {})
        high_structure = metrics.get("high_structure", "高点结构不足")
        low_structure = metrics.get("low_structure", "低点结构不足")
        structure_status = metrics.get("structure_status", "结构状态不足")
        return {
            "signal": signal,
            "summary": f"道氏结构为{high_structure}/{low_structure}，{structure_status}，判定为{direction}，趋势强度为{indicators['trend_strength']}。",
        }
