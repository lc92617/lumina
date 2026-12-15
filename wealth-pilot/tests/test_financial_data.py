import unittest
from app.services.report_data_service import _parse_statement
from app.services.financial_indicators import build_indicators


class FinancialDataTests(unittest.TestCase):
    def test_nested_statement_and_parent_profit_alias(self):
        child = {'raw': {'fdmtItemStyle': {'name': '归属于母公司所有者的净利润', 'unit': '元'}, 'data': [10, 12]}}
        data = {'titleBar': [{'displayName': '2024', 'year': 2024}, {'displayName': '2025', 'year': 2025}],
                'dataRow': [{'raw': {'fdmtItemStyle': {'name': '净利润'}, 'data': [11, 13], 'child': [child]}}]}
        parsed = _parse_statement(data, ['归属于母公司股东的净利润'])
        self.assertEqual(parsed['metrics']['归属于母公司股东的净利润']['values'], [10, 12])
        self.assertEqual(parsed['metrics']['归属于母公司股东的净利润']['yoy'], [None, .2])

    def test_ratios_missing_values_and_zero_denominators(self):
        section = {'periods': ['2025'], 'period_meta': [], 'metrics': {}}
        income = {**section, 'metrics': {'营业收入': {'values': [100]}, '营业成本': {'values': [30]}, '净利润': {'values': [20]}}}
        ratios = build_indicators({'income': income, 'balance': section, 'cashflow': section})['metrics']
        self.assertEqual(ratios['毛利率']['values'], [.7])
        self.assertEqual(ratios['净利率']['values'], [.2])
        self.assertEqual(ratios['流动比率']['values'], [None])
        income['metrics']['营业收入']['values'] = [0]
        ratios = build_indicators({'income': income, 'balance': section, 'cashflow': section})['metrics']
        self.assertEqual(ratios['毛利率']['values'], [None])


if __name__ == '__main__':
    unittest.main()
