from typing import Any, Dict

from backend.masters.base import MasterStrategy, StrategyContext


class DarvasStrategy(MasterStrategy):
    key = "darvas"
    name = "尼古拉斯·达瓦斯"
    layer = "structure"

    def get_data(self, context: StrategyContext) -> Dict[str, Any]:
        l2 = context.full_analysis["layer2"]
        return {
            "box": l2["darvas_box"],
            "position": l2["darvas_position"],
            "metrics": l2.get("darvas_metrics", {}),
        }

    def calculate_indicators(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return data

    def generate_conclusion(self, indicators: Dict[str, Any]) -> Dict[str, Any]:
        position = indicators["position"]
        metrics = indicators.get("metrics", {})
        signal = "bull" if position in ("向上突破", "强势突破") else ("bear" if position in ("向下突破", "向下跌破") else "neutral")
        extras = []
        if position in ("等待确认", "向上突破", "强势突破", "延伸过度") and metrics.get("breakout_pct") is not None:
            extras.append(f"突破幅度 {metrics['breakout_pct']}%")
        elif position in ("向下突破", "向下跌破") and metrics.get("breakdown_pct") is not None:
            extras.append(f"跌破幅度 {abs(metrics['breakdown_pct'])}%")
        if metrics.get("volume_ratio") is not None:
            if position in ("等待确认", "向上突破", "强势突破", "延伸过度"):
                volume_text = "放量确认" if metrics.get("volume_confirmed") else "量能待确认"
                extras.append(f"量比 {metrics['volume_ratio']}x（{volume_text}）")
            else:
                extras.append(f"量比 {metrics['volume_ratio']}x")
        if metrics.get("darvas_stop_loss") is not None:
            extras.append(f"移动止损 {metrics['darvas_stop_loss']}")
        detail = "，".join(extras)
        summary = f"达瓦斯箱体为{indicators['box']}，当前位置为{position}"
        if detail:
            summary += f"，{detail}"
        return {"signal": signal, "summary": f"{summary}。"}
