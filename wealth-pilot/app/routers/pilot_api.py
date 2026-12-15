"""JSON-only routes for the native Lumina client."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.auth import LuminaUser, require_user
from app.gateway_routes import GatewayApiRoute
from sqlalchemy.orm import Session
from app.models import get_db, Stock
from app.services import holdings
from app.services.usage_tracking import SYMBOL

router = APIRouter(prefix="/api/v1", route_class=GatewayApiRoute)


class Position(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    quantity: int = Field(ge=0, le=2_147_483_647)
    cost_price: float
    tags: str = Field(default="", max_length=200)
    buy_date: date | None = None


class NewPosition(Position):
    symbol: str = Field(pattern=f"^{SYMBOL.pattern}$")
    name: str = Field(default="", max_length=60)
    industry: str = Field(default="", max_length=60)


def current_holding(stock_id: int, request: Request, user: LuminaUser = Depends(require_user),
                    db: Session = Depends(get_db)) -> Stock:
    stock = holdings.owned(db, user.owner_key, stock_id)
    if stock is None:
        raise HTTPException(404, "记录不存在")
    request.state.usage_symbol = stock.symbol
    return stock


@router.post("/holdings")
def save_position(payload: NewPosition, request: Request, user: LuminaUser = Depends(require_user),
                  db: Session = Depends(get_db)):
    request.state.usage_symbol = payload.symbol
    return holdings.add(db, user.owner_key, **payload.model_dump())


@router.put("/holdings/{stock_id:int}")
def change_position(payload: Position, stock: Stock = Depends(current_holding),
                    db: Session = Depends(get_db)):
    holdings.update(db, stock, **payload.model_dump())
    return {"ok": True}


@router.delete("/holdings/{stock_id:int}")
def remove_position(stock: Stock = Depends(current_holding), db: Session = Depends(get_db)):
    holdings.remove(db, stock)
    return {"ok": True}


def holding_data(stock, quote, diagnosis):
    """Project public fields only, without ORM internals or report caches."""
    return {
        "id": stock.id, "symbol": stock.symbol, "name": stock.name,
        "industry": stock.industry, "quantity": stock.quantity, "cost_price": stock.cost_price,
        "buy_date": stock.buy_date.date() if stock.buy_date else None, "tags": stock.tags,
        "quote": quote, "weight": stock._weight,
        "market_value": stock._market_value if quote.get("price") is not None else None,
        "pnl_pct": stock._pnl_pct if quote.get("price") is not None else None,
        "score": diagnosis.total_score if diagnosis else None,
        "suggestion": diagnosis.suggestion if diagnosis else None,
        "shadow": {
            "active": stock.shadow_active, "symbol": stock.shadow_symbol,
            "type": stock.shadow_plan_type, "pnl": stock._shadow_pnl,
            "detail": stock._shadow_detail_dict,
        },
    }
