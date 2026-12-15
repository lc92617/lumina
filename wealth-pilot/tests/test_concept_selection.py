import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services import concept_selection_service as service


class ConceptSelectionTests(unittest.TestCase):
    def test_industry_levels_and_original_names(self):
        labels = ['银行','银行Ⅱ','股份制银行Ⅲ','大盘价值','价值','银行Ⅱ']
        pool = service.candidates(labels, {'level1':'银行','level2':'银行Ⅱ','level3':'股份制银行Ⅲ'})
        self.assertEqual(pool, ['银行Ⅱ','大盘价值','价值'])
        self.assertEqual(labels[0], '银行')

    def test_persistent_cache_and_no_invented_labels(self):
        client = MagicMock(); client.with_options.return_value = client
        client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='["银行Ⅱ","大盘价值","虚构概念"]'))])
        store = {}

        def _get(key):
            raw = store.get(key)
            return json.loads(raw) if raw is not None else None

        def _set(key, value, ttl):
            store[key] = json.dumps(value, ensure_ascii=False)

        with patch.object(service, 'get_json', side_effect=_get), patch.object(service, 'set_json', side_effect=_set), patch.object(service, '_get_client', return_value=client):
            labels = ['银行','银行Ⅱ','大盘价值','价值']
            first = service.select_concepts('600036.SH',labels,{'level1':'银行'})
            second = service.select_concepts('600036.SH',labels,{'level1':'银行'})
            self.assertEqual(first['selected'], ['银行Ⅱ','大盘价值'])
            self.assertTrue(second['cache_hit'])
            self.assertEqual(client.chat.completions.create.call_count, 1)


if __name__ == '__main__':
    unittest.main()
