from datetime import timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request

from app.auth import LuminaIdentity
from app.models import Base, UsageEvent
from app.routers.usage import summarize
from app.services import usage_tracking as usage


def test_usage_events_are_attributed_to_the_trusted_identity(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    monkeypatch.setattr(usage, "SessionLocal", sessions)
    request = Request({"type": "http", "headers": [], "client": ("127.0.0.1", 1234)})
    usage.record(request, "home")
    request.state.lumina_identity = LuminaIdentity(5, 5147483649, "投顾")
    usage.record(request, "home")
    usage.record(request, "report", symbol="600519.SH", visit_id="a" * 32)
    usage.record(request, "section", symbol="600519.SH", visit_id="a" * 32, section="broker-view")
    usage.record(request, "report_ai", symbol="600519.SH", visit_id="a" * 32, result="success")
    with sessions() as db:
        rows = db.scalars(select(UsageEvent).order_by(UsageEvent.id)).all()
        assert len(rows) == 4
        assert {row.owner_key for row in rows} == {"5:5147483649"}
        assert {row.account for row in rows} == {"投顾"}
        assert summarize(rows, usage.utc_now())["funnel"] == [1, 1, 1]
        rows[0].occurred_at = usage.utc_now() - timedelta(days=91)
        db.commit()
        usage.prune(db)
        assert len(db.scalars(select(UsageEvent)).all()) == 3
