import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from zoneinfo import ZoneInfo
from app.services import datayes_research_service as service
from app.services.cache_freshness import fresh_timestamp


def _memory_cache_patches():
    """用内存 dict 模拟 Redis 缓存，避免测试依赖真实 Redis 或 SQLite 文件。"""
    store: dict[str, str] = {}

    def _get(key):
        raw = store.get(key)
        return json.loads(raw) if raw is not None else None

    def _set(key, value, ttl):
        store[key] = json.dumps(value, ensure_ascii=False)

    return (
        patch.object(service, 'get_json', side_effect=_get),
        patch.object(service, 'set_json', side_effect=_set),
    )


class ResearchCacheTests(unittest.TestCase):
    def test_daily_key_and_shanghai_midnight(self):
        zone = ZoneInfo('Asia/Shanghai')
        a = datetime(2026, 11, 9, 1, tzinfo=zone)
        b = datetime(2026, 11, 9, 23, tzinfo=zone)
        c = datetime(2026, 11, 10, 0, tzinfo=zone)
        self.assertEqual(service.cache_key('600519.SH', a), service.cache_key('600519.SH', b))
        self.assertNotEqual(service.cache_key('600519.SH', b), service.cache_key('600519.SH', c))
        self.assertIn('2026-10-10:2026-11-09', service.cache_key('600519.SH', a))
        self.assertEqual(service.cache_key('600519.SH', c), service.cache_key('600519.SH', c.astimezone(timezone.utc)))

    def test_same_day_restart_manual_refresh_and_next_day(self):
        get_patch, set_patch = _memory_cache_patches()
        with get_patch, set_patch, patch.object(service, 'datetime') as clock, patch.object(service, '_request') as request:
            clock.now.return_value = datetime(2026, 11, 9, 8, tzinfo=ZoneInfo('Asia/Shanghai'))
            request.return_value = {'total': 0, 'list': []}
            first = service.fetch_reports('600519.SH', '贵州茅台')
            self.assertFalse(first['cache_hit'])
            clock.now.return_value = datetime(2026, 11, 9, 22, tzinfo=ZoneInfo('Asia/Shanghai'))
            self.assertTrue(service.fetch_reports('600519.SH', '贵州茅台')['cache_hit'])
            self.assertEqual(request.call_count, 1)
            self.assertFalse(service.fetch_reports('600519.SH', '贵州茅台', refresh=True)['cache_hit'])
            self.assertEqual(request.call_count, 2)
            clock.now.return_value = datetime(2026, 11, 10, 0, tzinfo=ZoneInfo('Asia/Shanghai'))
            result = service.fetch_reports('600519.SH', '贵州茅台')
            self.assertFalse(result['cache_hit'])
            self.assertEqual(result['end_date'], '2026-11-10')
            self.assertEqual(request.call_count, 3)

    def test_failed_manual_refresh_does_not_destroy_successful_cache(self):
        get_patch, set_patch = _memory_cache_patches()
        with get_patch, set_patch, patch.object(service, '_request', return_value={'total': 0, 'list': []}) as request:
            service.fetch_reports('600519.SH', '贵州茅台')
            request.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                service.fetch_reports('600519.SH', '贵州茅台', refresh=True)
            self.assertTrue(service.fetch_reports('600519.SH', '贵州茅台')['cache_hit'])

    def test_persisted_timestamp_rejects_missing_old_and_future(self):
        for stamp in (None, '', 'bad', 100, 201):
            self.assertFalse(fresh_timestamp(stamp, 60, 200))
        self.assertTrue(fresh_timestamp(199, 60, 200))
