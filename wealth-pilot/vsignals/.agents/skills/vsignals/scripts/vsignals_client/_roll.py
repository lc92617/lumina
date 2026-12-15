# -*- coding: utf-8 -*-
from __future__ import annotations

"""股票策略榜单 Mixin —— 榜单列表、持仓查询、收益回测、净值曲线、榜单详情。支持 65 个榜单，自动识别 hasBackTest + 宏观主题/事件驱动特殊处理。"""

from typing import Any, Optional
from datetime import datetime, timedelta, timezone
import json
from ._base import (
    DEFAULT_STOCK_ROLL_SUBJECT_CODE,
    _MACRO_THEME_LIST_IDS, DEFAULT_MACRO_THEME_BACKTEST_ID,
    _EVENT_DRIVEN_LIST_IDS, EVENT_DRIVEN_HOLDING_ID_MAP,
    BASE_URL, DEFAULT_UPDATE_CHECK_TIMEOUT, _http_json,
)
class RollMixin:
    """股票策略榜单 Mixin —— 榜单列表、持仓查询、收益回测、净值曲线、榜单详情。支持 65 个榜单，自动识别 hasBackTest + 宏观主题/事件驱动特殊处理。"""

    def get_stock_roll_list(
        self,
        *,
        date_range: str = "6M",
        sort: Optional[int] = None,
        sort_field: str = "",
        sw: Optional[list[str]] = None,
        type_: Optional[int] = None,
    ) -> dict[str, Any]:
        payload = {
            "sort": sort,
            "sortField": sort_field,
            "sw": sw or [],
            "type": type_,
            "dateRange": date_range,
            "subjectCode": DEFAULT_STOCK_ROLL_SUBJECT_CODE,
        }
        return {
            "query": dict(payload),
            "data": self.post("/inner_api/v1.0/stock/list/page", payload),
        }


    def get_stock_roll_summary(self, list_id: str) -> dict[str, Any]:
        normalized_id = str(list_id).strip()
        if not normalized_id:
            raise ValueError("list_id is required")
        if normalized_id in _MACRO_THEME_LIST_IDS:
            return {
                "query": {"list_id": normalized_id, "unitKey": "stockList"},
                "data": self.get("/inner_api/v1.0/macro_theme/summary", {"unitKey": "stockList"}),
            }
        if normalized_id in _EVENT_DRIVEN_LIST_IDS:
            return {"query": {"list_id": normalized_id}, "data": None}
        return {
            "query": {"list_id": normalized_id},
            "data": self.get("/inner_api/v1.0/stock/summary", {"listId": normalized_id}),
        }


    def get_stock_roll_holdings(
        self,
        list_id: str,
        *,
        page: int = 1,
        size: int = 20,
        sort: Optional[int] = None,
        sort_field: str = "",
        sw: Optional[list[str]] = None,
        category: int = 0,
        stock_types: Optional[list[str]] = None,
        style_index: Optional[str] = None,
        market_index: Optional[str] = None,
        position_code: Optional[str] = None,
        date_range: Optional[str] = None,
    ) -> dict[str, Any]:
        normalized_id = str(list_id).strip()
        if not normalized_id:
            raise ValueError("list_id is required")
        normalized_size = max(1, min(size, 100))
        is_macro = normalized_id in _MACRO_THEME_LIST_IDS
        is_event = normalized_id in _EVENT_DRIVEN_LIST_IDS
        if is_macro:
            payload = {
                "sort": sort,
                "sortField": sort_field,
                "page": max(1, page),
                "size": normalized_size,
                "code": "",
                "unitKey": "",
                "type": 0,
                "dateRange": date_range,
                "id": "",
            }
            return {
                "query": dict(payload),
                "data": self.post("/inner_api/v1.0/macro_theme/list", payload),
            }
        if is_event:
            payload = {
                "sort": sort,
                "sortField": sort_field,
                "page": max(1, page),
                "size": normalized_size,
                "code": "",
                "unitKey": "",
                "type": 0,
                "dateRange": date_range,
                "id": EVENT_DRIVEN_HOLDING_ID_MAP.get(normalized_id, normalized_id),
            }
            return {
                "query": dict(payload),
                "data": self.post("/inner_api/v1.0/stock/list", payload),
            }
        payload = {
            "id": normalized_id,
            "sort": sort,
            "sortField": sort_field,
            "page": max(1, page),
            "size": normalized_size,
            "sw": sw or [],
            "category": category,
            "stockTypes": stock_types,
            "styleIndex": style_index,
            "marketIndex": market_index,
            "positionCode": position_code,
            "dateRange": date_range,
        }
        return {
            "query": dict(payload),
            "data": self.post("/inner_api/v1.0/stock/list", payload),
        }


    def get_stock_roll_performance(
        self,
        list_id: str,
        *,
        date_range: str = "6M",
        is_stock: bool = True,
        industry_codes: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        normalized_id = str(list_id).strip()
        if not normalized_id:
            raise ValueError("list_id is required")
        payload = {
            "id": normalized_id,
            "dateRange": date_range,
            "isStock": is_stock,
            "industryCodes": industry_codes or ["000906.SH", "000300.SH"],
        }
        return {
            "query": dict(payload),
            "data": self.post("/inner_api/v1.0/strategy_list/customize/back_test/table", payload),
        }


    def get_stock_roll_netvalue(
        self,
        list_id: str,
        *,
        date_range: str = "6M",
        is_stock: bool = True,
        industry_codes: Optional[list[str]] = None,
        type_: Optional[int] = None,
    ) -> dict[str, Any]:
        normalized_id = str(list_id).strip()
        if not normalized_id:
            raise ValueError("list_id is required")
        payload = {
            "id": normalized_id,
            "dateRange": date_range,
            "isStock": is_stock,
            "industryCodes": industry_codes or ["000906.SH", "000300.SH"],
            "type": type_,
        }
        return {
            "query": dict(payload),
            "data": self.post("/inner_api/v1.0/strategy_list/customize/back_test/series", payload),
        }


    def get_stock_roll_backtest(self, list_id: str, *, date_range: str = "6M") -> dict[str, Any]:
        normalized_id = str(list_id).strip()
        if normalized_id in _MACRO_THEME_LIST_IDS:
            backtest_id = DEFAULT_MACRO_THEME_BACKTEST_ID
            return {
                "query": {"list_id": normalized_id, "backtest_id": backtest_id, "date_range": date_range},
                "available": True,
                "performance": self.get_stock_roll_performance(backtest_id, date_range=date_range),
                "netvalue": self.get_stock_roll_netvalue(backtest_id, date_range=date_range),
            }
        if normalized_id in _EVENT_DRIVEN_LIST_IDS:
            return {
                "query": {"list_id": normalized_id, "date_range": date_range},
                "available": True,
                "performance": self.get_stock_roll_performance(normalized_id, date_range=date_range),
                "netvalue": self.get_stock_roll_netvalue(normalized_id, date_range=date_range),
            }
        if not get_stock_roll_backtest_map().get(normalized_id, False):
            return {
                "query": {"list_id": normalized_id, "date_range": date_range},
                "available": False,
                "reason": f"榜单 {normalized_id} 不支持回测（hasBackTest: false 或未在配置中声明）",
            }
        return {
            "query": {"list_id": normalized_id, "date_range": date_range},
            "available": True,
            "performance": self.get_stock_roll_performance(normalized_id, date_range=date_range),
            "netvalue": self.get_stock_roll_netvalue(normalized_id, date_range=date_range),
        }


    def get_stock_roll_detail(
        self,
        list_id: str,
        *,
        date_range: str = "6M",
        page: int = 1,
        size: int = 20,
    ) -> dict[str, Any]:
        normalized_id = str(list_id).strip()
        is_macro = normalized_id in _MACRO_THEME_LIST_IDS
        is_event = normalized_id in _EVENT_DRIVEN_LIST_IDS
        has_backtest = True if (is_macro or is_event) else get_stock_roll_backtest_map().get(normalized_id, False)
        return {
            "query": {
                "list_id": normalized_id,
                "date_range": date_range,
                "page": page,
                "size": max(1, min(size, 100)),
            },
            "has_backtest": has_backtest,
            "summary": self.get_stock_roll_summary(normalized_id) if has_backtest else None,
            "holdings": self.get_stock_roll_holdings(normalized_id, page=page, size=size),
            "backtest": self.get_stock_roll_backtest(normalized_id, date_range=date_range),
        }


# ── 榜单回测配置加载（模块级函数）──

_STOCK_ROLL_BACKTEST_MAP: Optional[dict[str, bool]] = None


def _fetch_stock_rank_config() -> Optional[dict[str, Any]]:
    """从 VSignals 在线获取股票榜单配置 stock-rank.json"""
    url = f"{BASE_URL}/config/stock-rank.json"
    try:
        return _http_json("GET", url, timeout=DEFAULT_UPDATE_CHECK_TIMEOUT)
    except Exception:
        return None


def _load_stock_roll_backtest_map() -> dict[str, bool]:
    """从 stockRollIndicatorsInfo 提取 rollId→hasBackTest 映射"""
    raw = _fetch_stock_rank_config()
    if raw is None:
        return {}
    result: dict[str, bool] = {}
    info_map = raw.get("stockRollIndicatorsInfo")
    if not isinstance(info_map, dict):
        return result
    for _path_key, entry in info_map.items():
        if not isinstance(entry, dict):
            continue
        parent_has = bool(entry.get("hasBackTest"))
        children = entry.get("backRollIdChildren")
        if isinstance(children, list):
            for child in children:
                if not isinstance(child, dict):
                    continue
                roll_id = str(child.get("rollId") or "").strip()
                if not roll_id:
                    continue
                child_has = child.get("hasBackTest")
                result[roll_id] = bool(child_has) if child_has is not None else parent_has
        else:
            roll_id = str(entry.get("backRollId") or "").strip()
            if roll_id:
                result[roll_id] = parent_has
        tabs = entry.get("backRollIdTabs")
        if isinstance(tabs, list):
            for tab in tabs:
                if not isinstance(tab, dict):
                    continue
                roll_id = str(tab.get("rollId") or "").strip()
                if not roll_id:
                    continue
                tab_has = tab.get("hasBackTest")
                result[roll_id] = bool(tab_has) if tab_has is not None else parent_has
                tab_children = tab.get("children")
                if isinstance(tab_children, list):
                    for tc in tab_children:
                        if not isinstance(tc, dict):
                            continue
                        tc_roll_id = str(tc.get("rollId") or "").strip()
                        if tc_roll_id:
                            tc_has = tc.get("hasBackTest")
                            result[tc_roll_id] = bool(tc_has) if tc_has is not None else parent_has
    return result


def get_stock_roll_backtest_map() -> dict[str, bool]:
    global _STOCK_ROLL_BACKTEST_MAP
    if _STOCK_ROLL_BACKTEST_MAP is None:
        _STOCK_ROLL_BACKTEST_MAP = _load_stock_roll_backtest_map()
    return _STOCK_ROLL_BACKTEST_MAP
