# -*- coding: utf-8 -*-
from __future__ import annotations

"""行情查询聚合模块 —— 行情快照、历史走势、缠论分析的一站式查询，封装 VSignalsClient 调用链。"""

from typing import Any, Optional, TYPE_CHECKING
if TYPE_CHECKING:
    from .__init__ import VSignalsClient
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
import ssl
from ._chanlun import _build_quote_from_history, _build_security_meta, get_cycle_label, parse_chanlun_payload, _build_cycle_interpretation, _overall_bias, build_multi_cycle_interpretation
from ._base import CYCLE_LABELS, DEFAULT_UPDATE_CHECK_TIMEOUT, BASE_URL

def get_market_quote_data(
    client: VSignalsClient,
    keyword: str,
) -> dict[str, Any]:
    security = client.resolve_security(keyword)
    security_meta = _build_security_meta(security, keyword)
    security_type = int(security.get("type") or 0)

    if security_type == 11:
        payload = client.get_stock_marketdata(str(security_meta["code"]))
        marketdata = payload.get("data") if isinstance(payload, dict) else None
        return {
            "security": security_meta,
            "quote_source": "stock_marketdata",
            "available": isinstance(marketdata, dict),
            "quote": marketdata if isinstance(marketdata, dict) else None,
            "raw_marketdata": payload,
        }

    history = get_market_history_data(client, str(security_meta["code"]), cycle="DayLine", date_range="1M")
    records = history.get("history", {}).get("records") if isinstance(history, dict) else None
    quote = _build_quote_from_history(records if isinstance(records, list) else [])
    available = quote is not None
    reason = None
    if not available and security_type == 32:
        reason = "VSignals 当前未返回 ETF 行情快照或缠论历史数据"
    elif not available:
        reason = "VSignals 当前未返回可用行情数据"
    return {
        "security": security_meta,
        "quote_source": "series_entanglement_latest_bar",
        "available": available,
        "quote": quote,
        "reason": reason,
        "history_summary": history.get("history", {}).get("summary") if isinstance(history, dict) else None,
    }



def get_market_history_data(
    client: VSignalsClient,
    keyword: str,
    *,
    cycle: str = "DayLine",
    date_range: str = "100Y",
    overlay_scores: Optional[list[Any]] = None,
) -> dict[str, Any]:
    security = client.resolve_security(keyword)
    payload = client.get_security_price_history(
        str(security.get("code") or keyword),
        cycle=cycle,
        date_range=date_range,
        overlay_scores=overlay_scores,
    )
    parsed = parse_chanlun_payload(payload)
    return {
        "security": _build_security_meta(security, keyword),
        "cycle": cycle,
        "cycle_label": get_cycle_label(cycle),
        "date_range": date_range,
        "history": {
            "notes": parsed["notes"],
            "columns": parsed["columns"],
            "records": parsed["records"],
            "summary": {
                "latest_record": parsed["summary"]["latest_record"],
                "counts": {
                    "records": parsed["summary"]["counts"]["records"],
                },
            },
        },
    }



def get_chanlun_data(
    client: VSignalsClient,
    keyword: str,
    *,
    cycle: str = "DayLine",
    date_range: str = "100Y",
    overlay_scores: Optional[list[Any]] = None,
) -> dict[str, Any]:
    security = client.resolve_security(keyword)
    payload = client.get_security_price_history(
        str(security.get("code") or keyword),
        cycle=cycle,
        date_range=date_range,
        overlay_scores=overlay_scores,
    )
    chanlun = parse_chanlun_payload(payload)
    return {
        "security": _build_security_meta(security, keyword),
        "cycle": cycle,
        "cycle_label": get_cycle_label(cycle),
        "date_range": date_range,
        "chanlun": chanlun,
        "interpretation": {
            "cycles": {
                cycle: _build_cycle_interpretation(cycle, chanlun),
            },
            "overall": _overall_bias({cycle: _build_cycle_interpretation(cycle, chanlun)}),
            "disclaimer": "该解读仅基于 VSignals 返回的缠论结构与价格数据做中性技术分析，不构成收益承诺或确定性交易建议。",
        },
    }



def get_multi_cycle_chanlun_data(
    client: VSignalsClient,
    keyword: str,
    *,
    cycles: tuple[str, ...] = ("DayLine", "WeekLine", "MonthLine"),
    date_range: str = "100Y",
    overlay_scores: Optional[list[Any]] = None,
) -> dict[str, Any]:
    security = client.resolve_security(keyword)
    code = str(security.get("code") or keyword)
    result = {
        "security": _build_security_meta(security, keyword),
        "date_range": date_range,
        "cycle_labels": dict(CYCLE_LABELS),
        "cycles": {},
    }
    for cycle in cycles:
        payload = client.get_security_price_history(
            code,
            cycle=cycle,
            date_range=date_range,
            overlay_scores=overlay_scores,
        )
        result["cycles"][cycle] = parse_chanlun_payload(payload)
    result["interpretation"] = build_multi_cycle_interpretation(result["cycles"])
    return result
