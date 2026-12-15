from typing import Any, Dict

from backend.masters.base import MasterStrategy, StrategyContext


class BollingerStrategy(MasterStrategy):
    key = "bollinger"
    name = "约翰·布林格"
    layer = "momentum"

    def get_data(self, context: StrategyContext) -> Dict[str, Any]:
        l3 = context.full_analysis["layer3"]
        return {
            "bandwidth": l3["bollinger_bandwidth"],
            "relative_position": l3["bollinger_percent_b"],
            "pattern": l3["bollinger_pattern"],
            "mfi": l3["mfi_value"],
            "metrics": l3.get("bollinger_metrics", {}),
        }

    def calculate_indicators(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return data

    def generate_conclusion(self, indicators: Dict[str, Any]) -> Dict[str, Any]:
        pattern = indicators["pattern"]
        position = indicators["relative_position"]
        if "M 顶" in pattern:
            signal = "bear"
            summary = f"布林相对位置为{position}，但出现{pattern}，强势中存在追高风险。"
        elif "W 底" in pattern:
            signal = "bull"
            summary = f"布林相对位置为{position}，出现{pattern}，下跌动能衰减。"
        else:
            signal = "bull" if "上轨" in position else ("bear" if "下轨" in position else "neutral")
            summary = f"布林相对位置为{position}，带宽为{indicators['bandwidth']}。"
        return {"signal": signal, "summary": summary}
