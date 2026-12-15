"""Latest VSignals allocation dashboard, cached by Shanghai calendar day."""
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import config
from app.cache import get_json, set_json
from vsignals_client import VSignalsClient

_CACHE_TTL = 2 * 86400  # 2 天
PAGE = config.VSIGNALS_INDUSTRY_ALLOCATION_PAGE


def fetch_allocation(limit=8, refresh=False):
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    key = now.strftime('%Y-%m-%d')
    cache_key = f'allocation:{key}'
    cached = None if refresh else get_json(cache_key)
    if cached:
        result = cached
    else:
        response = VSignalsClient().get('/inner_api/v1.0/industry_allocation_pro/dashboard')
        if response.get('code') != 200:
            raise RuntimeError('新版行业配置接口读取失败')
        data = response.get('data') or {}
        industries = data.get('industries')
        if not isinstance(industries, list) or not industries:
            raise RuntimeError('新版行业配置未返回有效行业数据')
        items = []
        for item in industries:
            if item.get('配置建议') not in ('重点关注', '积极跟踪'):
                continue
            items.append({
                'name': item.get('行业'), 'code': item.get('industry_code'),
                'rating': item.get('配置建议'), 'tactic': item.get('趋势结论'),
                'total_score': item.get('综合评分'), 'strategy_score': item.get('景气综合评分'),
                'tactic_score': item.get('趋势综合评分'), 'prosperity': item.get('景气综合评分'),
                'valuation': item.get('估值综合评分'),
                'opinion': item.get('核心逻辑') or item.get('景气观察') or '',
                'headline': item.get('核心逻辑') or '',
            })
        items.sort(key=lambda item: float(item.get('total_score') or 0), reverse=True)
        result = {'source': 'VSignals 新版行业配置', 'url': PAGE, 'total': len(industries),
                  'recommended': items, 'report_date': data.get('report_date'),
                  'refreshed_at': data.get('refreshed_at'), 'synced_at': now.isoformat()}
        set_json(cache_key, result, _CACHE_TTL)
    return {**result, 'recommended': result['recommended'][:limit], 'cache_hit': bool(cached)}
