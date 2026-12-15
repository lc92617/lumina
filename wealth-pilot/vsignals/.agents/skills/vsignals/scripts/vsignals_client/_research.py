# -*- coding: utf-8 -*-
from __future__ import annotations

"""研报与超预期 Mixin —— 研报搜索（按关键词/行业/时间）、团队名→ID 解析、业绩超一致预期名单（含详情）。"""

from typing import Any, Optional
from datetime import datetime, timedelta, timezone
import re
from urllib.error import HTTPError
class ResearchMixin:
    """研报与超预期 Mixin —— 研报搜索（按关键词/行业/时间）、团队名→ID 解析、业绩超一致预期名单（含详情）。"""

    def get_research_reports(
        self,
        *,
        search_word: str = "",
        page: int = 1,
        size: int = 25,
        start_date: str = "2020-01-01",
        end_date: Optional[str] = None,
        groups: Optional[list[str]] = None,
        tags: Optional[list[str]] = None,
        group_ids: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        if end_date is None:
            end_date = datetime.now().date().isoformat()
        resolved_group_ids = self.resolve_research_group_ids(groups or [], existing_group_ids=group_ids or [])
        response = self.post(
            "/inner_api/v1.0/research/report/full",
            {
                "page": page,
                "size": size,
                "startDate": start_date,
                "endDate": end_date,
                "tags": tags or [],
                "groupIds": resolved_group_ids,
                "searchWord": search_word,
            },
        )
        data = response.get("data") if isinstance(response, dict) and isinstance(response.get("data"), dict) else {}
        items = data.get("result") if isinstance(data.get("result"), list) else []
        reports: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            reports.append(
                {
                    "id": str(item.get("id") or ""),
                    "title": str(item.get("title") or ""),
                    "source_title": str(item.get("souceTitle") or item.get("sourceTitle") or ""),
                    "source_sub_title": str(item.get("sourceSubTitle") or ""),
                    "creation_time": str(item.get("creationTime") or ""),
                    "summary": str(item.get("summary") or ""),
                    "group": str(item.get("group") or ""),
                    "authors": [str(author) for author in item.get("author") or []],
                    "preview_url": str(item.get("previewUrl") or ""),
                    "tag": str(item.get("tag") or ""),
                    "is_new": bool(item.get("isNew")),
                    "concern": bool(item.get("concern")),
                    "report_size": item.get("reportSize"),
                    "url": str(item.get("url") or ""),
                    "download_url": str(item.get("url") or ""),
                    "stock_code": str(item.get("stockCode") or ""),
                    "stock_name": str(item.get("stockName") or ""),
                    "raw": item,
                }
            )
        return {
            "search_word": search_word,
            "start_date": start_date,
            "end_date": end_date,
            "groups": groups or [],
            "tags": tags or [],
            "group_ids": resolved_group_ids,
            "total": data.get("total", len(reports)),
            "page": data.get("page", page),
            "size": data.get("size", size),
            "reports": reports,
        }


    def resolve_research_group_ids(
        self,
        groups: list[str],
        *,
        existing_group_ids: Optional[list[str]] = None,
    ) -> list[str]:
        normalized_ids = [group_id.strip() for group_id in (existing_group_ids or []) if group_id and group_id.strip()]
        normalized_groups = [group.strip() for group in groups if group and group.strip()]
        if not normalized_groups:
            return normalized_ids

        uuid_pattern = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
        pending_groups: list[str] = []
        for group in normalized_groups:
            if uuid_pattern.fullmatch(group):
                normalized_ids.append(group)
            else:
                pending_groups.append(group)
        if not pending_groups:
            return list(dict.fromkeys(normalized_ids))

        groups = self.get_research_groups()
        name_to_id: dict[str, str] = {}
        for g in groups:
            name_to_id[g["name"].casefold()] = g["id"]

        unresolved: list[str] = []
        for group_name in pending_groups:
            gid = name_to_id.get(group_name.casefold())
            if gid:
                normalized_ids.append(gid)
            else:
                unresolved.append(group_name)

        if unresolved:
            unresolved_text = ", ".join(unresolved)
            raise ValueError(f"未能解析研究团队: {unresolved_text}")

        return list(dict.fromkeys(normalized_ids))


    def get_research_groups(self) -> list[dict[str, str]]:
        """获取研究团队列表（名称和 ID），用于 --group 团队名→UUID 解析。 """
        response = self.get("/inner_api/v1.0/chartbook/group/details")
        data = response.get("data") if isinstance(response, dict) and isinstance(response.get("data"), list) else []
        groups: list[dict[str, str]] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            gid = str(item.get("id") or "").strip()
            name = str(item.get("name") or "").strip()
            if gid and name:
                groups.append({"id": gid, "name": name})
        return groups