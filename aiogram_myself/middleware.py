from __future__ import annotations

from typing import Awaitable, Callable, Protocol

from .dispatcher import Context


class BaseMiddleware(Protocol):
    async def __call__(self, ctx: Context, call_next: Callable[[], Awaitable[None]]) -> None:
        ...
