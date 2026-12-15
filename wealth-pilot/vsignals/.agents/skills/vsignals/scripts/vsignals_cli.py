#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from typing import Any, Optional, Union

try:
    from .vsignals_client import (
        CREDENTIALS_PATH,
        SESSION_PATH,
        APIKEY_PATH,
        CYCLE_LABELS,
        STOCK_ROLL_DATE_RANGES,
        VSignalsClient,
        get_chanlun_data,
        get_market_quote_data,
        get_market_history_data,
        get_multi_cycle_chanlun_data,
    )
except ImportError:
    from vsignals_client import (
        CREDENTIALS_PATH,
        SESSION_PATH,
        APIKEY_PATH,
        CYCLE_LABELS,
        STOCK_ROLL_DATE_RANGES,
        VSignalsClient,
        get_chanlun_data,
        get_market_quote_data,
        get_market_history_data,
        get_multi_cycle_chanlun_data,
    )

REPORT_TYPE_TO_DURATION = {
    "年报": 7,
    "三季报": 6,
    "中报": 5,
    "半年报": 5,
    "一季报": 1,
}

QUARTERLY_REPORT_TYPES = ("一季报", "中报", "三季报", "年报")
STATEMENT_REPORT_TYPE_ALIASES = {
    "年频": "年报",
    "年度": "年报",
    "年报": "年报",
    "q1": "一季报",
    "一季报": "一季报",
    "季报一季": "一季报",
    "q2": "中报",
    "中报": "中报",
    "半年报": "中报",
    "半年度": "中报",
    "q3": "三季报",
    "三季报": "三季报",
    "q4": "年报",
    "quarterly": "季频",
    "季度": "季频",
    "季频": "季频",
}


def _print(payload: Any) -> None:
    try:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    except UnicodeEncodeError:
        print(json.dumps(payload, ensure_ascii=True, indent=2))


def _print_chanlun_summary(payload: dict[str, Any]) -> None:
    security = payload.get("security") if isinstance(payload, dict) else None
    interpretation = payload.get("interpretation") if isinstance(payload, dict) else None
    if not isinstance(security, dict) or not isinstance(interpretation, dict):
        _print(payload)
        return

    header = f"{security.get('name') or ''} {security.get('code') or ''}".strip()
    print(header)

    overall = interpretation.get("overall")
    if isinstance(overall, dict):
        print(f"综合判断：{overall.get('bias') or ''}；{overall.get('alignment') or ''}")
        key_observation = str(overall.get("key_observation") or "").strip()
        if key_observation:
            print(f"核心观察：{key_observation}")

    cycles = interpretation.get("cycles")
    ordered_cycles = ["DayLine", "WeekLine", "MonthLine"]
    if isinstance(cycles, dict):
        for cycle in ordered_cycles:
            item = cycles.get(cycle)
            if not isinstance(item, dict):
                continue
            print("")
            print(f"{item.get('cycle_label') or cycle}：{item.get('trend_state') or ''}")
            latest_signal = item.get("latest_signal")
            if isinstance(latest_signal, dict):
                signal_label = latest_signal.get("signal_type_label") or latest_signal.get("signal_label") or "买卖点"
                print(f"最近信号：{latest_signal.get('date') or ''} {signal_label}")
            center_position = item.get("center_position")
            if isinstance(center_position, dict):
                status_label = str(center_position.get("status_label") or "").strip()
                if status_label:
                    print(f"中枢位置：{status_label}")
            narrative = str(item.get("narrative") or "").strip()
            if narrative:
                print(f"解读：{narrative}")

    disclaimer = str(interpretation.get("disclaimer") or "").strip()
    if disclaimer:
        print("")
        print(f"提示：{disclaimer}")


def _resolve_code(client: VSignalsClient, keyword: str) -> tuple[str, dict[str, Any]]:
    security = client.resolve_security(keyword)
    return str(security.get("code") or keyword), security


def _normalize_statement_report_type(report_type: str) -> str:
    normalized = STATEMENT_REPORT_TYPE_ALIASES.get(report_type.strip().lower())
    if not normalized:
        raise ValueError(f"unsupported report type: {report_type}")
    return normalized


def _to_number(value: Any) -> Optional[Union[float, int]]:
    if isinstance(value, (int, float)):
        return value
    return None


def _subtract_numbers(left: Any, right: Any) -> Optional[Union[float, int]]:
    left_num = _to_number(left)
    right_num = _to_number(right)
    if left_num is None or right_num is None:
        return None
    result = left_num - right_num
    if isinstance(left_num, int) and isinstance(right_num, int):
        return int(result)
    return result


def _collect_statement_rows(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    collected: dict[str, dict[str, Any]] = {}

    def visit(items: list[dict[str, Any]]) -> None:
        for item in items:
            raw = item.get("raw")
            if not isinstance(raw, dict):
                continue
            style = raw.get("fdmtItemStyle")
            if isinstance(style, dict):
                column_name = str(style.get("columnName") or "").strip()
                if column_name:
                    collected[column_name] = {
                        "column_name": column_name,
                        "name": str(style.get("name") or style.get("displayName") or ""),
                        "display_name": str(style.get("displayName") or style.get("name") or ""),
                        "unit": str(style.get("unit") or ""),
                        "values": list(raw.get("data") or []),
                    }
            child_items = raw.get("child")
            if isinstance(child_items, list):
                visit(child_items)

    visit(rows)
    return collected


def _extract_statement_snapshot(payload: dict[str, Any]) -> dict[str, Any]:
    data = payload.get("data")
    if not isinstance(data, dict):
        return {"titles": [], "rows": {}}
    title_bar = data.get("titleBar")
    data_row = data.get("dataRow")
    titles = title_bar if isinstance(title_bar, list) else []
    rows = data_row if isinstance(data_row, list) else []
    return {
        "titles": titles,
        "rows": _collect_statement_rows(rows),
    }


def _build_quarterly_view(statement: str, quarterly_data: list[dict[str, Any]]) -> dict[str, Any]:
    snapshots = {
        item["report_type"]: _extract_statement_snapshot(item["data"])
        for item in quarterly_data
        if isinstance(item, dict) and isinstance(item.get("data"), dict)
    }
    q1_titles = snapshots.get("一季报", {}).get("titles", [])
    h1_titles = snapshots.get("中报", {}).get("titles", [])
    q3_titles = snapshots.get("三季报", {}).get("titles", [])
    fy_titles = snapshots.get("年报", {}).get("titles", [])

    def build_year_map(titles: list[dict[str, Any]], label_builder: str) -> dict[int, dict[str, Any]]:
        year_map: dict[int, dict[str, Any]] = {}
        for index, title in enumerate(titles):
            if not isinstance(title, dict):
                continue
            year = title.get("year")
            if isinstance(year, int):
                year_map[year] = {
                    "index": index,
                    "label": label_builder.format(year=year),
                }
        return year_map

    q1_map = build_year_map(q1_titles, "{year}Q1")
    h1_map = build_year_map(h1_titles, "{year}Q2")
    q3_map = build_year_map(q3_titles, "{year}Q3")
    fy_map = build_year_map(fy_titles, "{year}Q4")

    # 修复：放宽年份筛选条件，允许部分季度为 None
    # 原逻辑：要求 4 个季度报告都齐全（交集），导致 2026 年只有 Q1 时被排除
    # 新逻辑：只要 Q1 或 Q4 有一个存在即可（Q1 和 Q4 是强制披露的）
    years = sorted(set(q1_map) | set(fy_map))  # 使用并集，至少要有 Q1 或 Q4
    
    quarter_titles = []
    for year in years:
        # 安全获取每个季度的 displayName，如果不存在则为 None
        q1_label = q1_map.get(year, {}).get("label") if year in q1_map else None
        h1_label = h1_map.get(year, {}).get("label") if year in h1_map else None
        q3_label = q3_map.get(year, {}).get("label") if year in q3_map else None
        fy_label = fy_map.get(year, {}).get("label") if year in fy_map else None
        
        quarter_titles.extend(
            [
                {"year": year, "quarter": "Q1", "displayName": q1_label},
                {"year": year, "quarter": "Q2", "displayName": h1_label},
                {"year": year, "quarter": "Q3", "displayName": q3_label},
                {"year": year, "quarter": "Q4", "displayName": fy_label},
            ]
        )

    row_keys: set[str] = set()
    for report_type in QUARTERLY_REPORT_TYPES:
        row_keys.update(snapshots.get(report_type, {}).get("rows", {}).keys())

    flow_statement = statement in {"income", "cashflow"}
    rows = []
    for column_name in sorted(row_keys):
        row_meta = None
        for report_type in QUARTERLY_REPORT_TYPES:
            row_meta = snapshots.get(report_type, {}).get("rows", {}).get(column_name)
            if row_meta:
                break
        if not row_meta:
            continue
        
        # 修复：安全获取每个季度的 index，如果年份不在 map 中则为 None
        quarter_values: list[Optional[Union[float, int]]] = []
        for year in years:
            q1_idx = q1_map[year]["index"] if year in q1_map else None
            h1_idx = h1_map[year]["index"] if year in h1_map else None
            q3_idx = q3_map[year]["index"] if year in q3_map else None
            fy_idx = fy_map[year]["index"] if year in fy_map else None
            
            # 安全获取每个季度的值
            q1_value = None
            if q1_idx is not None and snapshots.get("一季报", {}).get("rows", {}).get(column_name):
                values = snapshots["一季报"]["rows"][column_name].get("values", [])
                if q1_idx < len(values):
                    q1_value = values[q1_idx]
            
            h1_value = None
            if h1_idx is not None and snapshots.get("中报", {}).get("rows", {}).get(column_name):
                values = snapshots["中报"]["rows"][column_name].get("values", [])
                if h1_idx < len(values):
                    h1_value = values[h1_idx]
            
            q3_value = None
            if q3_idx is not None and snapshots.get("三季报", {}).get("rows", {}).get(column_name):
                values = snapshots["三季报"]["rows"][column_name].get("values", [])
                if q3_idx < len(values):
                    q3_value = values[q3_idx]
            
            fy_value = None
            if fy_idx is not None and snapshots.get("年报", {}).get("rows", {}).get(column_name):
                values = snapshots["年报"]["rows"][column_name].get("values", [])
                if fy_idx < len(values):
                    fy_value = values[fy_idx]
            
            if flow_statement:
                quarter_values.extend(
                    [
                        _to_number(q1_value),
                        _subtract_numbers(h1_value, q1_value),
                        _subtract_numbers(q3_value, h1_value),
                        _subtract_numbers(fy_value, q3_value),
                    ]
                )
            else:
                quarter_values.extend(
                    [
                        _to_number(q1_value),
                        _to_number(h1_value),
                        _to_number(q3_value),
                        _to_number(fy_value),
                    ]
                )
        rows.append(
            {
                "column_name": row_meta["column_name"],
                "name": row_meta["name"],
                "display_name": row_meta["display_name"],
                "unit": row_meta["unit"],
                "values": quarter_values,
            }
        )

    records = []
    for row in rows:
        values_by_period: dict[str, Optional[Union[float, int]]] = {}
        for index, title in enumerate(quarter_titles):
            if not isinstance(title, dict):
                continue
            label = str(title.get("displayName") or "")
            values = row.get("values")
            value = values[index] if isinstance(values, list) and index < len(values) else None
            values_by_period[label] = value
        records.append(
            {
                "column_name": row["column_name"],
                "name": row["name"],
                "display_name": row["display_name"],
                "unit": row["unit"],
                "values_by_period": values_by_period,
            }
        )

    return {
        "basis": "single_quarter" if flow_statement else "period_end_snapshot",
        "titles": quarter_titles,
        "rows": rows,
        "records": records,
    }


def _get_statement_payload(
    client: VSignalsClient,
    secu_code: str,
    statement: str,
    report_type: str,
    period: int,
) -> dict[str, Any]:
    normalized_report_type = _normalize_statement_report_type(report_type)
    if normalized_report_type == "季频":
        quarterly_data: list[dict[str, Any]] = []
        for quarter_type in QUARTERLY_REPORT_TYPES:
            quarterly_data.append(
                {
                    "report_type": quarter_type,
                    "data": client.get_statement(
                        secu_code,
                        statement,
                        period=period,
                        report_duration_query=REPORT_TYPE_TO_DURATION[quarter_type],
                    ),
                }
            )
        return {
            "mode": "quarterly",
            "report_type": "季频",
            "series": quarterly_data,
            **(lambda view: {
                "quarterly_view": view,
                "quarterly_periods": view["titles"],
                "quarterly_records": view["records"],
            })(_build_quarterly_view(statement, quarterly_data)),
        }
    return {
        "mode": "single",
        "report_type": normalized_report_type,
        "data": client.get_statement(
            secu_code,
            statement,
            period=period,
            report_duration_query=REPORT_TYPE_TO_DURATION[normalized_report_type],
        ),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="VSignals investor skill CLI")
    parser.add_argument("--output-file", help="write JSON output to file instead of stdout")
    subparsers = parser.add_subparsers(dest="domain", required=True)

    auth = subparsers.add_parser("auth")
    auth_sub = auth.add_subparsers(dest="action", required=True)
    login = auth_sub.add_parser("login")
    login.add_argument("--account")
    login.add_argument("--password")
    login.add_argument("--api-key", help="VSignals API Key（PAT），优先于用户名密码认证")
    auth_sub.add_parser("status")
    auth_sub.add_parser("logout")

    # API Key 子命令
    apikey = auth_sub.add_parser("apikey", help="API Key 管理")
    apikey_sub = apikey.add_subparsers(dest="subaction", required=True)
    apikey_set = apikey_sub.add_parser("set", help="设置 API Key")
    apikey_set.add_argument("--key", required=True, help="API Key 值")
    apikey_sub.add_parser("status", help="查看 API Key 状态")
    apikey_sub.add_parser("clear", help="清除已保存的 API Key")

    security = subparsers.add_parser("security")
    security_sub = security.add_subparsers(dest="action", required=True)
    resolve = security_sub.add_parser("resolve")
    resolve.add_argument("--keyword", required=True)

    market = subparsers.add_parser("market")
    market_sub = market.add_subparsers(dest="action", required=True)
    quote = market_sub.add_parser("quote")
    quote.add_argument("--keyword", required=True)
    history = market_sub.add_parser("history")
    history.add_argument("--keyword", required=True)
    history.add_argument("--cycle", default="DayLine", choices=list(CYCLE_LABELS))
    history.add_argument("--date-range", default="1Y")

    industry = subparsers.add_parser("industry")
    industry_sub = industry.add_subparsers(dest="action", required=True)
    security_industry = industry_sub.add_parser("security")
    security_industry.add_argument("--keyword", required=True)
    industry_sub.add_parser("sw-level1")
    sw_children = industry_sub.add_parser("sw-children")
    sw_children.add_argument("--code", required=True, help="父行业代码，如 801030.SI")
    industry_sub.add_parser("sw-tree", help="递归构建完整申万行业树（一级→二级→三级）")
    industry_sub.add_parser("sw-flat", help="获取所有申万行业扁平列表（含一/二/三级层级标记）")
    industry_quote = industry_sub.add_parser("quote")
    industry_quote.add_argument("--keyword", required=True, help="行业名称或代码（支持一/二/三级）")

    finance = subparsers.add_parser("finance")
    finance_sub = finance.add_subparsers(dest="action", required=True)
    statement = finance_sub.add_parser("statement")
    statement.add_argument("--keyword", required=True)
    statement.add_argument("--statement", choices=["balance", "income", "cashflow"], required=True)
    statement.add_argument(
        "--report-type",
        default="年报",
        choices=["年报", "年频", "一季报", "中报", "半年报", "三季报", "季频", "季度"],
    )
    statement.add_argument("--period", type=int, default=5)
    reports = finance_sub.add_parser("reports")
    reports.add_argument("--keyword", required=True)
    reports.add_argument("--report-type", action="append", choices=["年报", "半年报", "季报"])
    reports.add_argument("--start-date")
    reports.add_argument("--end-date")
    reports.add_argument("--page", type=int, default=1)
    reports.add_argument("--page-size", type=int, default=25)
    reports.add_argument("--limit", type=int, default=0)
    risk_scan = finance_sub.add_parser("risk-scan")
    risk_scan.add_argument("--keyword", required=True)

    exceed = subparsers.add_parser("exceed")
    exceed_sub = exceed.add_subparsers(dest="action", required=True)
    list_parser = exceed_sub.add_parser("list")
    list_parser.add_argument("--page", type=int, default=1)
    list_parser.add_argument("--size", type=int, default=15)
    list_parser.add_argument("--sort-field", type=int, default=0)
    list_parser.add_argument("--sort", choices=["asc", "desc"])
    list_parser.add_argument("--sw-level1", action="append", default=[])
    list_parser.add_argument("--count", type=int, default=1)
    list_parser.add_argument("--position-code")
    list_parser.add_argument("--no-detail", action="store_true", help="不自动为每条记录获取详情")
    detail_parser = exceed_sub.add_parser("detail")
    detail_parser.add_argument("--stock-code", required=True, help="股票代码，如 002475.SZ")

    macro = subparsers.add_parser("macro")
    macro_sub = macro.add_subparsers(dest="action", required=True)
    macro_list = macro_sub.add_parser("list")
    macro_list.add_argument("--keyword", default="")
    macro_data = macro_sub.add_parser("data")
    macro_data.add_argument("--id")
    macro_data.add_argument("--keyword")

    stock_roll = subparsers.add_parser("stock-roll")
    stock_roll_sub = stock_roll.add_subparsers(dest="action", required=True)
    roll_list = stock_roll_sub.add_parser("list")
    roll_list.add_argument("--date-range", default="6M", choices=list(STOCK_ROLL_DATE_RANGES))
    roll_list.add_argument("--sort", type=int)
    roll_list.add_argument("--sort-field", default="")
    roll_holdings = stock_roll_sub.add_parser("holdings")
    roll_holdings.add_argument("--list-id", required=True)
    roll_holdings.add_argument("--page", type=int, default=1)
    roll_holdings.add_argument("--size", type=int, default=20)
    roll_holdings.add_argument("--sort", type=int)
    roll_holdings.add_argument("--sort-field", default="")
    roll_holdings.add_argument("--category", type=int, default=0)
    roll_backtest = stock_roll_sub.add_parser("backtest")
    roll_backtest.add_argument("--list-id", required=True)
    roll_backtest.add_argument("--date-range", default="6M", choices=list(STOCK_ROLL_DATE_RANGES))
    roll_detail = stock_roll_sub.add_parser("detail")
    roll_detail.add_argument("--list-id", required=True)
    roll_detail.add_argument("--date-range", default="6M", choices=list(STOCK_ROLL_DATE_RANGES))
    roll_detail.add_argument("--page", type=int, default=1)
    roll_detail.add_argument("--size", type=int, default=20)

    research = subparsers.add_parser("research")
    research_sub = research.add_subparsers(dest="action", required=True)
    research_reports = research_sub.add_parser("reports")
    research_reports.add_argument("--search-word", default="")
    research_reports.add_argument("--page", type=int, default=1)
    research_reports.add_argument("--size", type=int, default=25)
    research_reports.add_argument("--start-date", default="2020-01-01")
    research_reports.add_argument("--end-date")
    research_reports.add_argument("--group", action="append", default=[])
    research_reports.add_argument("--tag", action="append", default=[])
    research_reports.add_argument("--group-id", action="append", default=[])

    chanlun = subparsers.add_parser("chanlun")
    chanlun_sub = chanlun.add_subparsers(dest="action", required=True)
    single = chanlun_sub.add_parser("single")
    single.add_argument("--keyword", required=True)
    single.add_argument("--cycle", default="DayLine", choices=list(CYCLE_LABELS))
    single.add_argument("--date-range", default="100Y")
    single.add_argument("--view", choices=["json", "summary"], default="json")
    multi = chanlun_sub.add_parser("multi")
    multi.add_argument("--keyword", required=True)
    multi.add_argument("--date-range", default="100Y")
    multi.add_argument("--cycles", nargs="+", default=["DayLine", "WeekLine", "MonthLine"], choices=list(CYCLE_LABELS))
    multi.add_argument("--view", choices=["json", "summary"], default="json")


    # 研究报告推送
    report_post = subparsers.add_parser("report-post")
    report_post_sub = report_post.add_subparsers(dest="action", required=True)
    rp_list_parser = report_post_sub.add_parser("list")
    rp_list_parser.add_argument("--type", default="institution_research", help="报告类型：institution_research（机构调研）/ exceed_expectation（超预期）")
    rp_list_parser.add_argument("--code", default="", help="证券代码，如 600000.SH")
    rp_list_parser.add_argument("--page", type=int, default=1, help="页码")
    rp_list_parser.add_argument("--size", type=int, default=20, help="每页数量")
    rp_list_parser.add_argument("--start-date", default=None, help="开始日期 YYYY-MM-DD（不传默认近一周）")
    rp_list_parser.add_argument("--end-date", default=None, help="结束日期 YYYY-MM-DD（不传默认近一周）")

    # 公司公告查询
    company_announcement = subparsers.add_parser("company-announcement")
    ca_sub = company_announcement.add_subparsers(dest="action", required=True)
    list_types = ca_sub.add_parser("list-types")
    search = ca_sub.add_parser("search")
    search.add_argument("--code", required=True, help="公司代码，格式 [6位数字].SH/.SZ")
    search.add_argument("--type", type=int, default=None, help="公告类型代码，从 list-types 获取")
    search.add_argument("--keyword", default="", help="标题关键词模糊匹配")
    today = datetime.now()
    default_end = today.strftime("%Y-%m-%d")
    default_start = (today.replace(year=today.year - 1)).strftime("%Y-%m-%d")
    search.add_argument("--start", default=default_start, help="开始日期 YYYY-MM-DD（默认当前日期一年前）")
    search.add_argument("--end", default=default_end, help="结束日期 YYYY-MM-DD（默认当天）")
    search.add_argument("--sort-field", default="notice_date", choices=["notice_date", "publish_date"], help="排序字段")
    search.add_argument("--sort", type=int, default=1, choices=[0, 1], help="0升序/1降序（默认1降序）")
    search.add_argument("--page", type=int, default=1, help="页码")
    search.add_argument("--page-size", type=int, default=20, help="每页数量")

    # 公司舆情监控
    company_public_opinion = subparsers.add_parser("company-public-opinion")
    cpo_sub = company_public_opinion.add_subparsers(dest="action", required=True)
    list_events = cpo_sub.add_parser("list-events")
    list_events.add_argument("--code", required=True, help="公司代码，格式 [6位数字].SH/.SZ")
    list_events.add_argument("--keyword", default="", help="搜索关键词")
    list_events.add_argument("--start-date", default=None, help="开始日期 YYYY-MM-DD")
    list_events.add_argument("--end-date", default=None, help="结束日期 YYYY-MM-DD")
    list_events.add_argument("--page", type=int, default=1, help="页码")
    list_events.add_argument("--page-size", type=int, default=20, help="每页数量（最大100）")

    # 市场基础利率
    interest_rate = subparsers.add_parser("interest-rate")
    interest_rate_sub = interest_rate.add_subparsers(dest="action", required=True)
    rate_query = interest_rate_sub.add_parser("base")
    rate_query.add_argument("--start-date", required=True, help="起始日期 YYYY-MM-DD")
    rate_query.add_argument("--end-date", default=None, help="结束日期 YYYY-MM-DD（不传默认与 start-date 相同）")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    client = VSignalsClient()
    skill_update_info = client.get_skill_update_info()
    skill_update_notice = client.get_skill_update_notice()
    result: Any = None

    if args.domain == "auth":
        if args.action == "login":
            if hasattr(args, "api_key") and args.api_key:
                state = client.login_with_apikey(api_key=args.api_key)
            elif args.account and args.password:
                state = client.login(account=args.account, password=args.password)
            else:
                state = client.login(force_prompt=True)
            result = {
                "ok": True,
                "account": state.account,
                "credentials_path": str(CREDENTIALS_PATH),
                "session_path": str(SESSION_PATH),
                "expires_at": state.expires_at,
            }
        elif args.action == "apikey":
            if args.subaction == "set":
                client.save_apikey(args.key)
                result = {
                    "ok": True,
                    "message": "API Key 已保存",
                    "apikey_path": str(APIKEY_PATH),
                }
            elif args.subaction == "status":
                api_key = client.load_apikey()
                result = {
                    "has_apikey": api_key is not None,
                    "preview": f"{api_key[:8]}..." if api_key else None,
                    "apikey_path": str(APIKEY_PATH),
                }
            else:  # clear
                if APIKEY_PATH.exists():
                    APIKEY_PATH.unlink()
                result = {
                    "ok": True,
                    "message": "API Key 已清除",
                    "apikey_path": str(APIKEY_PATH),
                }
        elif args.action == "logout":
            removed = client.logout()
            result = {
                "ok": True,
                **removed,
                "credentials_path": str(CREDENTIALS_PATH),
                "session_path": str(SESSION_PATH),
            }
        else:
            state = client.session_state()
            api_key = client.load_apikey()
            result = {
                "credentials_path": str(CREDENTIALS_PATH),
                "session_path": str(SESSION_PATH),
                "apikey_path": str(APIKEY_PATH),
                "has_credentials": CREDENTIALS_PATH.exists(),
                "has_apikey": api_key is not None,
                "apikey_preview": f"{api_key[:8]}..." if api_key else None,
                "has_session": SESSION_PATH.exists(),
                "session_valid": client.is_session_valid(state),
                "account": state.account if state else "",
                "expires_at": state.expires_at if state else "",
            }

    elif args.domain == "security":
        result = client.resolve_security(args.keyword)

    elif args.domain == "market":
        if args.action == "quote":
            result = get_market_quote_data(client, args.keyword)
        else:
            result = get_market_history_data(client, args.keyword, cycle=args.cycle, date_range=args.date_range)

    elif args.domain == "industry":
        if args.action == "sw-level1":
            result = client.get_sw_industry_level1_list()
        elif args.action == "sw-children":
            result = client.get_sw_industry_children(args.code)
        elif args.action == "sw-tree":
            result = client.get_sw_industry_tree()
        elif args.action == "sw-flat":
            result = client.get_sw_industry_flat_list()
        elif args.action == "quote":
            matched = client.resolve_industry(args.keyword)
            if not matched:
                raise ValueError(f"未找到匹配的申万行业: {args.keyword}")
            code = str(matched.get("code") or "")
            result = get_market_quote_data(client, code)
            result["matched_industry"] = matched
        else:
            code, security = _resolve_code(client, args.keyword)
            result = {"security": security, "industry": client.get_security_industry(code)}

    elif args.domain == "finance":
        if args.action == "statement":
            code, security = _resolve_code(client, args.keyword)
            payload = _get_statement_payload(
                client,
                code,
                args.statement,
                report_type=args.report_type,
                period=args.period,
            )
            result = {"security": security, "statement": args.statement, **payload}
        elif args.action == "risk-scan":
            code, security = _resolve_code(client, args.keyword)
            payload = client.get_financial_risk_scan(code)
            result = {"security": security, "risk_scan": payload}
        else:
            code, security = _resolve_code(client, args.keyword)
            payload = client.get_company_financial_reports(
                code,
                report_types=args.report_type,
                start_date=args.start_date,
                end_date=args.end_date,
                page=args.page,
                page_size=args.page_size,
            )
            if args.limit and isinstance(payload.get("reports"), list):
                payload["reports"] = payload["reports"][: args.limit]
            result = {"security": security, **payload}

    elif args.domain == "exceed":
        if args.action == "detail":
            result = client.get_exceed_expectation_detail(args.stock_code)
        else:
            result = client.get_exceed_expectation_list_with_details(
                page=args.page,
                size=args.size,
                sort_field=args.sort_field,
                sort=args.sort,
                sw_level1_codes=args.sw_level1,
                count=args.count,
                position_code=args.position_code,
                fetch_details=not args.no_detail,
            )

    elif args.domain == "macro":
        if args.action == "list":
            factors = client.list_macro_factors(args.keyword)
            result = {
                "keyword": args.keyword,
                "total": len(factors),
                "factors": factors,
            }
        elif args.id:
            result = client.query_macro_factor(args.id)
        elif args.keyword:
            factors = client.list_macro_factors(args.keyword)
            exact_factors = [
                factor for factor in factors
                if args.keyword.strip().casefold()
                in {
                    str(factor.get("id") or "").casefold(),
                    str(factor.get("name") or "").casefold(),
                }
            ]
            if len(exact_factors) == 1:
                result = client.query_macro_factor(str(exact_factors[0].get("id") or ""))
            elif len(factors) == 1:
                result = client.query_macro_factor(str(factors[0].get("id") or ""))
            elif factors:
                result = {
                    "error": "multiple macro factors matched; please use a more specific --keyword or --id",
                    "keyword": args.keyword,
                    "total": len(factors),
                    "factors": factors,
                }
            else:
                result = {
                    "error": "macro factor not found",
                    "keyword": args.keyword,
                    "total": 0,
                    "factors": [],
                }
        else:
            raise ValueError("macro data requires --id or --keyword")

    elif args.domain == "stock-roll":
        if args.action == "list":
            result = client.get_stock_roll_list(
                date_range=args.date_range,
                sort=args.sort,
                sort_field=args.sort_field,
            )
        elif args.action == "holdings":
            result = client.get_stock_roll_holdings(
                args.list_id,
                page=args.page,
                size=args.size,
                sort=args.sort,
                sort_field=args.sort_field,
                category=args.category,
            )
        elif args.action == "backtest":
            result = client.get_stock_roll_backtest(
                args.list_id,
                date_range=args.date_range,
            )
        else:
            result = client.get_stock_roll_detail(
                args.list_id,
                date_range=args.date_range,
                page=args.page,
                size=args.size,
            )

    elif args.domain == "research":
        if args.action == "reports":
            result = client.get_research_reports(
                search_word=args.search_word,
                page=args.page,
                size=args.size,
                start_date=args.start_date,
                end_date=args.end_date,
                groups=args.group,
                tags=args.tag,
                group_ids=args.group_id,
            )

    elif args.domain == "chanlun":
        if args.action == "single":
            result = get_chanlun_data(client, args.keyword, cycle=args.cycle, date_range=args.date_range)
        else:
            result = get_multi_cycle_chanlun_data(
                client,
                args.keyword,
                cycles=tuple(args.cycles),
                date_range=args.date_range,
            )

    elif args.domain == "report-post":
        result = client.get_report_post_summary(
            summary_type=args.type,
            code=args.code,
            page=args.page,
            size=args.size,
            start_date=args.start_date,
            end_date=args.end_date,
        )

    elif args.domain == "company-announcement":
        if args.action == "list-types":
            result = client.get_company_announcement_types()
        else:
            types = [args.type] if args.type else None
            result = client.get_company_announcements(
                args.code,
                types=types,
                keyword=args.keyword,
                start_date=args.start,
                end_date=args.end,
                sort_field=args.sort_field,
                sort=args.sort,
                page=args.page,
                page_size=args.page_size,
            )

    elif args.domain == "company-public-opinion":
        result = client.get_company_public_opinion_events(
            code=args.code,
            keyword=args.keyword,
            start_date=args.start_date,
            end_date=args.end_date,
            page=args.page,
            page_size=args.page_size,
        )

    elif args.domain == "interest-rate":
        result = client.get_base_interest_rate(
            start_date=args.start_date,
            end_date=args.end_date or args.start_date,
        )

    if isinstance(result, dict) and skill_update_info.get("has_update"):
        result["_skill_update"] = skill_update_info

    if args.output_file:
        with open(args.output_file, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    else:
        if args.domain == "chanlun" and getattr(args, "view", "json") == "summary":
            _print_chanlun_summary(result)
        else:
            _print(result)

    if skill_update_notice:
        print(skill_update_notice, file=sys.stderr)


if __name__ == "__main__":
    main()
