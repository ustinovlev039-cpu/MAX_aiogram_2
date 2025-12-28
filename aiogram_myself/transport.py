from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Protocol, Tuple

import aiohttp

Json = Dict[str, Any]


class Transport(Protocol):
    """Small abstraction over HTTP.

    Used mainly to make the framework easy to test.
    """

    async def request(
        self,
        method: str,
        url: str,
        *,
        params: Json | None = None,
        json: Any | None = None,
        data: Any | None = None,
        headers: Json | None = None,
    ) -> Tuple[int, Dict[str, str], str]:
        """Return (status, headers, body_text)."""

    async def close(self) -> None:
        ...


@dataclass
class AiohttpTransport:
    session: aiohttp.ClientSession | None = None

    def __post_init__(self) -> None:
        self._own_session = self.session is None

    @property
    def _session(self) -> aiohttp.ClientSession:
        if self.session is None:
            self.session = aiohttp.ClientSession()
            self._own_session = True
        return self.session

    async def request(
        self,
        method: str,
        url: str,
        *,
        params: Json | None = None,
        json: Any | None = None,
        data: Any | None = None,
        headers: Json | None = None,
    ) -> Tuple[int, Dict[str, str], str]:
        async with self._session.request(method, url, params=params, json=json, data=data, headers=headers) as resp:
            text = await resp.text()
            return resp.status, dict(resp.headers), text

    async def close(self) -> None:
        if self._own_session and self.session is not None:
            await self.session.close()


class FakeTransport:
    """A tiny deterministic transport for unit tests.

    You can queue a sequence of responses; each request pops the next response.
    """

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self._queue: list[tuple[int, Dict[str, str], str]] = []

    def queue_response(self, *, status: int = 200, body: str = "{}", headers: Optional[Dict[str, str]] = None) -> None:
        self._queue.append((int(status), dict(headers or {}), str(body)))

    async def request(
        self,
        method: str,
        url: str,
        *,
        params: Json | None = None,
        json: Any | None = None,
        data: Any | None = None,
        headers: Json | None = None,
    ) -> Tuple[int, Dict[str, str], str]:
        self.calls.append({"method": method, "url": url, "params": params, "json": json, "data": data, "headers": headers})
        if not self._queue:
            raise RuntimeError("FakeTransport has no queued responses")
        return self._queue.pop(0)

    async def close(self) -> None:
        return None
