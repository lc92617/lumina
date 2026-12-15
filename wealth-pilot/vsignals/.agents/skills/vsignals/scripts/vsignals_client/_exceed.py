# -*- coding: utf-8 -*-
from __future__ import annotations
from typing import Any, Optional
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError

class ExceedMixin:
    """业绩超预期 Mixin —— 超一致预期名单查询、单股详情、列表自动附带详情。"""


    def get_exceed_expectation_list(
        self,
        *,
        page: int = 1,
        size: int = 15,
        sort_field: int = 0,
        sort: Optional[str] = None,
        sw_level1_codes: Optional[list[str]] = None,
        count: int = 1,
        position_code: Optional[str] = None,
    ) -> dict[str, Any]:
        sort_value: Optional[int]
        if sort == "asc":
            sort_value = 0
        elif sort == "desc":
            sort_value = 1
        else:
            sort_value = None
        return self.post(
            "/inner_api/v1.0/exceedExpectation/list",
            {
                "page": page,
                "size": size,
                "sortField": sort_field,
                "sort": sort_value,
                "condition": {
                    "SW1IndustryCode": sw_level1_codes or [],
                    "count": count,
                },
                "positionCode": position_code,
            },
        )


    def get_exceed_expectation_detail(self, stock_code: str) -> dict[str, Any]:
        """查询单只股票的业绩超预期详情，对应 /inner_api/v1.0/exceedExpectation/{stockCode}/detail"""
        return self.get(f"/inner_api/v1.0/exceedExpectation/{stock_code}/detail")


    def get_exceed_expectation_list_with_details(
        self,
        *,
        page: int = 1,
        size: int = 15,
        sort_field: int = 0,
        sort: Optional[str] = None,
        sw_level1_codes: Optional[list[str]] = None,
        count: int = 1,
        position_code: Optional[str] = None,
        fetch_details: bool = True,
    ) -> dict[str, Any]:
        """查询业绩超预期列表，并可选为每条记录附带详情"""
        list_result = self.get_exceed_expectation_list(
            page=page,
            size=size,
            sort_field=sort_field,
            sort=sort,
            sw_level1_codes=sw_level1_codes,
            count=count,
            position_code=position_code,
        )
        if not fetch_details:
            return list_result
        data = list_result.get("data") if isinstance(list_result, dict) else None
        result_items = data.get("result") if isinstance(data, dict) else None
        if isinstance(result_items, list):
            for item in result_items:
                if not isinstance(item, dict):
                    continue
                stock_code = str(item.get("stockCode") or "").strip()
                if stock_code:
                    item["detail"] = self.get_exceed_expectation_detail(stock_code)
        return list_result

