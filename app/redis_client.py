import json
import logging
from typing import Any

import redis.asyncio as redis

from app.config import get_settings

logger = logging.getLogger(__name__)

_redis_client: redis.Redis | None = None


async def connect_redis() -> None:
    """Initialize the Redis connection."""
    global _redis_client
    settings = get_settings()
    try:
        _redis_client = redis.from_url(
            settings.resolved_redis_url,
            decode_responses=True,
            socket_connect_timeout=5,
        )
        await _redis_client.ping()
        logger.info("Redis connected: %s", settings.resolved_redis_url)
    except Exception as e:
        logger.warning("Redis connection failed (app will run without cache): %s", e)
        _redis_client = None


async def close_redis() -> None:
    """Close the Redis connection."""
    global _redis_client
    if _redis_client:
        await _redis_client.aclose()
        _redis_client = None
        logger.info("Redis connection closed")


def get_redis() -> redis.Redis | None:
    """Return the current Redis client (may be None)."""
    return _redis_client


async def cache_get(key: str) -> Any | None:
    """Get a value from cache. Returns None if Redis unavailable or key missing."""
    client = get_redis()
    if client is None:
        return None
    try:
        value = await client.get(key)
        if value is not None:
            return json.loads(value)
    except Exception as e:
        logger.warning("Redis cache_get error for key '%s': %s", key, e)
    return None


async def cache_set(key: str, value: Any, ttl: int = 60) -> None:
    """Set a value in cache with TTL. Silently fails if Redis unavailable."""
    client = get_redis()
    if client is None:
        return
    try:
        await client.set(key, json.dumps(value, default=str), ex=ttl)
    except Exception as e:
        logger.warning("Redis cache_set error for key '%s': %s", key, e)


async def cache_delete(key: str) -> None:
    """Delete a key from cache. Silently fails if Redis unavailable."""
    client = get_redis()
    if client is None:
        return
    try:
        await client.delete(key)
    except Exception as e:
        logger.warning("Redis cache_delete error for key '%s': %s", key, e)


async def cache_delete_pattern(pattern: str) -> None:
    """Delete all keys matching a pattern. Silently fails if Redis unavailable."""
    client = get_redis()
    if client is None:
        return
    try:
        cursor = 0
        while True:
            cursor, keys = await client.scan(cursor=cursor, match=pattern, count=100)
            if keys:
                await client.delete(*keys)
            if cursor == 0:
                break
    except Exception as e:
        logger.warning("Redis cache_delete_pattern error for '%s': %s", pattern, e)
