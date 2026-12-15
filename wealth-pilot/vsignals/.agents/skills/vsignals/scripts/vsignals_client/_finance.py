# -*- coding: utf-8 -*-
from __future__ import annotations

"""财务与公告 Mixin —— 财务三大表、季频报表、风险扫描、财报 PDF、研报推送、公司公告搜索、舆情监控。"""

from typing import Any, Optional
from datetime import datetime, timedelta, timezone
from ._base import (
    STATEMENT_TYPES,
    ANNOUNCEMENT_TYPE_QUARTERLY, ANNOUNCEMENT_TYPE_SEMI_ANNUAL, ANNOUNCEMENT_TYPE_ANNUAL,
)
class FinanceMixin:
    """财务与公告 Mixin —— 财务三大表、季频报表、风险扫描、财报 PDF、研报推送、公司公告搜索、舆情监控。"""

    def get_statement(self, secu_code: str, statement: str, *, period: int = 5, report_duration_query: int = 7) -> dict[str, Any]:
        show_type = STATEMENT_TYPES[statement]
        return self.get(
            "/inner_api/v1.0/finance/statement",
            {
                "secuCode": secu_code,
                "financeStatementShowType": show_type,
                "showCumulative": "true",
                "reportDurationQuery": report_duration_query,
                "includeLatest": "false",
                "period": period,
                "dataType": 1,
                "ratio": 3,
            },
        )


    def get_financial_risk_scan(self, secu_code: str) -> dict[str, Any]:
        return self.get(f"/inner_api/v1.0/finance/risk/{secu_code}")


    def get_stock_price_history(
        self,
        secu_code: str,
        *,
        cycle: str = "DayLine",
        date_range: str = "100Y",
        overlay_scores: Optional[list[Any]] = None,
    ) -> dict[str, Any]:
        return self.post(
            "/inner_api/v1.0/stock/analysis_list/series_entanglement",
            {
                "code": secu_code,
                "cycle": cycle,
                "overlayScores": overlay_scores or [],
                "dateRange": date_range,
            },
        )


    def get_index_price_history(
        self,
        secu_code: str,
        *,
        cycle: str = "DayLine",
        date_range: str = "100Y",
        overlay_scores: Optional[list[Any]] = None,
        type_: int = 0,
    ) -> dict[str, Any]:
        return self.post(
            "/inner_api/v1.0/index/analysis_list/series_entanglement",
            {
                "code": secu_code,
                "cycle": cycle,
                "overlayScores": overlay_scores or [],
                "dateRange": date_range,
                "type": type_,
            },
        )


    def get_security_price_history(
        self,
        keyword: str,
        *,
        cycle: str = "DayLine",
        date_range: str = "100Y",
        overlay_scores: Optional[list[Any]] = None,
    ) -> dict[str, Any]:
        security = self.resolve_security(keyword)
        secu_code = str(security.get("code") or keyword)
        secu_type = int(security.get("type") or 0)
        """ 21 - 申万行业指数; 31 - 宽基指数; 32 - ETF """
        if secu_type in (21, 31, 32):
            return self.get_index_price_history(secu_code, cycle=cycle, date_range=date_range, overlay_scores=overlay_scores)
        """ 11 - 股票 """
        if secu_type == 11:
            return self.get_stock_price_history(secu_code, cycle=cycle, date_range=date_range, overlay_scores=overlay_scores)
        raise ValueError(f"unsupported security type: {secu_type}")

    def get_company_financial_reports(
        self,
        secu_code: str,
        *,
        report_types: Optional[list[str]] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        page: int = 1,
        page_size: int = 25,
    ) -> dict[str, Any]:
        type_map = {
            "年报": ANNOUNCEMENT_TYPE_ANNUAL,
            "半年报": ANNOUNCEMENT_TYPE_SEMI_ANNUAL,
            "季报": ANNOUNCEMENT_TYPE_QUARTERLY,
        }
        types = [type_map[item] for item in report_types if item in type_map] if report_types else None

        if types is None:
            types = [ANNOUNCEMENT_TYPE_ANNUAL, ANNOUNCEMENT_TYPE_SEMI_ANNUAL, ANNOUNCEMENT_TYPE_QUARTERLY]

        response = self.get_company_announcements(
            secu_code,
            types=types,
            start_date=start_date,
            end_date=end_date,
            page=page,
            page_size=page_size,
        )
        data = response.get("data") if isinstance(response.get("data"), dict) else {}
        values = data.get("values") if isinstance(data.get("values"), list) else []
        columns = data.get("columns") if isinstance(data.get("columns"), list) else []
        column_ids: list[str] = []
        for column in columns:
            if isinstance(column, dict):
                column_ids.append(str(column.get("id") or ""))
            else:
                column_ids.append(str(column))
        reports: list[dict[str, Any]] = []
        for row in values:
            if not isinstance(row, list):
                continue
            item: dict[str, Any] = {}
            for index, value in enumerate(row):
                if index < len(column_ids):
                    item[column_ids[index]] = value
            type_str = str(item.get("type") or "")
            if "季度" in type_str or "一季" in type_str or "三季" in type_str:
                type_name = "季报"
            elif "半年度" in type_str or "半年" in type_str:
                type_name = "半年报"
            elif "年度" in type_str or "年报" in type_str:
                type_name = "年报"
            else:
                type_name = type_str
            title_obj = item.get("title")
            if isinstance(title_obj, dict):
                title_text = str(title_obj.get("title") or "")
                pdf_url = str(title_obj.get("url") or "").strip()
            else:
                title_text = str(title_obj or "")
                pdf_url = ""
            if not pdf_url:
                continue
            reports.append(
                {
                    "title": title_text,
                    "date": str(item.get("notice_date") or ""),
                    "publish_date": str(item.get("publish_date") or ""),
                    "type": type_name,
                    "type_original": type_str,
                    "pdf_url": pdf_url,
                }
            )
        return {
            "security_code": secu_code,
            "reports": reports,
            "total": data.get("count", len(reports)),
            "page": data.get("page", page),
            "page_size": page_size,
        }
