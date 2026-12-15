"""统一读缓存：Redis（与 indu 同实例，DB + KEY_PREFIX 隔离）；连接失败降级进程内存，不伪装。"""
from __future__ import annotations

import json
import logging
import time
from collections import OrderedDict
from typing import Any

from config import (
    REDIS_DB,
    REDIS_HOST,
    REDIS_KEY_PREFIX,
    REDIS_PASSWORD,
    REDIS_PORT,
)

logger = logging.getLogger("stockpit.cache")

# 降级内存缓存：带 TTL 与容量上限，防止不同 key 无限增长
_memory_cache: OrderedDict[str, tuple[float, str]] = OrderedDict()
_MEMORY_TTL_SECONDS = 300
_MEMORY_CACHE_MAX_ITEMS = 500
# Redis 故障冷却：冷却结束后自动尝试回切，不永久降级
_REDIS_RETRY_COOLDOWN_SECONDS = 60.0
_redis_client: Any = None
_redis_failed_at = 0.0


def _key(key: str) -> str:
    """完整 key = REDIS_KEY_PREFIX + ':' + 业务 key。"""
    return f"{REDIS_KEY_PREFIX.rstrip(':')}:{key}"


def _mem_get(key: str) -> str | None:
    entry = _memory_cache.get(key)
    if entry is None:
        return None
    expire_at, payload = entry
    if time.monotonic() > expire_at:
        _memory_cache.pop(key, None)
        return None
    _memory_cache.move_to_end(key)
    return payload


def _mem_set(key: str, payload: str, ttl: int) -> None:
    expire_at = time.monotonic() + min(ttl, _MEMORY_TTL_SECONDS)
    _memory_cache[key] = (expire_at, payload)
    _memory_cache.move_to_end(key)
    while len(_memory_cache) > _MEMORY_CACHE_MAX_ITEMS:
        _memory_cache.popitem(last=False)


def _client() -> Any | None:
    global _redis_client, _redis_failed_at
    if _redis_failed_at and (time.monotonic() - _redis_failed_at) < _REDIS_RETRY_COOLDOWN_SECONDS:
        return None
    if _redis_client is not None:
        return _redis_client
    try:
        import redis  # noqa: PLC0415

        _redis_client = redis.Redis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            db=REDIS_DB,
            password=REDIS_PASSWORD or None,
            decode_responses=True,
            protocol=2,  # 服务端为 Redis 3.2.12，显式 RESP2 避免 HELLO 告警
            socket_timeout=3,
            socket_connect_timeout=3,
        )
        _redis_client.ping()
        _redis_failed_at = 0.0
        return _redis_client
    except Exception as exc:
        logger.warning(
            "[cache] Redis 不可用，%.0f 秒后重试，暂降级进程内存：%s",
            _REDIS_RETRY_COOLDOWN_SECONDS,
            exc,
        )
        _redis_client = None
        _redis_failed_at = time.monotonic()
        return None


def get_json(key: str) -> Any | None:
    """读取 JSON 缓存；未命中或不可用时返回 None，由调用方回源。"""
    client = _client()
    raw = None
    if client is not None:
        try:
            raw = client.get(_key(key))
        except Exception as exc:
            logger.warning("[cache] Redis 读失败，降级内存：%s", exc)
            raw = _mem_get(key)
    else:
        raw = _mem_get(key)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def set_json(key: str, value: Any, ttl: int) -> None:
    """写入 JSON 缓存并附带 TTL；失败仅记录日志，不影响主流程。"""
    payload = json.dumps(value, ensure_ascii=False, default=str)
    client = _client()
    if client is not None:
        try:
            client.set(_key(key), payload, ex=ttl)
            return
        except Exception as exc:
            logger.warning("[cache] Redis 写失败，降级内存：%s", exc)
    _mem_set(key, payload, ttl)


def delete_key(key: str) -> None:
    """删除单个 key；Redis 失败时同步删内存兜底，保持语义一致。"""
    client = _client()
    if client is not None:
        try:
            client.delete(_key(key))
            return
        except Exception as exc:
            logger.warning("[cache] Redis 删除失败，同步删内存兜底：%s", exc)
    _memory_cache.pop(key, None)
