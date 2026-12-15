"""Persisted-cache freshness independent of process lifetime and host timezone."""
from datetime import datetime
from zoneinfo import ZoneInfo


def shanghai_day():
    return datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d')


def fresh_timestamp(value, ttl, now):
    try:
        age = now - float(value)
        return 0 <= age < ttl
    except (TypeError, ValueError):
        return False
