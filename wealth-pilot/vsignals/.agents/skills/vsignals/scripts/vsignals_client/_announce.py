# -*- coding: utf-8 -*-
from __future__ import annotations
from typing import Any, Optional
from datetime import datetime, timedelta, timezone

class AnnounceMixin:
    """公司公告 Mixin —— 公告类型列表、按条件搜索公告。"""

    def get_company_announcement_types(self) -> dict[str, Any]:
        """获取公司公告类型层级列表（父类型→子类型）。"""
        return self.get("/inner_api/v1.0/stock/company_announcement/type_list")
    

    def get_company_announcements(
        self,
        secu_code: str,
        *,
        types: Optional[list[int]] = None,
        keyword: str = "",
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        sort_field: str = "notice_date",
        sort: int = 1,
        page: int = 1,
        page_size: int = 25,
    ) -> dict[str, Any]:
        if types is None:
            types = []
        if not start_date or not end_date:
            end = datetime.now().date()
            start = end - timedelta(days=365)
            start_date = start_date or start.isoformat()
            end_date = end_date or end.isoformat()
        return self.post(
            "/inner_api/v1.0/stock/company_announcement/info_list",
            {
                "code": secu_code,
                "types": types,
                "keyword": keyword,
                "startDate": start_date,
                "endDate": end_date,
                "sortField": sort_field,
                "sort": sort,
                "page": page,
                "pageSize": page_size,
            },
        )

