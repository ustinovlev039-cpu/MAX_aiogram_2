from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional, Pattern, Union, TYPE_CHECKING
import re

if TYPE_CHECKING:
    from .dispatcher import Context

Predicate = Callable[["Context"], bool]

def _safe_get(obj: Any, key: str) -> Any:
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)

@dataclass(frozen=True)
class _Expr:
    getter: Callable[["Context"], Any]

    def __getattr__(self, item: str) -> "_Expr":
        return _Expr(lambda ctx, g=self.getter, it=item: _safe_get(g(ctx), it))

    def __getitem__(self, item: str) -> "_Expr":
        return _Expr(lambda ctx, g=self.getter, it=item: _safe_get(g(ctx), it))

    # comparisons create conditions
    def __eq__(self, other: Any) -> "_Cond":  # type: ignore[override]
        return _Cond(lambda ctx, g=self.getter, o=other: g(ctx) == o)

    def __ne__(self, other: Any) -> "_Cond":  # type: ignore[override]
        return _Cond(lambda ctx, g=self.getter, o=other: g(ctx) != o)

    def contains(self, part: str) -> "_Cond":
        return _Cond(lambda ctx, g=self.getter, p=part: (g(ctx) is not None) and (p in str(g(ctx))))

    def startswith(self, prefix: str) -> "_Cond":
        return _Cond(lambda ctx, g=self.getter, p=prefix: (g(ctx) is not None) and str(g(ctx)).startswith(p))

    def endswith(self, suffix: str) -> "_Cond":
        return _Cond(lambda ctx, g=self.getter, s=suffix: (g(ctx) is not None) and str(g(ctx)).endswith(s))

    def in_(self, items: Any) -> "_Cond":
        return _Cond(lambda ctx, g=self.getter, it=items: g(ctx) in it)

    def regexp(self, pattern: Union[str, Pattern[str]]) -> "_Cond":
        rx = re.compile(pattern) if isinstance(pattern, str) else pattern
        return _Cond(lambda ctx, g=self.getter, r=rx: (g(ctx) is not None) and bool(r.search(str(g(ctx)))))

@dataclass(frozen=True)
class _Cond:
    pred: Predicate

    def __call__(self, ctx: "Context") -> bool:
        return bool(self.pred(ctx))

    def __and__(self, other: Predicate) -> "_Cond":
        return _Cond(lambda ctx, a=self, b=other: a(ctx) and b(ctx))

    def __or__(self, other: Predicate) -> "_Cond":
        return _Cond(lambda ctx, a=self, b=other: a(ctx) or b(ctx))

    def __invert__(self) -> "_Cond":
        return _Cond(lambda ctx, a=self: not a(ctx))

class _Root(_Expr):
    """Root expression. By default points to ctx.event (message/callback/bot_started)."""
    def __init__(self):
        super().__init__(lambda ctx: ctx.event)

    @property
    def update(self) -> _Expr:
        return _Expr(lambda ctx: ctx.update)

    @property
    def raw_update(self) -> _Expr:
        return _Expr(lambda ctx: ctx.raw_update)

    @property
    def message(self) -> _Expr:
        return _Expr(lambda ctx: ctx.message)

    @property
    def callback_query(self) -> _Expr:
        return _Expr(lambda ctx: ctx.callback_query)

    @property
    def bot_started(self) -> _Expr:
        return _Expr(lambda ctx: ctx.bot_started)

F = _Root()
