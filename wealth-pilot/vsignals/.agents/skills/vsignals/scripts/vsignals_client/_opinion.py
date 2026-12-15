# -*- coding: utf-8 -*-
from __future__ import annotations
from typing import Any, Optional
from datetime import datetime, timedelta, timezone

class OpinionMixin:
    """舆情监控 Mixin —— 上市公司舆情/异常事件查询。"""

    def get_company_public_opinion_events(
        self,
        code: str,
        *,
        keyword: str = "",
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        """获取公司舆论事件列表（接口默认按时间降序返回）。"""
        return self.post(
            "/inner_api/v1.0/ai_abnormal_stock/event_list",
            {
                "code": code,
                "keyword": keyword,
                "startDate": start_date,  # 直接传字符串，格式 YYYY-MM-DD
                "endDate": end_date,      # 直接传字符串，格式 YYYY-MM-DD
                "page": page,
                "pageSize": page_size,
            },
        )

