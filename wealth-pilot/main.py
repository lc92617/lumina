"""StockPit — 个人自选股智能诊断 H5 应用 (POC)
纯 Python 单体架构：FastAPI + Jinja2 SSR + ECharts CDN + MySQL + Redis 读缓存
"""
from __future__ import annotations
import asyncio
from contextlib import asynccontextmanager, suppress
import json
import hmac
from urllib.parse import urlencode
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request, Depends
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

import config
from app.config import WEALTH_PILOT_PROXY_KEY, WEALTH_PILOT_TENANT_ID
from app.gateway_routes import GatewayRoute, GatewayUiRoute, is_gateway_route
from app.models import init_db, Stock, Diagnosis, get_db
from app.pages import render_page
from app.auth import LuminaUser, read_gateway_identity, require_user
from app.routers import portfolio, diagnosis, chat, strategy, profile, feedback, fund
from app.routers import usage, pilot_api
from app.services.usage_tracking import UsageMiddleware, prune_expired
from app.services.vsignals_service import search_stocks, get_stock_info, get_quote

# ── 应用初始化 ──────────────────────────────────
async def usage_retention():
    while True:
        await prune_expired()
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(app):
    init_db()
    cleanup = asyncio.create_task(usage_retention())
    try:
        yield
    finally:
        cleanup.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup


app = FastAPI(title="StockPit", version="0.3.0", lifespan=lifespan, openapi_url=None)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
gateway_router = APIRouter(route_class=GatewayRoute)
ui_router = APIRouter(route_class=GatewayUiRoute)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.middleware("http")
async def verify_wealth_pilot_request(request: Request, call_next):
    key = request.headers.get("x-wealth-proxy-key")
    if key is None and request.method == "GET" and request.url.path == "/health":
        return await call_next(request)
    key = key or ""
    if len(WEALTH_PILOT_PROXY_KEY) < 32 or not hmac.compare_digest(key.encode(), WEALTH_PILOT_PROXY_KEY.encode()):
        return JSONResponse({"detail": "需要通过 Lumina Gateway 访问"}, status_code=401)
    identity = read_gateway_identity(request)
    if identity is None or identity.tenant_id != WEALTH_PILOT_TENANT_ID:
        return JSONResponse({"detail": "Lumina 身份无效"}, status_code=403)
    request.state.lumina_identity = identity
    request.state.pilot_ui = request.headers.get("x-wealth-pilot-ui") == "true"
    if not is_gateway_route(app.routes, request.scope, request.state.pilot_ui):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    if request.state.pilot_ui:
        root_path = "/wealth-advisor/api/wealth-pilot/ui"
        request.scope["root_path"] = root_path
        request.scope["path"] = root_path + request.scope["path"]
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "private, no-store")
    if request.state.pilot_ui:
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
    return response


app.add_middleware(UsageMiddleware)


# 路由注册
app.include_router(usage.router)
app.include_router(portfolio.router)
app.include_router(diagnosis.router)
app.include_router(chat.router)
app.include_router(chat.ui_router)
app.include_router(strategy.router)
app.include_router(profile.router)
app.include_router(feedback.router)
app.include_router(fund.router)



# ── 页面路由 ────────────────────────────────────

@ui_router.get("/")
@gateway_router.get("/api/workspace")
async def index(request: Request, user: LuminaUser = Depends(require_user)):
    """自选股池首页"""
    context = workspace_data(user)
    if request.state.pilot_ui and request.scope["path"] == request.scope["root_path"] + "/":
        return render_page(request, "index.html", user=user, **context)
    return {"ok": True, "data": context}


@pilot_api.router.get("/workspace")
def workspace(user: LuminaUser = Depends(require_user)):
    data = workspace_data(user)
    quotes = data.pop("quotes")
    diagnoses = data.pop("diagnoses")
    data["holdings"] = [
        pilot_api.holding_data(stock, quotes[stock.symbol], diagnoses.get(stock.symbol))
        for stock in data.pop("stocks")
    ]
    return {"ok": True, "data": data}


def workspace_data(user: LuminaUser):
    db: Session = next(get_db())
    try:
        stocks = db.query(Stock).filter(Stock.owner_key == user.owner_key).all()

        # 获取最新诊断
        diagnoses = {}
        for s in stocks:
            d = db.query(Diagnosis).filter(
                Diagnosis.owner_key == user.owner_key, Diagnosis.symbol == s.symbol
            ).order_by(Diagnosis.created_at.desc()).first()
            if d:
                diagnoses[s.symbol] = d

        # 批量获取行情 (VSignals) + 计算资产占比
        quotes = {}
        total_asset = 0.0
        for s in stocks:
            # 初始化默认值防止 Jinja2 渲染报错
            s._shadow_pnl = None
            s._shadow_detail_dict = {}
            s._market_value = 0
            s._cost_value = 0
            s._pnl_pct = 0
            try:
                q = get_quote(s.symbol)
                if q and q.get("price"):
                    quotes[s.symbol] = {
                        "price": q["price"],
                        "change_pct": q.get("change_pct", 0),
                        "pe": q.get("pe"),
                        "market_cap": q.get("market_cap"),
                        "date": q.get("date"),
                        "quote_source": q.get("quote_source"),
                        "is_previous_close": bool(
                            q.get("is_previous_close")
                            or (
                                q.get("date")
                                and str(q.get("date")) < datetime.now().strftime("%Y-%m-%d")
                            )
                        ),
                    }
                    # 影子账户收益计算
                    if s.shadow_active and s.shadow_symbol and s.shadow_cost_price:
                        shadow_q = get_quote(s.shadow_symbol) if s.shadow_symbol != s.symbol else q
                        if shadow_q and shadow_q.get("price"):
                            s._shadow_price = shadow_q["price"]
                            s._shadow_pnl = (s._shadow_price - s.shadow_cost_price) / s.shadow_cost_price * 100
                            
                        # 解析影子参数供前端渲染
                        if s.shadow_detail:
                            try:
                                s._shadow_detail_dict = json.loads(s.shadow_detail)
                            except:
                                pass
                            
                    # 计算持仓市值
                    if s.quantity is not None and q.get("price") is not None:
                        s._market_value = q["price"] * s.quantity
                        s._cost_value = (s.cost_price or 0) * s.quantity
                        # 计算盈亏比例，处理成本为负或为零的情况
                        cost = s.cost_price or 0
                        if cost > 0:
                            s._pnl_pct = (q["price"] - cost) / cost * 100
                        elif cost < 0:
                            # 成本为负（已回本），盈亏比例使用绝对值计算以保持逻辑正向
                            s._pnl_pct = (q["price"] - cost) / abs(cost) * 100
                        else:
                            # 成本为 0
                            s._pnl_pct = 100.0 if q["price"] > 0 else 0.0
                        total_asset += s._market_value
                    else:
                        s._market_value = 0
                        s._cost_value = 0
                        s._pnl_pct = 0
                else:
                    quotes[s.symbol] = {"price": None, "change_pct": None}
                    s._market_value = 0
                    s._cost_value = 0
                    s._pnl_pct = 0
            except Exception:
                quotes[s.symbol] = {"price": None, "change_pct": None}
                s._market_value = 0
                s._cost_value = 0
                s._pnl_pct = 0

        # 计算每只股票的资产占比 (只占总资产比例)
        total_stock_value = total_asset
        total_cost_value = sum((getattr(s, '_cost_value', 0) or 0) for s in stocks)
        cash_balance = user.cash_balance or 0.0
        real_total_asset = total_stock_value + cash_balance
        position_ratio = (total_stock_value / real_total_asset * 100) if real_total_asset > 0 else 0
        total_pnl = total_stock_value - total_cost_value

        for s in stocks:
            s._weight = round(s._market_value / real_total_asset * 100, 1) if real_total_asset > 0 else 0

        try:
            stored_profile = json.loads(user.profile_json or "{}")
        except (TypeError, json.JSONDecodeError):
            stored_profile = {}
        dated_positions = [
            s for s in stocks
            if s.buy_date and (getattr(s, "_market_value", 0) or 0) > 0
        ]
        dated_value = sum(s._market_value for s in dated_positions)
        calculated_holding_days = round(
            sum(max(0, (datetime.utcnow() - s.buy_date).days) * s._market_value for s in dated_positions) / dated_value
            if dated_value > 0 else 0
        )
        average_holding_days = (
            calculated_holding_days
            or int(stored_profile.get("average_holding_days") or 180)
        )
        profitable_count = sum((getattr(s, "_pnl_pct", 0) or 0) > 0 for s in stocks)
        customer_profile = {
            "name": stored_profile.get("customer_name") or (
                "张先生" if (user.nickname or "") in ("", "投资者") else user.nickname
            ),
            "age": stored_profile.get("age") or 45,
            "region": stored_profile.get("region") or "陕西西安",
            "risk_preference": user.risk_preference or "稳健",
            "suitability_rating": stored_profile.get("suitability_rating") or "C3",
            "invest_style": user.invest_style or "波段",
            "average_holding_days": average_holding_days,
            "profitable_rate": round(profitable_count / len(stocks) * 100, 1) if stocks else 0,
        }

        return {
            "stocks": stocks,
            "diagnoses": diagnoses,
            "quotes": quotes,
            "total_asset": real_total_asset,
            "cash_balance": cash_balance,
            "position_ratio": position_ratio,
            "total_pnl": total_pnl,
            "customer_profile": customer_profile,
            "username": user.username,
        }
    finally:
        db.close()


# ── API 路由 ────────────────────────────────────

@gateway_router.get("/api/search")
async def api_search(q: str = ""):
    """股票搜索 API — 对接 VSignals global_search"""
    if len(q.strip()) < 1:
        return {"ok": True, "data": []}
    results = search_stocks(q)
    return {"ok": True, "data": results}


@gateway_router.get("/api/stock-info/{code:pilot_stock}")
async def api_stock_info(code: str):
    """获取股票详情（含申万行业）"""
    info = get_stock_info(code)
    if info:
        return {"ok": True, "data": info}
    return {"ok": False, "error": "未找到"}


@gateway_router.get("/api/quote/{code:pilot_stock}")
def api_quote(code: str):
    """获取股票实时行情 (VSignals)"""
    data = get_quote(code)
    if data:
        return {"ok": True, "data": data}
    return {"ok": False, "error": "无行情数据"}


@gateway_router.get("/api/historical-price/{symbol:pilot_stock}/{date:pilot_date}")
async def get_historical_price(symbol: str, date: str, user: LuminaUser = Depends(require_user)):
    """获取指定日期的未复权收盘价 (腾讯行情)"""
    if not user: return {"ok": False, "error": "未登录"}
    try:
        import urllib.request
        import json
        
        # 转换 symbol 为腾讯格式: 600519.SH -> sh600519, 000001.SZ -> sz000001
        parts = symbol.lower().split('.')
        if len(parts) == 2:
            tq_symbol = parts[1] + parts[0]
        else:
            tq_symbol = symbol.lower()
            
        url = f"{config.TENCENT_KLINE_URL}?param={tq_symbol},day,,,300,"
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            
        kline_data = data.get("data", {}).get(tq_symbol, {}).get("day", [])
        
        # 寻找匹配日期的记录
        # 腾讯格式: [date, open, close, high, low, volume]
        target_row = None
        for row in kline_data:
            if row[0] >= date:
                target_row = row
                break
                
        if target_row:
            return {
                "ok": True, 
                "close": round(float(target_row[2]), 2),
                "open": round(float(target_row[1]), 2),
                "high": round(float(target_row[3]), 2),
                "low": round(float(target_row[4]), 2)
            }
            
        return {"ok": False, "error": "该日期无成交数据"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


app.include_router(pilot_api.router)
app.include_router(gateway_router)
app.include_router(ui_router)


# ── 启动入口 ────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host=config.HOST, port=config.PORT, reload=True)
