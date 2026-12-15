"""Usage events are independent of business transactions."""
import ipaddress
import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete
from starlette.requests import Request
from starlette.concurrency import run_in_threadpool

from app.models import SessionLocal, UsageEvent

logger = logging.getLogger(__name__)
RETENTION_DAYS = 90
SYMBOL = re.compile(r"[A-Z0-9]{1,10}\.(?:SH|SZ|SS|BJ|HK)")
VISIT = re.compile(r"[0-9a-f]{32}")
SECTIONS = {
    "advisorSummary": "投顾结论", "fundamental": "基本面", "finance": "财务估值",
    "broker-view": "券商研报", "tech-shape": "技术形态", "events": "事件风险",
    "recentNewsBox": "近期新闻", "score": "风险评分", "strategy": "策略工具",
}
LABELS = {
    "login": "登录", "logout": "退出", "home": "进入首页", "report": "打开个股报告",
    "section": "浏览报告栏目", "holding_view": "打开持仓管理", "holding_add": "添加持仓",
    "holding_edit": "修改持仓", "holding_delete": "删除持仓", "portfolio_diagnosis": "组合诊断",
    "report_ai": "个股 AI 问答", "chat_view": "打开慧投 AI", "chat_ai": "慧投 AI 问答",
    "advisor": "生成投顾建议", "broker_refresh": "手动刷新研报", "industry_refresh": "手动同步行业配置",
}


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def prune(db):
    db.execute(delete(UsageEvent).where(UsageEvent.occurred_at < utc_now() - timedelta(days=RETENTION_DAYS)))
    db.commit()


async def prune_expired():
    def cleanup():
        with SessionLocal() as db:
            prune(db)
    try:
        await run_in_threadpool(cleanup)
    except Exception:
        logger.warning("Usage log retention cleanup failed")


def device_label(agent):
    agent = agent.lower()
    os_name = next((label for key, label in (
        ("android", "Android"), ("iphone", "iOS"), ("ipad", "iPadOS"),
        ("windows", "Windows"), ("mac os", "macOS"), ("linux", "Linux"),
    ) if key in agent), "未知系统")
    browser = next((label for key, label in (
        ("micromessenger", "微信"), ("edg", "Edge"), ("firefox", "Firefox"),
        ("crios", "Chrome"), ("chrome", "Chrome"), ("safari", "Safari"),
    ) if key in agent), "未知浏览器")
    return f"{os_name} · {browser}"


def record(request: Request, action, **fields):
    identity = getattr(request.state, "lumina_identity", None)
    if identity is None:
        return
    try:
        with SessionLocal() as db:
            # Request.client is interpreted by the ASGI server's trusted proxy settings.
            try:
                fields["ip"] = str(ipaddress.ip_address(request.client.host)) if request.client else None
            except ValueError:
                fields["ip"] = None
            db.add(UsageEvent(occurred_at=utc_now(), action=action, account=identity.username,
                              owner_key=identity.owner_key, **fields))
            db.commit()
    except Exception:
        logger.warning("Could not record usage event %s", action)


OPERATIONS = {
    ("GET", "/api/v1/workspace"): "home",
    ("GET", "/api/v1/reports/{symbol}"): "report",
    ("POST", "/api/v1/holdings"): "holding_add",
    ("PUT", "/api/v1/holdings/{stock_id}"): "holding_edit",
    ("DELETE", "/api/v1/holdings/{stock_id}"): "holding_delete",
    ("GET", "/api/workspace"): "home",
    ("GET", "/chat/api/history"): "chat_view",
    ("GET", "/diagnosis/report/{symbol}"): "report",
    ("POST", "/portfolio/add"): "holding_add",
    ("POST", "/portfolio/edit/{stock_id}"): "holding_edit",
    ("POST", "/portfolio/delete/{stock_id}"): "holding_delete",
    ("POST", "/portfolio/diagnosis"): "portfolio_diagnosis",
    ("POST", "/chat/api/send_stream"): "chat_ai",
    ("POST", "/diagnosis/api/report-ai/ask/{symbol}"): "report_ai",
    ("POST", "/diagnosis/api/report-ai/ask-stream/{symbol}"): "report_ai",
    ("POST", "/diagnosis/api/report-ai/customer-communication/{symbol}"): "advisor",
    ("GET", "/diagnosis/api/report-ai/broker-reports/{symbol}"): "broker_refresh",
    ("POST", "/diagnosis/api/report-ai/market-swap/{symbol}"): "industry_refresh",
}
MANUAL = {"advisor", "broker_refresh", "industry_refresh"}
PAGE_VIEWS = {"home", "chat_view", "report"}


class UsageMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope)
        start = time.monotonic()
        action = None
        status = 0
        body = b""
        content_type = b""
        result = None
        complete = False

        async def observe(message):
            nonlocal action, status, body, content_type, result, complete
            if message["type"] == "http.response.start":
                status = message["status"]
                route = getattr(scope.get("route"), "path", None)
                action = OPERATIONS.get((request.method, route))
                if action in MANUAL and request.query_params.get("refresh") != "true":
                    action = None
                if action and action not in PAGE_VIEWS:
                    content_type = dict(message.get("headers", [])).get(b"content-type", b"")
            elif message["type"] == "http.response.body" and action:
                complete = not message.get("more_body", False)
                if b"ndjson" in content_type:
                    lines = (body + message.get("body", b"")).split(b"\n")
                    body = lines.pop()
                    if len(body) > 262144:
                        body = b""
                    for line in lines:
                        event = read_object(line).get("type")
                        if event == "error":
                            result = "failed"
                        elif event == "done" and result is None:
                            result = "success"
                elif b"application/json" in content_type and len(body) < 262144:
                    body += message.get("body", b"")[:262145 - len(body)]
            await send(message)

        try:
            await self.app(scope, receive, observe)
        finally:
            if action and status not in (401, 403) and (action not in PAGE_VIEWS or status == 200):
                if not complete and b"ndjson" in content_type:
                    result = "interrupted"
                elif status >= 400 or read_object(body).get("ok") is False:
                    result = "failed"
                elif result is None:
                    result = "interrupted" if b"ndjson" in content_type else "success"
                result = getattr(request.state, "usage_result", result)
                symbol = str(scope.get("path_params", {}).get("symbol")
                             or getattr(request.state, "usage_symbol", "")).strip().upper()
                visit = request.headers.get("x-report-visit", "")
                await run_in_threadpool(
                    record, request, action,
                    symbol=symbol if SYMBOL.fullmatch(symbol) else None,
                    visit_id=visit if VISIT.fullmatch(visit) else None,
                    result=result if action not in PAGE_VIEWS else None,
                    duration_ms=int((time.monotonic() - start) * 1000) if action not in PAGE_VIEWS else None,
                )


def read_object(data):
    try:
        value = json.loads(data)
        return value if isinstance(value, dict) else {}
    except (ValueError, UnicodeError):
        return {}
