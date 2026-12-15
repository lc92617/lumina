from typing import Any, Dict, List

from backend.masters.base import StrategyContext
from backend.masters.bollinger.strategy import BollingerStrategy
from backend.masters.darvas.strategy import DarvasStrategy
from backend.masters.dow.strategy import DowStrategy
from backend.masters.elliott.strategy import ElliottStrategy
from backend.masters.livermore.strategy import LivermoreStrategy
from backend.masters.schwartz.strategy import SchwartzStrategy
from backend.masters.weinstein.strategy import WeinsteinStrategy
from backend.masters.wilder.strategy import WilderStrategy
from backend.masters.wyckoff.strategy import WyckoffStrategy


MASTER_STRATEGIES = [
    DowStrategy(),
    LivermoreStrategy(),
    WeinsteinStrategy(),
    WyckoffStrategy(),
    DarvasStrategy(),
    ElliottStrategy(),
    BollingerStrategy(),
    WilderStrategy(),
    SchwartzStrategy(),
]


def run_master_strategy_views(context: StrategyContext) -> Dict[str, Any]:
    """Run each independent master strategy and return page-friendly views."""
    views: List[Dict[str, Any]] = []
    for strategy in MASTER_STRATEGIES:
        views.append(strategy.analyze(context))
    return {view["key"]: view for view in views}

