"""Build private advisor context from the authenticated account only."""
import json

from app.models import Stock


def build_user_context(db, user, symbol):
    if user is None:
        return None
    try:
        profile = json.loads(user.profile_json or '{}')
    except (ValueError, TypeError):
        profile = {}
    if not isinstance(profile, dict):
        profile = {}
    holdings = db.query(Stock).filter(Stock.owner_key == user.owner_key, Stock.quantity > 0).order_by(Stock.id).all()
    rows = []
    for stock in holdings:
        rows.append({
            'symbol': stock.symbol, 'name': stock.name, 'industry': stock.industry,
            'quantity': stock.quantity, 'cost_price': stock.cost_price,
            'cost_amount': round((stock.cost_price or 0) * stock.quantity, 2),
            'buy_date': stock.buy_date.isoformat() if stock.buy_date else None,
        })
    return {
        'risk_preference': user.risk_preference, 'invest_style': user.invest_style,
        'available_cash': user.cash_balance,
        'current_stock_holdings': [row for row in rows if row['symbol'].upper() == symbol.upper()],
        'valuation_basis': '持仓金额为成本金额，不是实时市值；现金为账户记录，未核验实时余额。',
        'holding_count': len(rows),
        'total_cost_amount': round(sum(row['cost_amount'] for row in rows), 2),
        'profile': profile, 'holdings': rows,
    }
