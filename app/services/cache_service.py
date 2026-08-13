import os
import time
import json
from typing import Any, Optional

# In‑memory fallback
_memory_cache = {}

# Try to import Redis
try:
    import redis
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    redis_client = redis.from_url(REDIS_URL, decode_responses=True)
    redis_client.ping()
    print("Redis connected – using distributed cache")
    USE_REDIS = True
except Exception:
    print("Redis unavailable – using in‑memory cache fallback")
    USE_REDIS = False

def cache_get(key: str) -> Optional[Any]:
    if USE_REDIS:
        try:
            val = redis_client.get(key)
            return json.loads(val) if val else None
        except:
            return None
    # In‑memory fallback
    entry = _memory_cache.get(key)
    if entry and entry["expires"] > time.time():
        return entry["value"]
    return None

def cache_set(key: str, value: Any, ttl: int = 30):
    if USE_REDIS:
        try:
            redis_client.setex(key, ttl, json.dumps(value))
        except:
            pass
        return
    # In‑memory fallback
    _memory_cache[key] = {"value": value, "expires": time.time() + ttl}

def cache_del_pattern(prefix: str):
    if USE_REDIS:
        try:
            keys = redis_client.keys(f"{prefix}*")
            if keys:
                redis_client.delete(*keys)
        except:
            pass
        return
    # In‑memory fallback
    for key in list(_memory_cache.keys()):
        if key.startswith(prefix):
            del _memory_cache[key]

def cache_clear():
    if USE_REDIS:
        try:
            redis_client.flushdb()
        except:
            pass
        return
    _memory_cache.clear()