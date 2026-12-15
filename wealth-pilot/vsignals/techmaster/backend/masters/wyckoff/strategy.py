from typing import Any, Dict

from backend.masters.base import MasterStrategy, StrategyContext


class WyckoffStrategy(MasterStrategy):
    key = "wyckoff"
    name = "理查德·威科夫"
    layer = "structure"

    def get_data(self, context: StrategyContext) -> Dict[str, Any]:
        l2 = context.full_analysis["layer2"]
        return {
            "phase": l2["wyckoff_phase"],
            "event": l2["wyckoff_key_event"],
            "effort": l2.get("wyckoff_effort", "--"),
            "tr": l2.get("wyckoff_tr", {}),
            "events": l2.get("wyckoff_events", []),
            "waves": l2.get("wyckoff_waves", []),
        }

    def calculate_indicators(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return data

    def generate_conclusion(self, indicators: Dict[str, Any]) -> Dict[str, Any]:
        phase = indicators["phase"]
        signal = "bull" if "吸筹" in phase or "上涨" in phase else ("bear" if "派发" in phase or "下跌" in phase else "neutral")
        return {"signal": signal, "summary": f"威科夫结构为{phase}，事件为{indicators['event']}。"}
