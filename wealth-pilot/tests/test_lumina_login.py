"""The Wealth Pilot service accepts Gateway identities without a local account."""
import base64
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
from app import auth
from app.models import Base, Diagnosis, InvestorPreferences, Stock, get_db
from app.routers import chat, diagnosis, feedback, fund, portfolio, strategy
from app.services import report_data_service, usage_tracking, vsignals_service

PROXY_KEY = "proxy-key-used-only-in-wealth-pilot-tests"


@pytest.fixture
def database(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    assert "wealth_users" not in inspect(engine).get_table_names()
    sessions = sessionmaker(bind=engine)
    monkeypatch.setattr(main, "WEALTH_PILOT_PROXY_KEY", PROXY_KEY)
    monkeypatch.setattr(main, "WEALTH_PILOT_TENANT_ID", 5)
    for module in (auth, usage_tracking):
        monkeypatch.setattr(module, "SessionLocal", sessions)
    monkeypatch.setattr(main, "get_quote", lambda _: None)

    def use_test_db():
        with sessions() as db:
            yield db

    for module in (main, diagnosis, feedback, fund, portfolio, strategy):
        monkeypatch.setattr(module, "get_db", use_test_db)
    main.app.dependency_overrides[get_db] = use_test_db
    try:
        yield sessions
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()


def trusted_client(user_id=17, tenant_id=5):
    return TestClient(main.app, headers={
        "X-Wealth-Proxy-Key": PROXY_KEY, "X-Tenant-Id": str(tenant_id), "X-User-Id": str(user_id),
        "X-Wealth-Username": base64.b64encode("投顾".encode()).decode(),
    })


def test_direct_headers_and_old_cookie_are_rejected(database):
    direct = TestClient(main.app, headers={"X-Tenant-Id": "5", "X-User-Id": "17"})
    direct.cookies.set("stockpit_token", "old-cookie")
    assert direct.get("/api/workspace").status_code == 401
    invalid_tenant = trusted_client(tenant_id=6)
    assert invalid_tenant.get("/api/workspace").status_code == 403
    assert trusted_client().post("/auth/lumina").status_code == 404


def test_gateway_exposes_only_registered_endpoints_for_each_entry_point(database):
    client = trusted_client()
    ui = {"X-Wealth-Pilot-Ui": "true"}

    assert TestClient(main.app).get("/health").status_code == 200
    for path in ("/", "/chat", "/health", "/static/css/report-redesign.css", "/profile/"):
        assert client.get(path).status_code == 404, path
    for path in ("/health", "/docs", "/static/unknown/report-redesign.css", "/api/workspace%2F"):
        assert client.get(path, headers=ui, follow_redirects=False).status_code == 404, path

    assert client.head("/static/css/report-redesign.css", headers=ui).status_code == 200
    assert client.get("/profile/", headers=ui).status_code == 200
    assert client.post("/api/workspace", headers=ui).status_code == 404
    assert client.post("/portfolio/delete/not-an-id", headers=ui).status_code == 404
    assert client.get("/api/quote/600519/SH", headers=ui).status_code == 404


def test_first_request_without_an_account_and_holdings_isolation(database):
    account = trusted_client(5147483649)
    response = account.get("/api/workspace")
    assert response.json()["data"]["username"] == "投顾"
    assert "set-cookie" not in response.headers
    assert not response.json()["data"]["stocks"]
    with database() as db:
        assert db.query(InvestorPreferences).count() == 0
    assert account.post("/portfolio/add", data={"symbol": "600519.SH", "quantity": "5"}).json()["ok"]
    with database.begin() as db:
        holding = db.query(Stock).one()
        assert holding.owner_key == "5:5147483649"
        stock_id = holding.id
        db.add(Stock(owner_key="6:5147483649", symbol="300308.SZ"))
    assert trusted_client(18).post(f"/portfolio/delete/{stock_id}").status_code == 404
    assert [stock["symbol"] for stock in account.get("/api/workspace").json()["data"]["stocks"]] == ["600519.SH"]
    assert account.post("/portfolio/customer-profile", json={"risk_preference": "进取"}).json()["ok"]
    assert account.get("/profile").json()["data"]["risk_preference"] == "进取"
    assert trusted_client(18).get("/profile").json()["data"]["risk_preference"] == "稳健"


def test_same_symbol_report_cache_stays_with_owner(database, monkeypatch):
    with database.begin() as db:
        for user_id in (1, 2):
            db.add(Diagnosis(owner_key=f"5:{user_id}", symbol="600519.SH",
                             detail_json=json.dumps({"report_facts": {"market_snapshot": {"name": f"owner-{user_id}"}}})))
    monkeypatch.setattr("app.services.broker_research_service.fetch_broker_reports",
                        lambda symbol, name, refresh=False: {"name": name})
    url = "/diagnosis/api/report-ai/broker-reports/600519.SH"
    assert trusted_client(1).get(url).json()["data"] == {"name": "600519.SH"}
    with database() as db:
        own, other = db.query(Diagnosis).order_by(Diagnosis.owner_key).all()
        assert json.loads(own.detail_json)["report_facts"] == {
            "market_snapshot": {"name": "owner-1"}, "broker_reports": {"name": "600519.SH"},
        }
        assert "broker_reports" not in json.loads(other.detail_json)["report_facts"]


def test_chat_stream_uses_gateway_identity(database, monkeypatch):
    def stream(user, message, _db):
        assert user.owner_key == "5:17"
        assert message == "测试提问"
        yield '{"type":"chunk","text":"回答"}\n'

    monkeypatch.setattr(chat, "chat_stream", stream)
    monkeypatch.setattr(chat, "get_db", lambda: iter([database()]))
    response = trusted_client().post("/chat/api/send_stream", json={"message": "测试提问"})
    assert response.headers["content-type"].startswith("application/x-ndjson")
    assert response.json()["text"] == "回答"



def test_workspace_iframe_uses_original_template_and_assets(database):
    client = trusted_client()
    headers = {"X-Wealth-Pilot-Ui": "true"}
    home = client.get("/", headers=headers)
    assert home.status_code == 200
    assert home.headers["content-type"].startswith("text/html")
    assert home.headers["x-frame-options"] == "SAMEORIGIN"
    assert 'class="topbar"' not in home.text
    assert 'class="crumb"' not in home.text
    assert "客户持仓分析" in home.text
    assert client.get("/api/workspace", headers=headers).json()["ok"]

    css = client.get("/static/css/report-redesign.css", headers=headers)
    assert css.status_code == 200
    assert css.headers["content-type"].startswith("text/css")
    assert ".report-redesign" in css.text
    assert TestClient(main.app).get("/static/css/report-redesign.css").status_code == 401

    saved = client.post("/portfolio/add", headers={**headers, "Sec-Fetch-Mode": "navigate"},
                        data={"symbol": "600519.SH"}, follow_redirects=False)
    assert saved.status_code == 303
    assert saved.headers["location"] == "/wealth-advisor/api/wealth-pilot/ui/"
    assert "600519.SH" in client.get("/", headers=headers).text

    for page in ("/chat", "/profile", "/fund", "/strategy", "/feedback", "/admin/usage"):
        response = client.get(page, headers=headers)
        assert response.status_code == 200, page
        assert response.headers["content-type"].startswith("text/html"), page


def test_workspace_iframe_renders_original_report(database, monkeypatch):
    monkeypatch.setattr(vsignals_service, "get_quote", lambda _symbol: {})
    monkeypatch.setattr(vsignals_service, "get_eastmoney_market_facts", lambda _symbol: {})
    monkeypatch.setattr(report_data_service, "fetch_vsignals_radar_scores", lambda _symbol: [50] * 6)

    client = trusted_client()
    report = client.get("/diagnosis/report/600519.SH", headers={"X-Wealth-Pilot-Ui": "true"})
    assert report.status_code == 200
    assert report.headers["content-type"].startswith("text/html")
    assert "/wealth-advisor/api/wealth-pilot/ui/static/css/report-redesign.css" in report.text
    assert 'class="vs-topbar"' not in report.text
    assert 'id="sectionNav"' in report.text
    assert client.get("/diagnosis/report/600519.SH").json()["ok"]
    url = "/api/v1/reports/600519.SH"
    assert client.get(url, headers={"X-Wealth-Pilot-Ui": "true"}).status_code == 404
    snapshot = client.get(url).json()["data"]
    assert snapshot["symbol"] == "600519.SH"
    assert "diag" not in snapshot and "stock" not in snapshot
    assert client.get("/api/v1/reports/invalid").status_code == 422


def test_native_holdings_round_trip_and_access_boundaries(database, monkeypatch):
    client = trusted_client()
    ui = {"X-Wealth-Pilot-Ui": "true"}
    path = "/api/v1/holdings"
    item = {"symbol": "600519.SH", "quantity": 100, "cost_price": 10, "buy_date": "2026-01-01"}
    assert client.post(path, json=item, headers=ui).status_code == 404
    assert client.post(path, json={**item, "quantity": -1}).status_code == 422
    assert client.post(path, json={**item, "owner_key": "5:99"}).status_code == 422
    assert client.post(path, json=item).json()["ok"]
    assert client.post(path, json={**item, "quantity": 1}).status_code == 409
    monkeypatch.setattr(main, "get_quote", lambda _: {"price": 12})
    result = client.get("/api/v1/workspace")
    assert result.headers["cache-control"] == "private, no-store"
    holding, = result.json()["data"]["holdings"]
    assert "owner_key" not in holding
    assert holding["market_value"] == 1200
    assert holding["pnl_pct"] == 20
    assert trusted_client(18).get("/api/v1/workspace").json()["data"]["holdings"] == []
    url = f"{path}/{holding['id']}"
    update = {"quantity": 30, "cost_price": 11}
    assert trusted_client(18).put(url, json=update).status_code == 404
    assert trusted_client(18).delete(url).status_code == 404
    assert client.put(url, json=update).json()["ok"]
    assert client.get("/api/workspace").json()["data"]["stocks"][0]["quantity"] == 30
    assert client.get("/api/v1/workspace").json()["data"]["holdings"][0]["buy_date"] is None
    assert client.delete(url).json()["ok"]
    assert client.get("/api/v1/workspace").json()["data"]["holdings"] == []
