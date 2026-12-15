# -*- coding: utf-8 -*-
from __future__ import annotations
from typing import Any, Optional
from datetime import datetime, timedelta, timezone

class PostMixin:
    """研报推送 Mixin —— 研究报告摘要列表（机构调研/超预期推送）。

    重要概念区分：
    - startDate/endDate（查询参数）→ 推送日期：数据被推送到系统的日期
    - 返回数据中的 date 字段 → 数据日期：机构调研实际发生的日期
    两者可能不同（推送有延迟）。
    """

    def get_report_post_summary(
        self,
        summary_type: str = "institution_research",
        code: str = "",
        page: int = 1,
        size: int = 20,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> dict[str, Any]:
        """获取研究报告摘要列表

        Args:
            summary_type: 报告类型（institution_research / exceed_expectation）
            code: 证券代码，如 600000.SH
            page: 页码
            size: 每页数量
            start_date: 推送日期起始（格式 YYYY-MM-DD），不传默认近一周
            end_date: 推送日期截止（格式 YYYY-MM-DD），不传默认近一周
                NOTE: 这是推送日期，非调研实际发生日期（返回字段 date）
        """
        # 日期默认值处理
        if not start_date and not end_date:
            # 两者都不传：默认近一周
            end = datetime.now().date()
            start = end - timedelta(days=7)
            start_date = start.isoformat()
            end_date = end.isoformat()
        elif not start_date:
            start_date = end_date
        elif not end_date:
            end_date = start_date

        params: dict[str, Any] = {
            "SummaryType": summary_type,
            "page": page,
            "size": size,
        }
        if code:
            params["code"] = code
        # 保证至少有一个日期值传递给 API
        if start_date:
            params["startDate"] = start_date
        if end_date:
            params["endDate"] = end_date
        return self.get("/inner_api/v1.0/post_ai_summary/summary", params=params)

