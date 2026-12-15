"""Administrator usage dashboard and authenticated browser events."""
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from app.gateway_routes import GatewayRoute
from app.pages import render_page
from app.auth import LuminaUser, require_user
from app.models import UsageEvent, get_db
from app.services.usage_tracking import LABELS, RETENTION_DAYS, SECTIONS, SYMBOL, VISIT, record, utc_now

router = APIRouter(route_class=GatewayRoute)
SHANGHAI = ZoneInfo("Asia/Shanghai")
UTC = ZoneInfo("UTC")
TABS = {"overview": "概览", "users": "用户明细", "features": "功能分析", "sessions": "登录与会话"}
HUMAN_OPERATIONS = {"success": "成功", "failed": "失败", "interrupted": "中断"}


class BrowserEvent(BaseModel):
    action: str = Field(max_length=40)
    symbol: str = Field(default="", max_length=20)
    stock_name: str = Field(default="", max_length=70)
    visit_id: str = Field(default="", max_length=36)
    section: str = Field(default="", max_length=40)


@router.post("/api/usage/event", status_code=204)
def browser_event(request: Request, event: BrowserEvent, user: LuminaUser = Depends(require_user)):
    if event.action == "holding_view":
        record(request, event.action)
    elif (
        event.action in {"report", "section"} and SYMBOL.fullmatch(event.symbol)
        and VISIT.fullmatch(event.visit_id)
        and (event.action == "report" or event.section in SECTIONS)
    ):
        record(request, event.action, symbol=event.symbol, stock_name=event.stock_name.strip(),
               visit_id=event.visit_id, section=event.section if event.action == "section" else None)
    else:
        raise HTTPException(422, "无效的使用事件")
    return Response(status_code=204)


def local_time(value):
    return value.replace(tzinfo=UTC).astimezone(SHANGHAI)


def summarize(rows, now):
    active_users = set()
    days = defaultdict(set)
    report_counts = Counter()
    stock_names = {}
    action_counts = Counter()
    action_users = defaultdict(set)
    action_days = Counter()
    action_day_users = defaultdict(set)
    outcomes = defaultdict(Counter)
    durations = defaultdict(list)
    sessions = {}
    funnel = {}
    latest = {}
    for row in rows:
        day = local_time(row.occurred_at).date().isoformat()
        if row.owner_key and not (row.action == "login" and row.result == "failed"):
            active_users.add(row.owner_key)
            days[day].add(row.owner_key)
            latest[row.account] = row.occurred_at
            if row.session_id:
                key = (row.owner_key, row.session_id)
                session = sessions.setdefault(key, {
                    "account": row.account, "id": row.session_id, "login": None,
                    "last": row.occurred_at, "ip": None, "device": None, "closed": False,
                })
                session["last"] = row.occurred_at
                if row.action == "login":
                    session.update(login=row.occurred_at, ip=row.ip, device=row.device)
                elif row.action == "logout":
                    session["closed"] = True
        if row.action == "report":
            report_counts[row.symbol] += 1
            if row.stock_name:
                stock_names[row.symbol] = row.stock_name
        if row.action not in {"login", "logout", "home"}:
            action_counts[row.action] += 1
            action_users[row.action].add(row.owner_key)
            action_days[(row.action, day)] += 1
            action_day_users[(row.action, day)].add(row.owner_key)
            if row.result:
                outcomes[row.action][row.result] += 1
            if row.result == "success" and row.duration_ms is not None:
                durations[row.action].append(row.duration_ms)
        if row.visit_id and row.owner_key:
            key = (row.owner_key, row.session_id, row.symbol, row.visit_id)
            if row.action == "report":
                funnel.setdefault(key, 1)
            elif row.action == "section" and row.section == "broker-view" and funnel.get(key) == 1:
                funnel[key] = 2
            elif row.action == "report_ai" and funnel.get(key) == 2:
                funnel[key] = 3

    recent = Counter(s["account"] for s in sessions.values()
                     if not s["closed"] and now - timedelta(minutes=15) <= s["last"] <= now)
    for s in sessions.values():
        s["active"] = not s["closed"] and now - timedelta(minutes=15) <= s["last"] <= now
        s["overlap"] = s["active"] and recent[s["account"]] > 1
    return {
        "active_users": len(active_users), "days": days, "reports": sum(report_counts.values()),
        "stocks": [(key, stock_names.get(key), count) for key, count in report_counts.most_common(15)],
        "stock_count": len(report_counts), "action_counts": action_counts,
        "action_users": action_users, "action_days": action_days, "action_day_users": action_day_users,
        "outcomes": outcomes, "durations": durations, "latest": latest,
        "sessions": sorted(sessions.values(), key=lambda s: s["last"], reverse=True),
        "active_sessions": sum(recent.values()),
        "funnel": [sum(stage >= threshold for stage in funnel.values()) for threshold in (1, 2, 3)],
    }


@router.get("/admin/usage", name="usage_dashboard")
def dashboard(
    request: Request, tab: str = "overview", account: str = Query("", max_length=120),
    start: date | None = None, end: date | None = None,
    action: str = Query("", max_length=40), symbol: str = Query("", max_length=20),
    session: str = Query("", max_length=32), page: int = Query(1, ge=1),
    per_page: Literal["20", "50", "100"] = "20",
    feature: str = Query("", max_length=40), feature_day: date | None = None,
    user: LuminaUser = Depends(require_user), db: Session = Depends(get_db),
):
    now = utc_now()
    today = local_time(now).date()
    end = min(end or today, today)
    earliest = today - timedelta(days=89)
    if end < earliest or tab not in TABS:
        raise HTTPException(422, "请选择最近 90 天内有效的日期范围和页签")
    start = max(start or end - timedelta(days=6), earliest)
    if start > end:
        raise HTTPException(422, "开始日期不得晚于结束日期")
    begin_utc = datetime.combine(start, time.min, SHANGHAI).astimezone(UTC).replace(tzinfo=None)
    end_utc = datetime.combine(end + timedelta(days=1), time.min, SHANGHAI).astimezone(UTC).replace(tzinfo=None)
    table = select(UsageEvent).where(UsageEvent.occurred_at >= begin_utc, UsageEvent.occurred_at < end_utc)
    if account.strip():
        table = table.where(func.lower(UsageEvent.account) == account.strip().lower())
    stats = summarize(db.scalars(table.order_by(UsageEvent.occurred_at, UsageEvent.id)
                                 .execution_options(yield_per=500)), now)
    feature_users = []
    feature_ips = defaultdict(list)
    if tab == "features" and feature:
        if feature not in LABELS or feature in {"home", "login", "logout"}:
            raise HTTPException(422, "请选择有效的功能")
        if feature_day and not start <= feature_day <= end:
            raise HTTPException(422, "查看日期须在当前统计范围内")
        events = table.where(UsageEvent.action == feature, UsageEvent.owner_key.is_not(None))
        if feature_day:
            day_start = datetime.combine(feature_day, time.min, SHANGHAI).astimezone(UTC).replace(tzinfo=None)
            events = events.where(UsageEvent.occurred_at >= day_start,
                                  UsageEvent.occurred_at < day_start + timedelta(days=1))
        events = events.subquery()
        name = func.max(events.c.account).label("account")
        count = func.count().label("event_count")
        feature_users = db.execute(
            select(events.c.owner_key, name, count, func.max(events.c.occurred_at).label("last_seen"))
            .select_from(events)
            .group_by(events.c.owner_key).order_by(count.desc(), name)
        ).all()
        participating_sessions = select(events.c.owner_key, events.c.session_id).where(
            events.c.session_id.is_not(None)
        ).distinct().subquery()
        login_ips = select(participating_sessions.c.owner_key, UsageEvent.ip).join(
            UsageEvent, (UsageEvent.owner_key == participating_sessions.c.owner_key)
            & (UsageEvent.session_id == participating_sessions.c.session_id),
        ).where(
            UsageEvent.action == "login", UsageEvent.result == "success",
            UsageEvent.ip.is_not(None),
            UsageEvent.occurred_at >= now - timedelta(days=RETENTION_DAYS),
        ).distinct().order_by(UsageEvent.ip)
        for owner_key, ip in db.execute(login_ips):
            feature_ips[owner_key].append(ip)
    if tab == "sessions":
        missing = {s["id"]: s for s in stats["sessions"] if s["login"] is None and s["active"]}
        if missing:
            older_logins = select(UsageEvent).where(
                UsageEvent.action == "login", UsageEvent.result == "success",
                UsageEvent.occurred_at >= now - timedelta(days=RETENTION_DAYS),
                UsageEvent.occurred_at < begin_utc,
            )
            for row in db.scalars(older_logins.execution_options(yield_per=500)):
                if row.session_id in missing:
                    missing[row.session_id].update(login=row.occurred_at, ip=row.ip, device=row.device)
    queries = table.where(UsageEvent.action == "login" if tab == "sessions" else UsageEvent.action != "login")
    if tab == "users":
        if action:
            queries = queries.where(UsageEvent.action == action)
        if symbol:
            queries = queries.where(UsageEvent.symbol == symbol.strip().upper())
        if session:
            queries = queries.where(UsageEvent.session_id == session)
    rows = []
    total = 0
    page_count = 1
    offset = 0
    page_size = int(per_page)
    if tab in {"users", "sessions"}:
        total = db.scalar(select(func.count()).select_from(
            queries.with_only_columns(UsageEvent.id).subquery()
        ))
        page_count = max(1, (total + page_size - 1) // page_size)
        page = min(page, page_count)
        offset = (page - 1) * page_size
        rows = list(db.scalars(queries.order_by(UsageEvent.occurred_at.desc(), UsageEvent.id.desc())
                               .offset(offset).limit(page_size)))
    historical_ips = {}
    if tab == "users":
        missing_ips = {(row.owner_key, row.session_id) for row in rows
                       if not row.ip and row.owner_key and row.session_id}
        if missing_ips:
            logins = select(UsageEvent.owner_key, UsageEvent.session_id, UsageEvent.ip).where(
                UsageEvent.action == "login", UsageEvent.result == "success",
                UsageEvent.ip.is_not(None),
                UsageEvent.occurred_at >= now - timedelta(days=RETENTION_DAYS),
                tuple_(UsageEvent.owner_key, UsageEvent.session_id).in_(missing_ips),
            ).order_by(UsageEvent.occurred_at, UsageEvent.id)
            historical_ips = {(owner_key, session_id): ip for owner_key, session_id, ip in db.execute(logins)}
    login_table = table.where(UsageEvent.action == "login").subquery()
    login_counts = dict(db.execute(select(login_table.c.result, func.count()).group_by(login_table.c.result)).all())
    accounts = list(db.scalars(select(UsageEvent.account).where(UsageEvent.account.is_not(None)).distinct().order_by(UsageEvent.account)))
    calendar = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
    if getattr(request.state, "pilot_ui", False):
        return render_page(
            request, "usage_dashboard.html",
            tab=tab, tabs=TABS, account=account, accounts=accounts,
            stats=stats, days=calendar, rows=rows, page=page, page_count=page_count,
            page_size=page_size, total=total, offset=offset,
            start=start, end=end, today=today, action=action, symbol=symbol,
            feature=feature if tab == "features" else "", feature_day=feature_day,
            feature_users=feature_users, feature_ips=feature_ips, historical_ips=historical_ips,
            session_last={item["id"]: item["last"] for item in stats["sessions"]},
            session_filter=session, labels=LABELS, sections=SECTIONS,
            operations=HUMAN_OPERATIONS, local_time=local_time, login_counts=login_counts,
        )
    return {"ok": True, "data": {
        "active_users": stats["active_users"], "reports": stats["reports"],
        "stocks": stats["stocks"], "action_counts": stats["action_counts"],
        "actions": LABELS, "accounts": accounts, "total": total,
        "rows": [{"account": row.account, "action": row.action, "symbol": row.symbol,
                  "result": row.result, "occurred_at": local_time(row.occurred_at)}
                 for row in rows],
        "features": [{"account": person, "count": count, "last_seen": local_time(last_seen)}
                     for _, person, count, last_seen in feature_users],
    }}
