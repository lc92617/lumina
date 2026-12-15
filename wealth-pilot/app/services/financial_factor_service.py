"""Official factor-ID series, aligned by exact report-end dates."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import math


FACTOR_SPECS = {
    'ROE': ('163900000000', '盈利能力', 'ratio'),
    'ROA': ('48700000001', '盈利能力', 'ratio'),
    '运营资本周转率': ('50700000001', '营运能力', 'turnover'),
    'pe_ttm': ('118400000004', None, 'multiple'),
    'pb': ('119000000044', None, 'multiple'),
    'ev_ebitda': ('118600000004', None, 'multiple'),
}
API_ROOT = '/dataapi/ai_skill_api/dolphin_script/'


def parse_factor_records(response, symbol, today):
    if not isinstance(response, dict) or response.get('success') is not True:
        return []
    data = response.get('data') or {}
    rows = data.get(symbol, []) if isinstance(data, dict) else []
    records = {}
    for row in rows:
        try:
            end = date.fromisoformat(str(row['end_date'])[:10]).isoformat()
            if row.get('factor_value') is None or isinstance(row['factor_value'], bool):
                continue
            value = float(row['factor_value'])
            if end <= today and math.isfinite(value):
                records[end] = {'date': end, 'value': value}
        except (KeyError, TypeError, ValueError):
            continue
    return [records[key] for key in sorted(records)]


def fetch_financial_factors(client, symbol, period_meta, today=None):
    today = today or date.today().isoformat()
    years = [int(p['year']) for p in period_meta if p.get('year')]
    start = f'{min(years) if years else date.fromisoformat(today).year - 5}-01-01'
    period_dates = [f"{p['year']}-{ {'FY':'12-31','1H':'06-30','1Q':'03-31','9M':'09-30'}.get(p.get('type'), 'invalid')}" for p in period_meta]

    def fetch(item):
        name, (factor_id, category, unit) = item
        payload = {'factor_id': factor_id, 'data_code': [symbol]}
        endpoint = 'api_factor_id_newest_data'
        if category:
            endpoint = 'api_factor_id_data'
            payload.update(start_date=start, end_date=today)
        try:
            records = parse_factor_records(client.post(API_ROOT + endpoint, payload), symbol, today) if client else []
        except Exception as exc:
            # Keep operational diagnostics out of the report UI; never replace official values.
            print(f'[FinancialFactors] {factor_id} failed: {type(exc).__name__}')
            records = []
        return name, factor_id, category, unit, records

    indicators, valuation = {}, {'source': 'VSignals', 'dates': {}, 'factor_ids': {}}
    with ThreadPoolExecutor(max_workers=6, thread_name_prefix='financial-factor') as pool:
        for name, factor_id, category, unit, records in pool.map(fetch, FACTOR_SPECS.items()):
            if category:
                by_date = {r['date']: r['value'] for r in records}
                indicators[name] = {'category': category, 'unit': unit, 'calculated': False,
                                    'factor_id': factor_id, 'source': 'VSignals',
                                    'formula': f'VSignals · 指标 {factor_id}',
                                    'values': [by_date.get(d) for d in period_dates],
                                    'dates': period_dates, 'records': records}
            else:
                latest = records[-1] if records else {}
                valuation[name] = latest.get('value')
                valuation['dates'][name] = latest.get('date')
                valuation['factor_ids'][name] = factor_id
    dates = set(d for d in valuation['dates'].values() if d)
    valuation['date'] = next(iter(dates)) if len(dates) == 1 else None
    return indicators, valuation
