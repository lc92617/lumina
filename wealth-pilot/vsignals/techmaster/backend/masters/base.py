from dataclasses import dataclass
from typing import Any, Dict, Optional

import pandas as pd


@dataclass(frozen=True)
class StrategyContext:
    """Shared context passed into every master strategy."""

    stock_df: pd.DataFrame
    sector_df: Optional[pd.DataFrame]
    full_analysis: Dict[str, Any]
    verdict: Optional[Dict[str, Any]] = None


class MasterStrategy:
    """Base contract for independent master strategy modules."""

    key: str = ""
    name: str = ""
    layer: str = ""

    def get_data(self, context: StrategyContext) -> Dict[str, Any]:
        raise NotImplementedError

    def calculate_indicators(self, data: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError

    def generate_conclusion(self, indicators: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError

    def analyze(self, context: StrategyContext) -> Dict[str, Any]:
        data = self.get_data(context)
        indicators = self.calculate_indicators(data)
        conclusion = self.generate_conclusion(indicators)
        return {
            "key": self.key,
            "name": self.name,
            "layer": self.layer,
            "data": data,
            "indicators": indicators,
            "conclusion": conclusion,
        }

