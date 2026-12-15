import random
from datetime import datetime, timedelta
from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.gateway_routes import GatewayRoute
from app.models import get_db, Stock, Transaction, get_or_create_preferences
from app.pages import render_page
from app.auth import LuminaUser, require_user

router = APIRouter(route_class=GatewayRoute, prefix="/fund", tags=["资金与流水"])

@router.get("")
@router.get("/")
async def fund_page(request: Request, user: LuminaUser = Depends(require_user)):
    """展示资金流水页面"""
    db: Session = next(get_db())
    try:
        transactions = db.query(Transaction).filter(Transaction.owner_key == user.owner_key).order_by(Transaction.created_at.desc()).all()
        if getattr(request.state, "pilot_ui", False):
            return render_page(request, "fund.html", user=user, transactions=transactions)
        return {"ok": True, "data": {"transactions": transactions, "cash_balance": user.cash_balance}}
    finally:
        db.close()

@router.post("/mock_trades")
async def generate_mock_trades(user: LuminaUser = Depends(require_user)):
    """根据用户的现有持仓自动生成逼真的历史交易流水（用于演示目的）"""
    db: Session = next(get_db())
    try:
        # 1. 检查是否已经生成过
        existing = db.query(Transaction).filter(Transaction.owner_key == user.owner_key).count()
        if existing > 0:
            return JSONResponse(status_code=400, content={"ok": False, "error": "已经存在流水记录，为避免重复叠加暂不生成。你可以在数据库清空 transactions 表后再试。"})

        # 2. 生成一笔初始入金流水
        now = datetime.utcnow()
        t_deposit = Transaction(
            owner_key=user.owner_key,
            tx_type="入金",
            amount=user.cash_balance or 100000.0,
            created_at=now - timedelta(days=90) # 假设 3 个月前入金
        )
        db.add(t_deposit)

        # 3. 为当前的每只股票生成建仓/加仓/卖出等流水
        stocks = db.query(Stock).filter(Stock.owner_key == user.owner_key).all()
        
        for s in stocks:
            if not s.quantity or not s.cost_price:
                continue
                
            # 随机拆分建仓次数 (1次或2次)
            buy_times = random.randint(1, 2)
            total_qty = s.quantity
            
            qty1 = total_qty // buy_times
            qty2 = total_qty - qty1
            
            # 第一笔买入 (1~2个月前)
            days_ago_1 = random.randint(30, 60)
            price1 = round(s.cost_price * random.uniform(0.95, 1.05), 2)
            db.add(Transaction(
                owner_key=user.owner_key,
                tx_type="买入",
                symbol=s.symbol,
                amount=-(price1 * qty1),
                price=price1,
                quantity=qty1,
                created_at=now - timedelta(days=days_ago_1, hours=random.randint(1,8))
            ))
            
            # 也许有过一次短线抛出和接回 (刷一点流水)
            if random.random() > 0.5:
                trade_day = days_ago_1 - random.randint(5, 15)
                sell_price = round(price1 * random.uniform(0.98, 1.05), 2)
                db.add(Transaction(
                    owner_key=user.owner_key,
                    tx_type="卖出",
                    symbol=s.symbol,
                    amount=(sell_price * qty1),
                    price=sell_price,
                    quantity=qty1,
                    created_at=now - timedelta(days=trade_day, hours=random.randint(1,5))
                ))
                # 再买回来
                db.add(Transaction(
                    owner_key=user.owner_key,
                    tx_type="买入",
                    symbol=s.symbol,
                    amount=-(s.cost_price * qty1),
                    price=s.cost_price,
                    quantity=qty1,
                    created_at=now - timedelta(days=trade_day - random.randint(1, 3))
                ))

            if qty2 > 0:
                days_ago_2 = days_ago_1 - random.randint(5, 20)
                db.add(Transaction(
                    owner_key=user.owner_key,
                    tx_type="买入",
                    symbol=s.symbol,
                    amount=-(s.cost_price * qty2),
                    price=s.cost_price,
                    quantity=qty2,
                    created_at=now - timedelta(days=days_ago_2)
                ))

        db.commit()
        return {"ok": True, "message": "模拟流水生成成功！"}
    except Exception as e:
        print(f"[Generate Mock] Error: {e}")
        return JSONResponse(status_code=500, content={"ok": False, "error": str(e)})
    finally:
        db.close()

@router.post("/mock_million_portfolio")
async def generate_million_portfolio(user: LuminaUser = Depends(require_user), db: Session = Depends(get_db)):
    """一键生成百万资产账户（70%仓位，自动买入核心资产并生成流水）"""
    try:
        from app.services.vsignals_service import get_quote
        
        # 1. 如果已经有持仓，拒绝覆盖
        if db.query(Stock).filter(Stock.owner_key == user.owner_key).count() > 0:
            return JSONResponse(status_code=400, content={"ok": False, "error": "请先删除当前自选股（空仓状态）后再使用一键建仓功能。"})
        
        now = datetime.utcnow()
        # 清空老流水
        db.query(Transaction).filter(Transaction.owner_key == user.owner_key).delete()
        
        # 初始入金 1,000,000
        db.add(Transaction(
            owner_key=user.owner_key, tx_type="入金", amount=1000000.0, created_at=now - timedelta(days=90)
        ))
        
        # 3. 核心资产池设定 (分配 700,000)
        pool = [
            ("600519.SH", "贵州茅台", 0.3),  # 30% of 700k = 210k
            ("300750.SZ", "宁德时代", 0.2),  # 20% = 140k
            ("600036.SH", "招商银行", 0.15), # 15% = 105k
            ("000858.SZ", "五粮液", 0.15),   # 15% = 105k
            ("002594.SZ", "比亚迪", 0.2)     # 20% = 140k
        ]
        
        target_stock_value = 700000.0
        total_spent = 0.0
        
        for sym, name, ratio in pool:
            q = get_quote(sym)
            price = q.get("price", 100.0) if q else 100.0
            if price <= 0: price = 100.0
            
            target_amount = target_stock_value * ratio
            # 计算股数（向下取整到100的倍数）
            qty = int(target_amount / price / 100) * 100
            if qty == 0: qty = 100
            
            # 随机一个成本价，偏离现价 +-10%
            cost_price = round(price * random.uniform(0.9, 1.1), 2)
            actual_cost = cost_price * qty
            total_spent += actual_cost
            
            # 4. 插入 Stock 记录
            buy_date = now - timedelta(days=random.randint(30, 80))
            db.add(Stock(
                owner_key=user.owner_key,
                symbol=sym,
                name=name,
                cost_price=cost_price,
                quantity=qty,
                buy_date=buy_date,
                tags="核心资产,一键建仓"
            ))
            
            # 5. 插入该股票的买入流水
            db.add(Transaction(
                owner_key=user.owner_key,
                tx_type="买入",
                symbol=sym,
                amount=-actual_cost,
                price=cost_price,
                quantity=qty,
                created_at=buy_date
            ))
            
        # 重新从当前 session 获取 user，解决 detached session 问题
        db_user = get_or_create_preferences(db, user.owner_key)
        db_user.cash_balance = 1000000.0 - total_spent
        
        db.commit()
        return {"ok": True, "message": "一键建仓成功！已自动存入 100 万并配置了 70% 的股票仓位。"}
    except Exception as e:
        print(f"[Generate Million] Error: {e}")
        db.rollback()
        return JSONResponse(status_code=500, content={"ok": False, "error": str(e)})

@router.post("/clear_portfolio")
async def clear_portfolio(user: LuminaUser = Depends(require_user), db: Session = Depends(get_db)):
    """一键清仓：删除所有持仓和流水，恢复 10 万可用资金"""
    try:
        # 删除所有持仓
        db.query(Stock).filter(Stock.owner_key == user.owner_key).delete()
        # 删除所有流水
        db.query(Transaction).filter(Transaction.owner_key == user.owner_key).delete()
        
        # 恢复 10 万资金
        db_user = get_or_create_preferences(db, user.owner_key)
        db_user.cash_balance = 100000.0
            
        db.commit()
        return {"ok": True, "message": "一键清仓成功！所有持仓已清空，可用资金恢复至 10 万。"}
    except Exception as e:
        print(f"[Clear Portfolio] Error: {e}")
        db.rollback()
        return JSONResponse(status_code=500, content={"ok": False, "error": str(e)})
