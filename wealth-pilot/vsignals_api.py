#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional, Union

try:
    from .vsignals_cli import _get_statement_payload, _resolve_code
    from .vsignals_client import (
        CYCLE_LABELS,
        VSignalsClient,
        get_chanlun_data,
        get_market_quote_data,
        get_market_history_data,
        get_multi_cycle_chanlun_data,
    )
except ImportError:
    from vsignals_cli import _get_statement_payload, _resolve_code
    from vsignals_client import (
        CYCLE_LABELS,
        VSignalsClient,
        get_chanlun_data,
        get_market_quote_data,
        get_market_history_data,
        get_multi_cycle_chanlun_data,
    )


def save_json(payload: Any, path: Union[str, Path]) -> Path:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path


def query_statement(
    keyword: str,
    statement: str,
    report_type: str = "年报",
    period: int = 5,
) -> dict[str, Any]:
    client = VSignalsClient()
    code, security = _resolve_code(client, keyword)
    payload = _get_statement_payload(
        client,
        code,
        statement,
        report_type=report_type,
        period=period,
    )
    return {"security": security, "statement": statement, **payload}


def resolve_security(keyword: str) -> dict[str, Any]:
    client = VSignalsClient()
    return client.resolve_security(keyword)


def query_market_quote(keyword: str) -> dict[str, Any]:
    client = VSignalsClient()
    return get_market_quote_data(client, keyword)


def query_market_history(
    keyword: str,
    cycle: str = "DayLine",
    date_range: str = "1Y",
) -> dict[str, Any]:
    client = VSignalsClient()
    return get_market_history_data(client, keyword, cycle=cycle, date_range=date_range)


def query_chanlun(
    keyword: str,
    cycle: str = "DayLine",
    date_range: str = "100Y",
) -> dict[str, Any]:
    client = VSignalsClient()
    return get_chanlun_data(client, keyword, cycle=cycle, date_range=date_range)


def query_multi_cycle_chanlun(
    keyword: str,
    cycles: tuple[str, ...] = tuple(CYCLE_LABELS),
    date_range: str = "100Y",
) -> dict[str, Any]:
    client = VSignalsClient()
    return get_multi_cycle_chanlun_data(client, keyword, cycles=cycles, date_range=date_range)


def query_research_reports(
    search_word: str = "",
    page: int = 1,
    size: int = 25,
    start_date: str = "2020-01-01",
    end_date: Optional[str] = None,
    groups: Optional[list[str]] = None,
    tags: Optional[list[str]] = None,
    group_ids: Optional[list[str]] = None,
) -> dict[str, Any]:
    client = VSignalsClient()
    return client.get_research_reports(
        search_word=search_word,
        page=page,
        size=size,
        start_date=start_date,
        end_date=end_date,
        groups=groups,
        tags=tags,
        group_ids=group_ids,
    )


def query_researchers(group_id: Optional[str] = None) -> dict[str, Any]:
    client = VSignalsClient()
    return client.get_researchers(group_id=group_id)


def list_macro_factors(keyword: str = "") -> dict[str, Any]:
    client = VSignalsClient()
    factors = client.list_macro_factors(keyword)
    return {
        "keyword": keyword,
        "total": len(factors),
        "factors": factors,
    }


def query_macro_factor(factor_id: str) -> dict[str, Any]:
    client = VSignalsClient()
    return client.query_macro_factor(factor_id)


def query_macro_indicator(keyword: str) -> dict[str, Any]:
    client = VSignalsClient()
    return client.query_macro_indicator(keyword)


def query_stock_roll_list(date_range: str = "6M") -> dict[str, Any]:
    client = VSignalsClient()
    return client.get_stock_roll_list(date_range=date_range)


def query_stock_roll_holdings(
    list_id: str,
    page: int = 1,
    size: int = 20,
) -> dict[str, Any]:
    client = VSignalsClient()
    return client.get_stock_roll_holdings(list_id, page=page, size=size)


def query_stock_roll_backtest(list_id: str, date_range: str = "6M") -> dict[str, Any]:
    client = VSignalsClient()
    return client.get_stock_roll_backtest(list_id, date_range=date_range)


def query_stock_roll_detail(
    list_id: str,
    date_range: str = "6M",
    page: int = 1,
    size: int = 20,
) -> dict[str, Any]:
    client = VSignalsClient()
    return client.get_stock_roll_detail(list_id, date_range=date_range, page=page, size=size)


def query_company_public_opinion_events(
    code: str,
    keyword: str = "",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """查询上市公司舆情/异常事件列表"""
    client = VSignalsClient()
    return client.get_company_public_opinion_events(
        code=code,
        keyword=keyword,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size,
    )