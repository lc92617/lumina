import unittest
from app.services.financial_factor_service import fetch_financial_factors, parse_factor_records


class FactorTests(unittest.TestCase):
    def test_official_dates_units_and_ids(self):
        class Client:
            calls = []
            def post(self, path, payload):
                self.calls.append((path, payload))
                return {'success': True, 'data': {'600519.SH': [
                    {'end_date': '2025-12-31', 'factor_value': .3},
                    {'end_date': '2026-06-30', 'factor_value': .32}]}}
        client = Client()
        metrics, valuation = fetch_financial_factors(client, '600519.SH', [
            {'year': 2025, 'type': 'FY'}, {'year': 2026, 'type': '1H'},
            {'year': 2026, 'type': '9M'}], today='2026-10-14')
        self.assertEqual(metrics['ROE']['values'], [.3, .32, None])
        self.assertFalse(metrics['ROE']['calculated'])
        self.assertEqual(metrics['运营资本周转率']['unit'], 'turnover')
        self.assertEqual(valuation['factor_ids']['ev_ebitda'], '118600000004')
        self.assertEqual(valuation['dates']['pe_ttm'], '2026-06-30')
        self.assertEqual(len(client.calls), 6)
        self.assertEqual(sum('api_factor_id_data' in p for p, _ in client.calls), 3)
        self.assertTrue(all(p.startswith('/dataapi/') for p, _ in client.calls))

    def test_invalid_future_and_other_stock_values_excluded(self):
        response = {'success': True, 'data': {'600519.SH': [
            {'end_date': '2028-12-31', 'factor_value': 11},
            {'end_date': '2026-06-30', 'factor_value': None},
            {'end_date': '2026-06-30', 'factor_value': 'NaN'},
            {'end_date': 'bad', 'factor_value': 1},
            {'end_date': '2025-12-31', 'factor_value': 0}],
            '300750.SZ': [{'end_date': '2026-06-30', 'factor_value': 22}]}}
        self.assertEqual(parse_factor_records(response, '600519.SH', '2026-10-14'),
                         [{'date': '2025-12-31', 'value': 0.0}])
        self.assertEqual(parse_factor_records({'success': False, 'data': response['data']},
                                             '600519.SH', '2026-10-14'), [])

    def test_failures_do_not_fabricate_values(self):
        class Client:
            def post(self, path, payload):
                raise TimeoutError()
        metrics, valuation = fetch_financial_factors(Client(), '600519.SH',
                                                     [{'year': 2025, 'type': 'FY'}])
        self.assertEqual(metrics['ROA']['values'], [None])
        self.assertIsNone(valuation['ev_ebitda'])


if __name__ == '__main__':
    unittest.main()
