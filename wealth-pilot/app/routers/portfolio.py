"""自选股池路由"""
import json
from fastapi import APIRouter, Form, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.gateway_routes import GatewayRoute
from app.models import Stock, get_db, get_or_create_preferences
from app.pages import form_saved
from app.auth import LuminaUser, require_user
from app.services import holdings
from app.services.shadow_service import generate_shadow_plan, disable_shadow_plan

router = APIRouter(route_class=GatewayRoute, prefix="/portfolio", tags=["自选股池"])


class PortfolioDiagnosisRequest(BaseModel):
    question: str = ""


class CustomerProfileUpdate(BaseModel):
    customer_name: str = ""
    age: int | None = None
    region: str = ""
    risk_preference: str = "稳健"
    suitability_rating: str = ""
    invest_style: str = "波段"
    average_holding_days: int | None = None


@router.post("/customer-profile")
async def update_customer_profile(
    payload: CustomerProfileUpdate,
    user: LuminaUser = Depends(require_user),
):
    """维护投顾分析所需的客户基础画像。"""
    db: Session = next(get_db())
    try:
        db_user = get_or_create_preferences(db, user.owner_key)
        try:
            profile = json.loads(db_user.profile_json or "{}")
        except (TypeError, json.JSONDecodeError):
            profile = {}
        profile.update({
            "customer_name": payload.customer_name.strip()[:30],
            "age": payload.age if payload.age and 18 <= payload.age <= 100 else None,
            "region": payload.region.strip()[:40],
            "suitability_rating": payload.suitability_rating.strip()[:20],
            "average_holding_days": (
                payload.average_holding_days
                if payload.average_holding_days and 1 <= payload.average_holding_days <= 3650
                else None
            ),
        })
        db_user.profile_json = json.dumps(profile, ensure_ascii=False)
        db_user.risk_preference = payload.risk_preference.strip()[:20] or "稳健"
        db_user.invest_style = payload.invest_style.strip()[:20] or "波段"
        db.commit()
        return {"ok": True, "profile": profile}
    finally:
        db.close()


@router.post("/diagnosis/quick")
async def portfolio_diagnosis_quick(
    payload: PortfolioDiagnosisRequest,
    user: LuminaUser = Depends(require_user),
):
    """先返回客观组合事实与规则诊断，供页面秒级展示。"""
    from app.services.portfolio_diagnosis_service import diagnose_portfolio_quick

    question = (payload.question or "").strip()[:500]
    db: Session = next(get_db())
    try:
        return diagnose_portfolio_quick(user, db, question)
    finally:
        db.close()


@router.post("/diagnosis")
async def portfolio_diagnosis(
    payload: PortfolioDiagnosisRequest,
    user: LuminaUser = Depends(require_user),
):
    """结合实时持仓、用户风格与市场主线生成组合诊断。"""
    from app.services.portfolio_diagnosis_service import diagnose_portfolio

    question = (payload.question or "").strip()[:500]
    db: Session = next(get_db())
    try:
        return diagnose_portfolio(user, db, question)
    finally:
        db.close()

@router.post("/shadow/activate/{stock_id:int}")
async def activate_shadow(stock_id: int, user: LuminaUser = Depends(require_user)):
    db: Session = next(get_db())
    try:
        stock = db.query(Stock).filter(Stock.id == stock_id, Stock.owner_key == user.owner_key).first()
        if not stock:
            return JSONResponse(status_code=404, content={"ok": False, "error": "记录不存在"})
        
        result = generate_shadow_plan(db, stock)
        return result
    finally:
        db.close()

@router.post("/shadow/deactivate/{stock_id:int}")
async def deactivate_shadow(stock_id: int, user: LuminaUser = Depends(require_user)):
    db: Session = next(get_db())
    try:
        stock = db.query(Stock).filter(Stock.id == stock_id, Stock.owner_key == user.owner_key).first()
        if not stock:
            return JSONResponse(status_code=404, content={"ok": False, "error": "记录不存在"})
        
        result = disable_shadow_plan(db, stock)
        return result
    finally:
        db.close()

@router.post("/shadow/update_grid/{stock_id:int}")
async def update_grid_params(
    stock_id: int, 
    up_step: float, 
    sell_amt: float, 
    down_step: float, 
    buy_amt: float, 
    user: LuminaUser = Depends(require_user)
):
    """更新用户的网格参数并重新生成策略描述"""
    import json
    db: Session = next(get_db())
    try:
        stock = db.query(Stock).filter(Stock.id == stock_id, Stock.owner_key == user.owner_key).first()
        if not stock:
            return JSONResponse(status_code=400, content={"ok": False, "error": "记录不存在"})

        detail = {}
        if stock.shadow_detail:
            try:
                detail = json.loads(stock.shadow_detail)
            except:
                pass
                
        base_price = detail.get('base_price', stock.cost_price or 1.0)
        
        detail["up_step"] = up_step
        detail["sell_amount"] = sell_amt
        detail["down_step"] = down_step
        detail["buy_amount"] = buy_amt
        detail["buy_price"] = round(base_price * (1 - down_step/100), 2)
        detail["sell_price"] = round(base_price * (1 + up_step/100), 2)
        detail["strategy_text"] = f"以 {base_price:.2f} 为基准，每上涨 {up_step}%({detail['sell_price']}) 卖出 {sell_amt}% 仓位；每下跌 {down_step}%({detail['buy_price']}) 买入 {buy_amt}% 仓位。"
        
        stock.shadow_plan_type = 'grid'
        stock.shadow_detail = json.dumps(detail, ensure_ascii=False)
        db.commit()
        return {"ok": True}
    finally:
        db.close()

@router.post("/shadow/update_symbol/{stock_id:int}")
async def update_shadow_symbol(
    stock_id: int,
    target_symbol: str = Form(""),
    plan_type: str = Form("rebalance"), # rebalance 或 swap
    user: LuminaUser = Depends(require_user)
):
    """更新换股目标或仅切换计划类型"""
    import json
    db: Session = next(get_db())
    try:
        stock = db.query(Stock).filter(Stock.id == stock_id, Stock.owner_key == user.owner_key).first()
        if not stock:
            return JSONResponse(status_code=400, content={"ok": False, "error": "记录不存在"})
            
        if not target_symbol:
            # 仅切换 plan_type，保留原有参数
            stock.shadow_plan_type = plan_type
            db.commit()
            return {"ok": True}
            
        from app.services.vsignals_service import get_quote, get_kline_data
        
        target_name = target_symbol
        new_price = 1.0
        
        # 尝试获取行情
        q = get_quote(target_symbol)
        if q and q.get("price"):
            new_price = q["price"]
            target_name = q.get("name") or target_symbol
        else:
            # 尝试通过 K 线获取最新收盘价 (适用于指数/ETF)
            kline = get_kline_data(target_symbol, period="day", count=5)
            if kline.get("available") and kline.get("chart_data"):
                new_price = float(kline["chart_data"][-1][2])
            else:
                return JSONResponse(status_code=400, content={"ok": False, "error": "无法获取目标股票行情，请检查代码格式(如 600519.SH)"})
            
        curr_price = get_quote(stock.symbol).get("price", stock.cost_price or 0) if get_quote(stock.symbol) else stock.cost_price or 0
        
        plan_name = "同概念换股" if plan_type == "swap" else "主线调仓"
        detail_data = {
            "sell_symbol": stock.symbol,
            "sell_price": curr_price,
            "buy_symbol": target_symbol,
            "buy_name": target_name,
            "buy_price": new_price,
            "strategy_text": f"执行【{plan_name}】：建议卖出当前标的，等额换入【{target_name}】({target_symbol})。"
        }
        
        stock.shadow_plan_type = plan_type
        stock.shadow_symbol = target_symbol
        stock.shadow_cost_price = new_price
        stock.shadow_detail = json.dumps(detail_data, ensure_ascii=False)
        db.commit()
        return {"ok": True}
    finally:
        db.close()

@router.get("/shadow/curve/{stock_id:int}")
async def shadow_curve_data(stock_id: int, user: LuminaUser = Depends(require_user)):
    """获取实盘与影子盘的对比收益曲线数据"""
    db: Session = next(get_db())
    try:
        stock = db.query(Stock).filter(Stock.id == stock_id, Stock.owner_key == user.owner_key).first()
        if not stock or not stock.shadow_active:
            return JSONResponse(status_code=400, content={"ok": False, "error": "未开启影子计划"})

        from app.services.vsignals_service import get_kline_data
        import pandas as pd
        
        # 获取实盘数据
        real_kline = get_kline_data(stock.symbol, period="day", count=250)
        if not real_kline.get("available") or not real_kline.get("chart_data"):
            return JSONResponse(status_code=400, content={"ok": False, "error": "无法获取历史行情"})
        
        # 买入日期：优先用用户录入的 buy_date，否则回退到 K线最早日期
        if stock.buy_date:
            b_date_str = stock.buy_date.strftime('%Y-%m-%d')
        else:
            b_date_str = real_kline["chart_data"][0][0]  # K线最早日期
            
        real_data = [r for r in real_kline["chart_data"] if r[0] >= b_date_str]
        if not real_data:
            return JSONResponse(status_code=400, content={"ok": False, "error": "无法获取指定日期后的实盘行情"})
            
        # 实盘收益率基准：使用用户录入的 cost_price，如果没有则使用买入当日收盘价
        real_baseline = stock.cost_price if stock.cost_price and stock.cost_price > 0 else float(real_data[0][2])
        
        # 获取影子盘数据
        buy_marks = []
        sell_marks = []
        shadow_name = "影子盘"
        
        if stock.shadow_plan_type == 'grid':
            shadow_name = f"影子盘:网格波段({stock.name or stock.symbol})"
            import json
            up_step = 5.0
            sell_amount = 10.0
            down_step = 5.0
            buy_amount = 5.0
            
            # 重要修复：回测时的网格基准必须使用买入当日的真实收盘价
            # 否则如果用现在的价格去套以前的走势，可能永远触发不了买卖点
            sim_start_price = float(real_data[0][2])
            base_price = sim_start_price
            
            if stock.shadow_detail:
                try:
                    detail = json.loads(stock.shadow_detail)
                    up_step = detail.get('up_step', 5.0)
                    sell_amount = detail.get('sell_amount', 10.0)
                    down_step = detail.get('down_step', 5.0)
                    buy_amount = detail.get('buy_amount', 5.0)
                    # 在回测模式下，我们忽略保存的 base_price，强制从历史起点开始推演
                except:
                    pass

            simulated_shadow_returns = []
            cumulative_grid_gain = 0.0
            # 初始中枢设为历史第一天的收盘价
            current_grid_base = sim_start_price
            
            for i, r in enumerate(real_data):
                date = r[0]
                curr_close = float(r[2])
                # 真实持仓收益率 (相对于初始买入基准)
                real_ret = (curr_close - real_baseline) / real_baseline * 100
                
                # 从买入后的第二天开始模拟交易触发
                if i > 0:
                    high = float(r[4])
                    low = float(r[3])
                    
                    buy_trigger = current_grid_base * (1 - down_step / 100)
                    sell_trigger = current_grid_base * (1 + up_step / 100)
                    
                    if high >= sell_trigger:
                        # 触发卖出
                        gain = (up_step / 100) * (sell_amount / 100) * 100 
                        cumulative_grid_gain += gain
                        sell_marks.append({
                            "name": f"卖出({sell_amount}%)",
                            "xAxis": date,
                            "yAxis": round(real_ret + cumulative_grid_gain, 2),
                            "value": round(sell_trigger, 2)
                        })
                        current_grid_base = sell_trigger 
                    elif low <= buy_trigger:
                        # 触发买入
                        gain = (down_step / 100) * (buy_amount / 100) * 100
                        cumulative_grid_gain += gain
                        buy_marks.append({
                            "name": f"买入({buy_amount}%)",
                            "xAxis": date,
                            "yAxis": round(real_ret + cumulative_grid_gain, 2),
                            "value": round(buy_trigger, 2)
                        })
                        current_grid_base = buy_trigger 
                
                simulated_shadow_returns.append(real_ret + cumulative_grid_gain)
                
            df_real = pd.DataFrame({'real_return': [(float(r[2]) - real_baseline) / real_baseline * 100 for r in real_data]}, index=[r[0] for r in real_data])
            df_shadow = pd.DataFrame({'shadow_return': simulated_shadow_returns}, index=[r[0] for r in real_data])
            
        else:
            # 换股调仓/AI调仓：对比标的为影子股票
            target_symbol = stock.shadow_symbol or "000001.SH"
            from app.services.vsignals_service import get_stock_info
            info = get_stock_info(target_symbol)
            target_display_name = info.get("name") if info else target_symbol
            
            shadow_name = f"影子盘({target_display_name})"
            
            shadow_kline = get_kline_data(target_symbol, period="day", count=250)
            if not shadow_kline.get("available") or not shadow_kline.get("chart_data"):
                return JSONResponse(status_code=400, content={"ok": False, "error": "无法获取影子盘行情"})
                
            shadow_data_raw = [r for r in shadow_kline["chart_data"] if r[0] >= b_date_str]
            if not shadow_data_raw:
                return JSONResponse(status_code=400, content={"ok": False, "error": "无法获取指定日期后的影子盘行情"})
            
            # 影子盘基准：买入当日的收盘价
            shadow_baseline = float(shadow_data_raw[0][2])
            
            df_real = pd.DataFrame({'real_return': [(float(r[2]) - real_baseline) / real_baseline * 100 for r in real_data]}, index=[r[0] for r in real_data])
            df_shadow = pd.DataFrame({'shadow_return': [(float(r[2]) - shadow_baseline) / shadow_baseline * 100 for r in shadow_data_raw]}, index=[r[0] for r in shadow_data_raw])
        
        df = df_real.join(df_shadow, how='outer').fillna(method='ffill').dropna()
        
        dates = df.index.tolist()
        real_returns = df['real_return'].round(2).tolist()
        shadow_returns = df['shadow_return'].round(2).tolist()
        
        def calc_metrics(returns_series):
            import math
            import pandas as pd
            if returns_series.empty:
                return {"max_drawdown": 0.0, "win_rate": 0.0, "annual_return": 0.0}
            v = 1 + returns_series / 100.0
            peak = v.cummax()
            drawdown = (v - peak) / peak * 100.0
            max_dd = drawdown.min()
            daily_returns = v.pct_change()
            win_rate = (daily_returns > 0).mean() * 100.0
            days = len(v)
            total_return = v.iloc[-1] - 1.0
            annual_return = total_return * (250.0 / days) * 100.0 if days > 0 else 0.0
            return {
                "max_drawdown": 0.0 if pd.isna(max_dd) else float(round(max_dd, 2)),
                "win_rate": 0.0 if pd.isna(win_rate) else float(round(win_rate, 2)),
                "annual_return": 0.0 if pd.isna(annual_return) else float(round(annual_return, 2))
            }
            
        real_metrics = calc_metrics(df['real_return'])
        shadow_metrics = calc_metrics(df['shadow_return'])
        
        return {
            "ok": True, 
            "data": {
                "dates": dates,
                "real_label": f"实盘({stock.name or stock.symbol})",
                "real_returns": real_returns,
                "real_metrics": real_metrics,
                "shadow_label": shadow_name,
                "shadow_returns": shadow_returns,
                "shadow_metrics": shadow_metrics,
                "plan_type": stock.shadow_plan_type,
                "buy_marks": buy_marks,
                "sell_marks": sell_marks
            }
        }
    except Exception as e:
        print(f"[Shadow Curve] Error: {e}")
        return JSONResponse(status_code=500, content={"ok": False, "error": str(e)})
    finally:
        db.close()


@router.post("/add")
async def add_stock(
    request: Request,
    user: LuminaUser = Depends(require_user),
    symbol: str = Form(...),
    name: str = Form(""),
    cost_price: float = Form(0.0),
    quantity: int = Form(0),
    tags: str = Form(""),
    industry: str = Form(""),
    buy_date: str = Form(None),
):
    request.state.usage_symbol = symbol
    db: Session = next(get_db())
    try:
        result = holdings.add(db, user.owner_key, symbol, name, industry, tags, quantity,
                              cost_price, holdings.parse_date(buy_date), replace=True)
        return form_saved(request, "/") if result["ok"] else result
    finally:
        db.close()


@router.post("/delete/{stock_id:int}")
async def delete_stock(stock_id: int, request: Request, user: LuminaUser = Depends(require_user)):
    db: Session = next(get_db())
    try:
        stock = holdings.owned(db, user.owner_key, stock_id)
        if stock is None:
            return JSONResponse({"ok": False, "error": "记录不存在"}, status_code=404)
        request.state.usage_symbol = stock.symbol
        holdings.remove(db, stock)
        return form_saved(request, "/")
    finally:
        db.close()


@router.post("/edit/{stock_id:int}")
async def edit_stock(
    stock_id: int,
    request: Request,
    user: LuminaUser = Depends(require_user),
    cost_price: float = Form(0.0),
    quantity: int = Form(0),
    tags: str = Form(""),
    buy_date: str = Form(None),
):
    db: Session = next(get_db())
    try:
        stock = holdings.owned(db, user.owner_key, stock_id)
        if stock is None:
            return JSONResponse({"ok": False, "error": "记录不存在"}, status_code=404)
        request.state.usage_symbol = stock.symbol
        parsed = holdings.parse_date(buy_date)
        holdings.update(db, stock, quantity, cost_price, tags, parsed, keep_date=parsed is None)
        return form_saved(request, "/")
    finally:
        db.close()
