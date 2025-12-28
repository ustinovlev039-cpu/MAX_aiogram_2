from __future__ import annotations

import json
from typing import Any, Dict, Optional, Tuple

from .state import State

Key = Tuple[str, str]  # (scope, entity_id)


class BaseStorage:
    async def get_state(self, key: Key) -> Optional[str]:
        raise NotImplementedError

    async def set_state(self, key: Key, state: Optional[str]) -> None:
        raise NotImplementedError

    async def get_data(self, key: Key) -> Dict[str, Any]:
        raise NotImplementedError

    async def set_data(self, key: Key, data: Dict[str, Any]) -> None:
        raise NotImplementedError

    async def close(self) -> None:
        # optional for storages that hold connections
        return None


class MemoryStorage(BaseStorage):
    def __init__(self):
        self._state: Dict[Key, Optional[str]] = {}
        self._data: Dict[Key, Dict[str, Any]] = {}

    async def get_state(self, key: Key) -> Optional[str]:
        return self._state.get(key)

    async def set_state(self, key: Key, state: Optional[str]) -> None:
        self._state[key] = state

    async def get_data(self, key: Key) -> Dict[str, Any]:
        return dict(self._data.get(key, {}))

    async def set_data(self, key: Key, data: Dict[str, Any]) -> None:
        self._data[key] = dict(data)


class RedisStorage(BaseStorage):
    """Redis-backed FSM storage.

    Requires `redis` (redis-py) package:
        pip install redis

    Notes:
    - State and data are stored in separate keys.
    - TTL can be configured separately for state and data.
    """

    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/0",
        *,
        redis: Any | None = None,
        prefix: str = "aiogram_myself",
        state_ttl: int | None = None,
        data_ttl: int | None = None,
    ):

        self.redis_url = redis_url
        self.prefix = prefix.rstrip(":")
        self.state_ttl = state_ttl
        self.data_ttl = data_ttl

        if redis is not None:
            # Allows testing (and advanced user setups) without importing redis-py.
            self.redis = redis
            self._Redis = None
        else:
            try:
                from redis.asyncio import Redis  # type: ignore
            except Exception as e:  # pragma: no cover
                raise RuntimeError(
                    "RedisStorage requires 'redis' package. Install it via: pip install redis"
                ) from e
            self._Redis = Redis
            self.redis = Redis.from_url(redis_url, decode_responses=True)

    def _k_state(self, key: Key) -> str:
        scope, ent = key
        return f"{self.prefix}:state:{scope}:{ent}"

    def _k_data(self, key: Key) -> str:
        scope, ent = key
        return f"{self.prefix}:data:{scope}:{ent}"

    async def get_state(self, key: Key) -> Optional[str]:
        val = await self.redis.get(self._k_state(key))
        return val if val else None

    async def set_state(self, key: Key, state: Optional[str]) -> None:
        k = self._k_state(key)
        if state is None:
            await self.redis.delete(k)
            return
        if self.state_ttl is None:
            await self.redis.set(k, state)
        else:
            await self.redis.set(k, state, ex=int(self.state_ttl))

    async def get_data(self, key: Key) -> Dict[str, Any]:
        val = await self.redis.get(self._k_data(key))
        if not val:
            return {}
        try:
            data = json.loads(val)
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    async def set_data(self, key: Key, data: Dict[str, Any]) -> None:
        k = self._k_data(key)
        if not data:
            await self.redis.delete(k)
            return
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        if self.data_ttl is None:
            await self.redis.set(k, payload)
        else:
            await self.redis.set(k, payload, ex=int(self.data_ttl))

    async def close(self) -> None:
        try:
            await self.redis.close()
        except Exception:
            pass
