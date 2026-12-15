import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from app.services import advisor_communication_service as service


class CommunicationTests(unittest.TestCase):
    def setUp(self):
        service._cache.clear()

    def test_private_cache_fingerprints_and_customer_context(self):
        client = MagicMock()
        client.with_options.return_value = client
        client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='综合建议：' + '结合经营质量与市场承接，关注组合风格分散和盈利兑现，暂不盲目新增。' * 3 + '\n短期：暂不加仓。\n中期：关注风格分散。\n长期：跟踪盈利质量。'))])
        customer = {'risk_preference':'稳健', 'current_stock_holdings':[{'quantity':100,'cost_price':1500}]}
        with patch.object(service, '_get_client', return_value=client):
            first = service.draft_communication('600519.SH', {'radar':[1,2,83,4,5,6]}, customer, 1)
            second = service.draft_communication('600519.SH', {'radar':[1,2,83,4,5,6]}, customer, 1)
            service.draft_communication('600519.SH', {'radar':[1,2,83,4,5,6]}, customer, 2)
            self.assertTrue(first['personalized'])
            self.assertTrue(second['cache_hit'])
            self.assertEqual(client.chat.completions.create.call_count, 2)
            prompt = client.chat.completions.create.call_args.kwargs['messages'][1]['content']
            self.assertIn('1500', prompt)
            self.assertIn('"authenticated": true', prompt)
            self.assertIn('"has_holdings": true', prompt)
            changed = {**customer,'risk_preference':'保守'}
            service.draft_communication('600519.SH', {'radar':[1,2,83,4,5,6]}, changed, 1)
            self.assertEqual(client.chat.completions.create.call_count, 3)

    def test_empty_response_is_not_cached(self):
        client = MagicMock()
        client.with_options.return_value = client
        client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=''))])
        with patch.object(service, '_get_client', return_value=client), self.assertRaises(RuntimeError):
            service.draft_communication('600519.SH', {}, None)
        self.assertFalse(service._cache)

    def test_rejects_data_dump_and_login_contradiction(self):
        self.assertFalse(service._valid_draft('综合建议：' + '长' * 181 + '短期：观察。中期：分散。长期：跟踪。', None))
        self.assertFalse(service._valid_draft('综合建议：等待。短期：跌2%。中期：观察。长期：研究。', None))
        self.assertFalse(service._valid_draft('综合建议：等待。短期：未登录。中期：观察。长期：研究。', {}))
        self.assertFalse(service._valid_draft('综合建议：等待。短期：未提供持仓。中期：观察。长期：研究。', {'holdings':[{}]}))
        self.assertTrue(service._valid_draft('综合建议：' + '结合经营质量与市场承接，关注组合风格分散和盈利兑现，暂不盲目新增。' * 3 + '短期：观望。中期：分散风格。长期：跟踪经营。', {}))


if __name__ == '__main__':
    unittest.main()
