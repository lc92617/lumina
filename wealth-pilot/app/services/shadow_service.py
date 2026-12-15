import json
from sqlalchemy.orm import Session
from app.models import Stock, SystemConfig
from app.services.industry_strategy import fetch_industry_strategy
from app.services.vsignals_service import get_quote, search_stocks

def _get_top_industry(db: Session) -> str:
    """从本地策略配置中获取一个推荐配置的行业名称"""
    details_config = db.query(SystemConfig).filter_by(key="industry_details").first()
    if details_config and details_config.value:
        try:
            industries = json.loads(details_config.value)
            # 优先找超配，其次找中性偏积极
            for r in ['超配', '中性偏积极']:
                for ind in industries:
                    if ind.get('r') == r:
                        return ind.get('n')
        except Exception:
            pass
    return "电子" # 兜底推荐行业

def generate_shadow_plan(db: Session, stock: Stock) -> dict:
    """
    生成解套/优化影子计划
    """
    q = get_quote(stock.symbol)
    if not q or not q.get("price"):
        return {"ok": False, "error": "无法获取最新行情"}
        
    curr_price = q["price"]
    cost = stock.cost_price or 0
    if cost <= 0:
        return {"ok": False, "error": "成本价无效，无法生成方案"}

    # 获取当前行业评级
    industry_rating = "标配"
    details_config = db.query(SystemConfig).filter_by(key="industry_details").first()
    if details_config and details_config.value:
        try:
            industries = json.loads(details_config.value)
            for ind in industries:
                if ind.get('n') == stock.industry:
                    industry_rating = ind.get('r')
                    break
        except Exception:
            pass

    # 判断策略：若当前行业景气度尚可，则建议网格降本；否则建议换股调仓
    if industry_rating in ['超配', '中性偏积极'] or cost <= curr_price:
        plan_type = 'grid'
        up_step_pct = 5.0
        sell_amount_pct = 10.0
        down_step_pct = 5.0
        buy_amount_pct = 5.0
        
        detail_data = {
            "base_price": curr_price,
            "up_step": up_step_pct,
            "sell_amount": sell_amount_pct,
            "down_step": down_step_pct,
            "buy_amount": buy_amount_pct,
            "buy_price": round(curr_price * (1 - down_step_pct/100), 2),
            "sell_price": round(curr_price * (1 + up_step_pct/100), 2),
            "strategy_text": f"以 {curr_price:.2f} 为基准，每上涨 {up_step_pct}% 卖出 {sell_amount_pct}% 仓位；每下跌 {down_step_pct}% 买入 {buy_amount_pct}% 仓位。"
        }
        
        target_shadow_cost = cost * 0.95 
        
        stock.shadow_plan_type = plan_type
        stock.shadow_cost_price = target_shadow_cost
        stock.shadow_symbol = stock.symbol
        stock.shadow_detail = json.dumps(detail_data, ensure_ascii=False)
        stock.shadow_active = True
        
        db.commit()
        return {
            "ok": True,
            "type": plan_type,
            "message": f"已为您开启「网格策略」影子计划。\n\n执行策略：\n{detail_data['strategy_text']}"
        }
    else:
        plan_type = 'rebalance'
        top_industry = _get_top_industry(db)
        
        search_res = search_stocks(top_industry)
        if search_res and isinstance(search_res, list) and len(search_res) > 0:
            replacement = search_res[0]
            new_symbol = replacement.get("code", "512100.SH")
            new_name = replacement.get("name", "中证1000ETF")
        else:
            new_symbol = "512100.SH" 
            new_name = "中证1000ETF"
            
        new_q = get_quote(new_symbol)
        new_price = new_q["price"] if new_q else curr_price
        
        detail_data = {
            "sell_symbol": stock.symbol,
            "sell_price": curr_price,
            "buy_symbol": new_symbol,
            "buy_name": new_name,
            "buy_price": new_price,
            "strategy_text": f"建议卖出【{stock.name or stock.symbol}】，等额换入主线核心标的【{new_name}】({new_symbol})。"
        }
        
        stock.shadow_plan_type = plan_type
        stock.shadow_symbol = new_symbol
        stock.shadow_cost_price = new_price 
        stock.shadow_detail = json.dumps(detail_data, ensure_ascii=False)
        stock.shadow_active = True
        
        db.commit()
        return {
            "ok": True,
            "type": plan_type,
            "message": f"该股所属行业景气偏弱。已开启「换股调仓」计划。\n\n执行策略：\n{detail_data['strategy_text']}"
        }

def disable_shadow_plan(db: Session, stock: Stock):
    """关闭影子计划"""
    stock.shadow_active = False
    stock.shadow_plan_type = None
    stock.shadow_symbol = None
    stock.shadow_cost_price = None
    stock.shadow_detail = None
    db.commit()
    return {"ok": True, "message": "已关闭影子计划"}
