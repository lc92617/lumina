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


def query_industries_sw_level1() -> list[dict[str, str]]:
    """获取申万一级行业列表"""
    client = VSignalsClient()
    return client.get_sw_industry_level1_list()


def query_industries_sw_children(parent_code: str) -> list[dict[str, Any]]:
    """查询某个申万行业下的子行业（二级/三级）"""
    client = VSignalsClient()
    return client.get_sw_industry_children(parent_code)


def query_industries_sw_tree() -> list[dict[str, Any]]:
    """递归构建完整申万行业树（一级->二级->三级）"""
    client = VSignalsClient()
    return client.get_sw_industry_tree()


def query_industries_sw_flat() -> list[dict[str, Any]]:
    """获取所有申万行业扁平列表（含一/二/三级层级标记）"""
    client = VSignalsClient()
    return client.get_sw_industry_flat_list()


def query_industry_quote(keyword: str) -> dict[str, Any]:
    """查询申万行业指数行情（支持一/二/三级行业名称或代码）"""
    client = VSignalsClient()
    matched = client.resolve_industry(keyword)
    if not matched:
        raise ValueError(f"未找到匹配的申万行业: {keyword}")
    code = str(matched.get("code") or "")
    result = get_market_quote_data(client, code)
    result["matched_industry"] = matched
    return result


def query_exceed_expectation_list(
    page: int = 1,
    size: int = 15,
    sort_field: int = 0,
    sort: Optional[str] = None,
    sw_level1_codes: Optional[list[str]] = None,
    count: int = 1,
    position_code: Optional[str] = None,
    fetch_details: bool = True,
) -> dict[str, Any]:
    """查询业绩超预期列表（自动附带每条记录的详情）"""
    client = VSignalsClient()
    return client.get_exceed_expectation_list_with_details(
        page=page,
        size=size,
        sort_field=sort_field,
        sort=sort,
        sw_level1_codes=sw_level1_codes,
        count=count,
        position_code=position_code,
        fetch_details=fetch_details,
    )


def query_exceed_expectation_detail(stock_code: str) -> dict[str, Any]:
    """查询单只股票的业绩超预期详情"""
    client = VSignalsClient()
    return client.get_exceed_expectation_detail(stock_code)


def query_report_post_summary(
    summary_type: str = "institution_research",
    code: str = "",
    page: int = 1,
    size: int = 20,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict[str, Any]:
    """查询研究报告推送摘要列表（机构调研/超预期推送）。

    Args:
        summary_type: 报告类型，institution_research（机构调研）/ exceed_expectation（超预期）
        code: 证券代码，如 600000.SH
        page: 页码
        size: 每页数量
        start_date: 开始日期 YYYY-MM-DD，不传默认近一周
        end_date: 结束日期 YYYY-MM-DD，不传默认近一周
    """
    client = VSignalsClient()
    return client.get_report_post_summary(
        summary_type=summary_type,
        code=code,
        page=page,
        size=size,
        start_date=start_date,
        end_date=end_date,
    )


def query_base_interest_rate(
    start_date: str = "2020-01-01",
    end_date: Optional[str] = None,
) -> dict[str, Any]:
    """获取市场基础利率数据（交易所/银行间回购、中债、国债、同业存单等）。

    Args:
        start_date: 起始日期，格式 YYYY-MM-DD。
        end_date: 结束日期，格式 YYYY-MM-DD，不传默认与 start_date 相同。

    Returns:
        包含各类市场基础利率时间序列数据的字典。
    """
    client = VSignalsClient()
    return client.get_base_interest_rate(
        start_date=start_date,
        end_date=end_date or start_date,
    )