from __future__ import annotations

from typing import Awaitable, Callable, Optional, TYPE_CHECKING, Union
import re

if TYPE_CHECKING:
    from .dispatcher import Context

FilterResult = Union[bool, Awaitable[bool]]
Filter = Callable[["Context"], FilterResult]

class UpdateType:
    def __init__(self, *types: str):
        self.types = set(types)

    def __call__(self, ctx: "Context") -> bool:
        return ctx.update.update_type in self.types

class Text:
    def __init__(self, contains: Optional[str] = None, equals: Optional[str] = None, regexp: str | None = None):
        self.contains = contains
        self.equals = equals
        self.regexp = re.compile(regexp) if regexp else None

    def __call__(self, ctx: "Context") -> bool:
        t = ctx.text
        if t is None:
            return False
        if self.equals is not None and t != self.equals:
            return False
        if self.contains is not None and self.contains not in t:
            return False
        if self.regexp is not None and not self.regexp.search(t):
            return False
        return True

class Command:
    """
    Minimal command filter for MAX messages (works with classic `/start` style).
    """
    def __init__(self, *commands: str, prefix: str = "/"):
        self.commands = {c.lstrip(prefix) for c in commands}
        self.prefix = prefix

    def __call__(self, ctx: "Context") -> bool:
        t = ctx.text or ""
        if not t.startswith(self.prefix):
            return False
        cmd = t[len(self.prefix):].split()[0]
        # support /start@botname
        cmd = cmd.split("@", 1)[0]
        return cmd in self.commands

class StateFilter:
    def __init__(self, *states: str):
        self.states = set(states)

    async def __call__(self, ctx: "Context") -> bool:
        current = await ctx.fsm.get_state()
        return current in self.states

class CallbackData:
    def __init__(self, equals: Optional[str] = None, regexp: str | None = None, startswith: str | None = None):
        self.equals = equals
        self.startswith = startswith
        self.regexp = re.compile(regexp) if regexp else None

    def __call__(self, ctx: "Context") -> bool:
        cq = ctx.callback_query
        if cq is None or cq.data is None:
            return False
        data = cq.data
        if self.equals is not None and data != self.equals:
            return False
        if self.startswith is not None and not data.startswith(self.startswith):
            return False
        if self.regexp is not None and not self.regexp.search(data):
            return False
        return True
