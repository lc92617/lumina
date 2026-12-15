"""Ownership-scoped portfolio writes shared by form and JSON routes."""
from datetime import date, datetime

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.config import MAX_STOCKS
from app.models import Stock


def parse_date(value: str | None) -> datetime | None:
    try:
        return datetime.strptime(value, "%Y-%m-%d") if value else None
    except ValueError:
        return None


def add(db: Session, owner: str, symbol: str, name: str, industry: str, tags: str,
        quantity: int, cost_price: float, buy_date: date | None, *, replace: bool = False):
    stock = db.query(Stock).filter_by(owner_key=owner, symbol=symbol).first()
    if stock is not None:
        if not replace:
            raise HTTPException(409, "已有该标的，请在持仓明细中调整")
        stock.name = name or stock.name
        stock.industry = industry or stock.industry
        stock.tags = tags or stock.tags
    else:
        if db.query(Stock).filter_by(owner_key=owner).count() >= MAX_STOCKS:
            return {"ok": False, "error": f"自选股上限 {MAX_STOCKS} 只"}
        stock = Stock(owner_key=owner, symbol=symbol, name=name, industry=industry, tags=tags)
        db.add(stock)
    stock.quantity = quantity
    stock.cost_price = cost_price
    if buy_date:
        stock.buy_date = datetime.combine(buy_date, datetime.min.time())
    db.commit()
    return {"ok": True}


def owned(db: Session, owner: str, stock_id: int) -> Stock | None:
    return db.query(Stock).filter_by(owner_key=owner, id=stock_id).first()


def update(db: Session, stock: Stock, quantity: int, cost_price: float, tags: str,
           buy_date: date | None, *, keep_date: bool = False):
    stock.quantity = quantity
    stock.cost_price = cost_price
    stock.tags = tags
    if not keep_date:
        stock.buy_date = datetime.combine(buy_date, datetime.min.time()) if buy_date else None
    db.commit()


def remove(db: Session, stock: Stock):
    db.delete(stock)
    db.commit()
