from __future__ import annotations

from dataclasses import dataclass
from typing import Awaitable, Callable, List, Pattern, Sequence, Union, Iterable
import re

from .filters import Filter

Handler = Callable[..., Awaitable[object] | object]

RouterMiddlewareFn = Callable[[object, Callable[[], Awaitable[None]]], Awaitable[None]]

@dataclass(slots=True)
class Route:
    event: str              # "message" | "callback_query" | "bot_started" | ...
    filters: List[Filter]
    handler: Handler

class Router:
    def __init__(self) -> None:
        self.routes: List[Route] = []
        self.subrouters: List["Router"] = []
        self._router_middlewares: List[RouterMiddlewareFn] = []

    def include_router(self, router: "Router") -> None:
        self.subrouters.append(router)

    def middleware(self, fn: RouterMiddlewareFn) -> RouterMiddlewareFn:
        """Register router-level middleware (applies to this router and its subrouters)."""
        self._router_middlewares.append(fn)
        return fn

    def _iter_routes(self) -> Sequence[Route]:
        # kept for backward-compatibility
        for rt, _mw_chain in self.iter_routes_with_middlewares():
            yield rt

    def iter_routes_with_middlewares(self) -> Iterable[tuple[Route, List[RouterMiddlewareFn]]]:
        """Iterate routes along with accumulated router-level middlewares."""
        yield from self._iter_routes_mw(acc=[])

    def _iter_routes_mw(self, acc: List[RouterMiddlewareFn]) -> Iterable[tuple[Route, List[RouterMiddlewareFn]]]:
        chain = acc + list(self._router_middlewares)
        for rt in self.routes:
            yield rt, chain
        for r in self.subrouters:
            yield from r._iter_routes_mw(chain)

    async def _check_filters(self, filters: Sequence[Filter], ctx) -> bool:
        for flt in filters:
            res = flt(ctx)
            if hasattr(res, "__await__"):
                res = await res
            if not res:
                return False
        return True

    def _on(self, event: str, *filters: Filter):
        def deco(fn: Handler) -> Handler:
            self.routes.append(Route(event=event, filters=list(filters), handler=fn))
            return fn
        return deco

    # universal update handler (aiogram-ish)
    def update(self, *filters: Filter):
        """Handle *any* incoming update (regardless of update_type)."""
        return self._on("update", *filters)

    def on(self, update_type: str, *filters: Filter):
        """Handle update by its raw update_type value (MAX update_type)."""
        def _type_filter(ctx) -> bool:
            return ctx.update.update_type == update_type
        return self._on("update", _type_filter, *filters)

    def event(self, update_type: str, *filters: Filter):
        """Handle an update by emitting event equal to the raw update_type.

        This is slightly faster and more aiogram-like than .on(), because it does not need an extra filter.
        It works because Dispatcher always emits the raw update_type as an event.
        """
        return self._on(update_type, *filters)

    # aiogram-like decorators
    def message(self, *filters: Filter):
        return self._on("message", *filters)

    def callback_query(self, *filters: Filter):
        return self._on("callback_query", *filters)

    # backward compatible alias
    def callback(self, *filters: Filter):
        return self.callback_query(*filters)

    def bot_started(self, *filters: Filter):
        return self._on("bot_started", *filters)

    # --- common MAX update types (convenience) ---
    def message_created(self, *filters: Filter):
        return self._on("message_created", *filters)

    def message_callback(self, *filters: Filter):
        return self._on("message_callback", *filters)

    def message_edited(self, *filters: Filter):
        return self._on("message_edited", *filters)

    def message_removed(self, *filters: Filter):
        return self._on("message_removed", *filters)

    def bot_added(self, *filters: Filter):
        return self._on("bot_added", *filters)

    def bot_removed(self, *filters: Filter):
        return self._on("bot_removed", *filters)

    # ergonomics inspired by telegraf/aiogram users expectations
    def hears(
        self,
        trigger: Union[str, Sequence[str], Pattern[str]],
        *filters: Filter,
        ignore_case: bool = True,
    ):
        """Shortcut for matching message text.

        Examples:
            @router.hears('hello')
            @router.hears(['hi', 'hello'])
            @router.hears(re.compile(r'^/start'))
        """
        rx: Pattern[str] | None = None
        if isinstance(trigger, re.Pattern):
            rx = trigger
        elif not isinstance(trigger, str):
            values = set(str(x) for x in trigger)
        else:
            values = {trigger}

        def _flt(ctx) -> bool:
            text = ctx.text
            if text is None:
                return False
            t = text
            if ignore_case:
                t = t.casefold()
            if rx is not None:
                return bool(rx.search(text))
            if ignore_case:
                return t in {v.casefold() for v in values}
            return t in values

        return self.message(_flt, *filters)

    def action(
        self,
        trigger: Union[str, Pattern[str]],
        *filters: Filter,
        startswith: bool = False,
        ignore_case: bool = False,
    ):
        """Shortcut for matching callback data.

        Examples:
            @router.action('buy')
            @router.action('cart:', startswith=True)
            @router.action(re.compile(r'^page:\d+$'))
        """
        rx: Pattern[str] | None = trigger if isinstance(trigger, re.Pattern) else None
        trg = str(trigger) if not isinstance(trigger, re.Pattern) else ""

        def _flt(ctx) -> bool:
            cq = ctx.callback_query
            if cq is None or cq.data is None:
                return False
            data = cq.data
            if rx is not None:
                return bool(rx.search(data))
            if ignore_case:
                data_cmp = data.casefold()
                trg_cmp = trg.casefold()
            else:
                data_cmp = data
                trg_cmp = trg
            return data_cmp.startswith(trg_cmp) if startswith else (data_cmp == trg_cmp)

        return self.callback_query(_flt, *filters)
