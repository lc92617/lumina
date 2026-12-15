"""Deterministic ratios from statement series; retain formulas and missing values."""


def build_indicators(financials):
    income, balance, cashflow = [financials[k] for k in ('income', 'balance', 'cashflow')]
    periods = income['periods']
    def values(section, name):
        metric = section.get('metrics', {}).get(name, {})
        return dict(zip(section.get('periods', []), metric.get('values', [])))
    def get(section, name, period):
        return values(section, name).get(period)
    def divide(a, b):
        return a / b if a is not None and b not in (None, 0) else None
    specs = {
        '毛利率': ('盈利能力', '(营业收入-营业成本)/营业收入', 'ratio'),
        '净利率': ('盈利能力', '净利润/营业收入', 'ratio'),
        '销售费用率': ('盈利能力', '销售费用/营业收入', 'ratio'),
        '管理费用率': ('盈利能力', '管理费用/营业收入', 'ratio'),
        '财务费用率': ('盈利能力', '财务费用/营业收入', 'ratio'),
        '研发费用率': ('盈利能力', '研发费用/营业收入', 'ratio'),
        '资产负债率': ('偿债能力', '负债合计/资产总计', 'ratio'),
        '流动比率': ('偿债能力', '流动资产合计/流动负债合计', 'multiple'),
        '速动比率': ('偿债能力', '(流动资产合计-存货)/流动负债合计', 'multiple'),
        '现金利润比': ('现金流', '经营活动产生的现金流量净额/归母净利润', 'multiple'),
    }
    result = {name: dict(category=category, formula=formula, unit=unit,
                         calculated=True, values=[]) for name, (category, formula, unit) in specs.items()}
    for period in periods:
        revenue = get(income, '营业收入', period)
        cost = get(income, '营业成本', period)
        assets = get(balance, '资产总计', period)
        current = get(balance, '流动资产合计', period)
        debt = get(balance, '流动负债合计', period)
        inventory = get(balance, '存货', period)
        data = {
            '毛利率': divide(revenue - cost if revenue is not None and cost is not None else None, revenue),
            '净利率': divide(get(income, '净利润', period), revenue),
            '资产负债率': divide(get(balance, '负债合计', period), assets),
            '流动比率': divide(current, debt),
            '速动比率': divide(current - inventory if current is not None and inventory is not None else None, debt),
            '现金利润比': divide(get(cashflow, '经营活动产生的现金流量净额', period), get(income, '归属于母公司股东的净利润', period)),
        }
        for name in ('销售费用', '管理费用', '财务费用', '研发费用'):
            data[name + '率'] = divide(get(income, name, period), revenue)
        for name, metric in result.items():
            metric['values'].append(data.get(name))
    for name, metric in result.items():
        metric['change'] = [None] + [b - a if a is not None and b is not None else None
                                      for a, b in zip(metric['values'], metric['values'][1:])]
        metric['change_basis'] = '相邻报告期之差；非同比，中报与年报不直接比较'
    return {'periods': periods, 'period_meta': income['period_meta'], 'metrics': result,
            'note': 'ratio按小数返回，展示百分比须乘100；ROE/ROA需官方口径，未以期末净资产替代。'}
