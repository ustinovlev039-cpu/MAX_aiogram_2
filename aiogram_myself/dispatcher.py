from __future__ import annotations

import asyncio
import inspect
import logging
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence
from typing import get_type_hints

from .bot import Bot
from .router import Router, Route, RouterMiddlewareFn
from .types import Update, Message, CallbackQuery, BotStarted
from .fsm.context import FSMContext
from .fsm.storage import BaseStorage, MemoryStorage, Key
from .exceptions import SkipHandler, StopPropagation
from .utils.callback_data import CallbackData as CallbackDataModel

log = logging.getLogger("aiogram_myself")

MiddlewareFn = Callable[["Context", Callable[[], Awaitable[None]]], Awaitable[None]]
ErrorHandler = Callable[[Exception, "Context"], Awaitable[bool] | bool]

@dataclass(slots=True)
class Context:
    bot: Bot
    update: Update
    raw_update: dict
    fsm: FSMContext
    event_type: str
    message: Optional[Message] = None
    callback_query: Optional[CallbackQuery] = None
    bot_started: Optional[BotStarted] = None
    data: Dict[Any, Any] = field(default_factory=dict)

    @property
    def event(self) -> Any:
        # fallback to Update itself so F.* expressions keep working
        return self.message or self.callback_query or self.bot_started or self.update

    @property
    def text(self) -> Optional[str]:
        return self.message.text if self.message else None

    @property
    def chat_id(self) -> Optional[int]:
        if self.message:
            return self.message.chat_id
        if self.bot_started:
            return self.bot_started.chat_id
        # callback query may contain message
        if self.callback_query and self.callback_query.message:
            return self.callback_query.message.chat_id
        return None

    @property
    def user_id(self) -> Optional[int]:
        if self.message:
            return self.message.user_id
        if self.bot_started and self.bot_started.from_user:
            return self.bot_started.from_user.id
        if self.callback_query and self.callback_query.from_user:
            return self.callback_query.from_user.id
        return None

class Dispatcher(Router):
    """
    A small aiogram-inspired dispatcher adapted to MAX API.

    - Routers with include_router()
    - Middlewares
    - Polling (GET /updates)
    """

    def __init__(self, *, storage: BaseStorage | None = None) -> None:
        super().__init__()
        self.storage: BaseStorage = storage or MemoryStorage()
        self._middlewares: List[MiddlewareFn] = []
        self._error_handlers: List[ErrorHandler] = []
        # aiogram 3-like: user-defined context data for dependency injection
        self.data: Dict[str, Any] = {}

    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self.data[key] = value

    def middleware(self, fn: MiddlewareFn) -> MiddlewareFn:
        self._middlewares.append(fn)
        return fn

    def errors(self) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        def deco(fn: Callable[..., Any]) -> Callable[..., Any]:
            async def _wrap(exc: Exception, ctx: Context) -> bool:
                res = fn(exc, ctx)
                if inspect.isawaitable(res):
                    res = await res
                return bool(res)
            self._error_handlers.append(_wrap)
            return fn
        return deco

    async def _handle_error(self, exc: Exception, ctx: Context) -> None:
        for eh in self._error_handlers:
            try:
                handled = eh(exc, ctx)
                if inspect.isawaitable(handled):
                    handled = await handled
                if handled:
                    return
            except Exception:
                log.exception("Error handler crashed")
        raise exc

    def _fsm_key(self, upd: Update) -> Key:
        """Best-effort FSM key extraction.

        We try to bind state to chat if possible, otherwise to user, otherwise to a global key.
        """
        chat_id: int | None = None
        user_id: int | None = None

        if upd.message:
            chat_id = upd.message.chat_id
            user_id = upd.message.user_id or (upd.message.from_user.id if upd.message.from_user else None)  # type: ignore[union-attr]

        if upd.callback_query:
            if upd.callback_query.message and upd.callback_query.message.chat_id is not None:
                chat_id = upd.callback_query.message.chat_id
            if upd.callback_query.from_user:
                user_id = upd.callback_query.from_user.id

        if upd.bot_started:
            chat_id = upd.bot_started.chat_id or chat_id
            if upd.bot_started.from_user:
                user_id = upd.bot_started.from_user.id

        if chat_id is not None:
            return ("chat", str(chat_id))
        if user_id is not None:
            return ("user", str(user_id))
        return ("global", "0")

    async def feed_update(self, bot: Bot, raw: dict) -> None:
        upd = Update(raw, bot=bot)

        # Build best-effort context payloads.
        #
        # We deliberately support *any* MAX update_type by:
        # - always emitting 'update'
        # - always emitting the raw update_type (e.g. 'message_created', 'message_callback', 'bot_started', ...)
        # - emitting high-level category events when we can (message/callback_query/bot_started)

        message: Optional[Message] = upd.message
        callback_query: Optional[CallbackQuery] = upd.callback_query
        bot_started: Optional[BotStarted] = upd.bot_started

        event_types: List[str] = ["update"]
        if upd.update_type:
            event_types.append(upd.update_type)
        if message is not None:
            event_types.append("message")
        if callback_query is not None:
            event_types.append("callback_query")
        if bot_started is not None:
            event_types.append("bot_started")

        key = self._fsm_key(upd)
        fsm = FSMContext(storage=self.storage, key=key)
        ctx = Context(
            bot=bot,
            update=upd,
            raw_update=raw,
            fsm=fsm,
            # `event_type` is used only by filters/middlewares; handlers are called per-event below.
            event_type=event_types[-1],
            message=message,
            callback_query=callback_query,
            bot_started=bot_started,
            data={},
        )

        async def call_route_with_mw(rt: Route, mw_chain: List[RouterMiddlewareFn]) -> None:
            """Run router-level middlewares, then the handler."""
            idx2 = 0

            async def call_next2() -> None:
                nonlocal idx2
                if idx2 >= len(mw_chain):
                    return await self._call_handler(rt.handler, ctx)
                mw = mw_chain[idx2]
                idx2 += 1
                return await mw(ctx, call_next2)

            await call_next2()

        async def call_handlers() -> None:
            # Prepare routes once (includes router-level middleware chains)
            all_routes = list(self.iter_routes_with_middlewares())

            for et in event_types:
                ctx.event_type = et
                routes = [(rt, mws) for (rt, mws) in all_routes if rt.event == et]
                for rt, mw_chain in routes:
                    if await self._check_filters(rt.filters, ctx):
                        try:
                            await call_route_with_mw(rt, mw_chain)
                        except SkipHandler:
                            continue
                        except StopPropagation:
                            return
                        except Exception as e:
                            await self._handle_error(e, ctx)

        # middleware chain
        idx = 0

        async def call_next() -> None:
            nonlocal idx
            if idx >= len(self._middlewares):
                return await call_handlers()
            mw = self._middlewares[idx]
            idx += 1
            return await mw(ctx, call_next)

        try:
            return await call_next()
        except StopPropagation:
            return None

    async def _call_handler(self, handler: Callable[..., Any], ctx: Context) -> Any:
        sig = inspect.signature(handler)
        try:
            type_hints = get_type_hints(handler)
        except Exception:
            type_hints = {}
        kwargs: Dict[str, Any] = {}
        args: List[Any] = []

        # data bag (aiogram-like)
        data: Dict[str, Any] = {
            "bot": ctx.bot,
            "update": ctx.update,
            "event": ctx.event,
            "message": ctx.message,
            "callback_query": ctx.callback_query,
            "bot_started": ctx.bot_started,
            "state": ctx.fsm,
            "fsm": ctx.fsm,
            "raw_update": ctx.raw_update,
            "ctx": ctx,
        }

        # per-update data injected by filters/middlewares (aiogram-ish)
        if ctx.data:
            for k, v in ctx.data.items():
                # do not let per-update data override core keys
                if k not in data:
                    data[k] = v


        # user-defined DI data (aiogram-ish)
        if self.data:
            # don't let user override core keys accidentally
            for k, v in self.data.items():
                data.setdefault(k, v)

        # per-update data produced by filters (e.g. CallbackData.filter())
        if ctx.data:
            for k, v in ctx.data.items():
                data.setdefault(k, v)

        for name, p in sig.parameters.items():
            if p.kind in (p.VAR_POSITIONAL,):
                continue
            if p.kind == p.VAR_KEYWORD:
                kwargs.update(data)
                continue

            ann = type_hints.get(name, p.annotation)
            value = None
            if ann is Context:
                value = ctx
            elif ann is Bot:
                value = ctx.bot
            elif ann is Update:
                value = ctx.update
            elif ann is Message:
                value = ctx.message
            elif ann is CallbackQuery:
                value = ctx.callback_query
            elif ann is BotStarted:
                value = ctx.bot_started
            elif ann is FSMContext:
                value = ctx.fsm
            elif isinstance(ann, type) and issubclass(ann, CallbackDataModel):
                # parsed callback data object injected by CallbackData.filter()
                value = ctx.data.get(ann) or ctx.data.get('callback_data')

            else:
                # name-based injection
                if name in data:
                    value = data[name]
                elif name == "callback":
                    value = ctx.callback_query
                elif name == "state":
                    value = ctx.fsm
                elif name == "event":
                    value = ctx.event

            if value is None and p.default is inspect._empty:
                # if it's required and we don't have value, pass ctx as fallback
                value = ctx

            if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD):
                args.append(value)
            else:
                kwargs[name] = value

        res = handler(*args, **kwargs)
        if inspect.isawaitable(res):
            return await res
        return res

    async def start_polling(
        self,
        bot: Bot,
        *,
        timeout: int = 30,
        limit: int = 100,
        allowed_updates: Sequence[str] | None = None,
    ) -> None:
        """
        Long polling via GET /updates (recommended for development/testing in MAX docs).
        """
        marker: int | None = None
        backoff = 1.0

        # if user doesn't set allowed_updates, ask for common ones
        if allowed_updates is None:
            allowed_updates = ("message_created", "message_callback", "bot_started")

        while True:
            try:
                payload = await bot.get_updates(marker=marker, timeout=timeout, limit=limit, types=allowed_updates)
                updates = payload.get("updates", []) or []
                marker = payload.get("marker", marker)

                for u in updates:
                    if isinstance(u, dict):
                        await self.feed_update(bot, u)

                backoff = 1.0
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Polling error")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2.0, 30.0)

    async def start_webhook(
        self,
        bot: Bot,
        *,
        host: str = "0.0.0.0",
        port: int = 8080,
        path: str = "/max/webhook",
        secret: str | None = None,
        setup_webhook_url: str | None = None,
        update_types: Sequence[str] | None = None,
        cleanup_webhook: bool = True,
        client_max_size: int = 2 * 1024 * 1024,
    ) -> None:
        """Start an aiohttp webhook server and (optionally) register the webhook in MAX.

        This is intentionally close to aiogram's webhook ergonomics, but adapted
        to MAX's `/subscriptions` API.

        Args:
            bot: Bot instance
            host/port/path: where to bind aiohttp server
            secret: if set, validates `X-Max-Bot-Api-Secret` header
            setup_webhook_url: if set, will call `bot.set_webhook(url=..., secret=...)` before serving
            update_types: update types for webhook registration (MAX update_types)
        """
        from aiohttp import web
        import hmac

        if setup_webhook_url is not None:
            await bot.set_webhook(
                url=setup_webhook_url,
                update_types=update_types,
                secret=secret,
            )

        async def handler(request: web.Request) -> web.Response:
            if secret is not None:
                hdr = request.headers.get("X-Max-Bot-Api-Secret")
                # constant-time compare to avoid timing attacks
                if hdr is None or not hmac.compare_digest(hdr, secret):
                    return web.json_response({"ok": False, "error": "Bad secret"}, status=403)

            try:
                payload = await request.json()
            except Exception:
                return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

            # MAX can send a single update object or a wrapper with `updates` list.
            try:
                if isinstance(payload, dict) and "update_type" in payload:
                    await self.feed_update(bot, payload)
                elif isinstance(payload, dict) and isinstance(payload.get("updates"), list):
                    for u in payload["updates"]:
                        if isinstance(u, dict):
                            await self.feed_update(bot, u)
            except Exception:
                log.exception("Webhook handler error")
                return web.json_response({"ok": False}, status=500)

            return web.json_response({"ok": True})

        app = web.Application(client_max_size=client_max_size)
        app.router.add_post(path, handler)

        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, host=host, port=port)
        await site.start()

        log.info("Webhook server started on http://%s:%s%s", host, port, path)

        # run until cancelled
        stop_event = asyncio.Event()
        try:
            await stop_event.wait()
        except asyncio.CancelledError:
            pass
        finally:
            # Best-effort: clean up the subscription we created.
            if cleanup_webhook and setup_webhook_url is not None:
                try:
                    await bot.delete_webhook(url=setup_webhook_url)
                except Exception:
                    log.exception("Failed to delete webhook subscription")

            await runner.cleanup()


    async def close(self) -> None:
        """Close resources (e.g., storage connections)."""
        try:
            await self.storage.close()
        except Exception:
            pass

    async def shutdown(self) -> None:
        # aiogram-like alias
        await self.close()
