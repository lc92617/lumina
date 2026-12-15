"""Datayes research retrieval with Shanghai-calendar-day cache and quota failover."""
from __future__ import annotations

import hashlib
import json
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import config
from app.cache import get_json, set_json

URL = config.DATAYES_URL
_CACHE_TTL = 7 * 86400  # 7 天
_lock = threading.Lock()


def cache_key(symbol: str, now: datetime | None = None) -> str:
    now = now or datetime.now(ZoneInfo("Asia/Shanghai"))
    if now.tzinfo is not None:
        now = now.astimezone(ZoneInfo("Asia/Shanghai"))
    ticker = symbol.strip().upper().split(".")[0]
    start = now.date() - timedelta(days=30)
    return f"datayes:v2:{ticker}:{start}:{now.date()}:{now:%Y%m%d}"


def _quota_failure(status: int, payload: object) -> bool:
    message = json.dumps(payload, ensure_ascii=False).lower()
    return status == 429 or any(term in message for term in (
        "quota", "rate limit", "rate_limit", "insufficient", "exhausted",
        "用量", "额度", "配额", "余额不足", "次数超", "调用次数", "限流",
    ))


def _request(params: dict) -> dict:
    tokens = list(dict.fromkeys(filter(None, (
        config.DATAYES_TOKEN.strip(),
        config.DATAYES_BACKUP_TOKEN.strip(),
    ))))
    if not tokens:
        raise RuntimeError("未配置 Datayes token")
    for attempt, token in enumerate(tokens):
        req = urllib.request.Request(URL, data=json.dumps(params).encode(), headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {token}",
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                status = response.status
                payload = json.load(response)
            if isinstance(payload, str):
                payload = json.loads(payload)
        except urllib.error.HTTPError as exc:
            status = exc.code
            payload = exc.read().decode("utf-8", "replace")
        if isinstance(payload, dict) and payload.get("code") == 1:
            data = payload.get("data")
            if not isinstance(data, dict) or not isinstance(data.get("list"), list):
                raise RuntimeError("Datayes 返回数据结构不完整")
            return data
        if attempt == 0 and len(tokens) > 1 and _quota_failure(status, payload):
            continue
        raise RuntimeError(f"Datayes 研报查询失败（HTTP {status}），请检查接口权限或额度")
    raise RuntimeError("Datayes 研报查询失败")


def fetch_reports(symbol: str, name: str, refresh: bool = False) -> dict:
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    key = cache_key(symbol, now)
    full_key = f"research:{key}"
    if not refresh:
        cached = get_json(full_key)
        if cached:
            return {**cached, "cache_hit": True}
    # Serialize cache misses so concurrent requests for a stock do not consume
    # duplicate API calls.
    with _lock:
        if not refresh:
            cached = get_json(full_key)
            if cached:
                return {**cached, "cache_hit": True}
        start, end = now.date() - timedelta(days=30), now.date()
        ticker = symbol.strip().upper().split(".")[0]
        reports = []
        page = 1
        total = 0
        while True:
            data = _request({
                "type": "EXTERNAL_REPORT", "ticker": ticker, "orgType": "1",
                "pubTimeStartStr": start.strftime("%Y%m%d"),
                "pubTimeEndStr": end.strftime("%Y%m%d"),
                "pageNow": page, "pageSize": 100, "sortOrder": "desc",
            })
            total = int(data.get("total") or 0)
            items = data["list"]
            for item in items:
                report = item.get("data") or {}
                date = str(report.get("publishTime") or "")[:10]
                if not (str(start) <= date <= str(end)) or not report.get("title"):
                    continue
                reports.append({
                    "id": report.get("id"), "code": symbol.upper(), "name": name,
                    "date": date, "title": report["title"],
                    "institution": report.get("orgName") or "",
                    "analyst": report.get("author") or "",
                    "rating": report.get("ratingContent") or "",
                    "rating_change": report.get("ratingAdjustMarkType") or "",
                    "abstract": report.get("abstractText") or "", "url": "",
                })
            if len(items) < 100 or data.get("isLastPage") or page * 100 >= total:
                break
            page += 1
        result = {
            "source": "Datayes research_search", "start_date": str(start), "end_date": str(end),
            "total": len(reports), "provider_total": total, "reports": reports,
            "cache_key": key, "cache_hit": False, "fetched_at": now.isoformat(),
            "content_key": hashlib.sha256(json.dumps(reports, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
        }
        set_json(full_key, result, _CACHE_TTL)
        return result
