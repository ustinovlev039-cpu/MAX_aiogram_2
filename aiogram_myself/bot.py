from __future__ import annotations

import asyncio
import json
import random
from urllib.parse import urlsplit
from dataclasses import dataclass, field
from typing import Any, Dict, Sequence

import aiohttp

from .keyboards.inline import InlineKeyboardMarkup
from .transport import Transport, AiohttpTransport

Json = Dict[str, Any]


def _try_parse_json(s: str):
    try:
        return json.loads(s)
    except Exception:
        return None


def _is_attachment_not_ready(body_text: str) -> bool:
    obj = _try_parse_json(body_text)
    return isinstance(obj, dict) and obj.get('code') == 'attachment.not.ready'


class MaxAPIError(RuntimeError):
    def __init__(self, status: int, body: str, headers: Dict[str, str] | None = None):
        super().__init__(f"MAX API error {status}: {body}")
        self.status = status
        self.body = body
        self.headers = headers or {}


@dataclass(slots=True)
class _RateLimiter:
    """Very small async pacer (average-rate limiter).

    It enforces a minimum delay between requests across all coroutines.
    This is intentionally dependency-free.
    """

    rps: float

    _lock: asyncio.Lock = field(init=False, repr=False)
    _next_at: float = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._lock = asyncio.Lock()
        self._next_at = 0.0

    async def acquire(self) -> None:
        if self.rps <= 0:
            return
        interval = 1.0 / self.rps
        loop = asyncio.get_running_loop()
        async with self._lock:
            now = loop.time()
            if now < self._next_at:
                await asyncio.sleep(self._next_at - now)
                now = loop.time()
            self._next_at = now + interval


class Bot:
    """Minimal async client for MAX Bot API."""

    def __init__(
        self,
        token: str,
        *,
        base_url: str = "https://platform-api.max.ru",
        session: aiohttp.ClientSession | None = None,
        transport: Transport | None = None,
        requests_per_second: float | None = 25.0,
        max_retries: int = 5,
        retry_backoff_base: float = 0.5,
    ):
        self.token = token
        self.base_url = base_url.rstrip("/")
        self._transport: Transport = transport or AiohttpTransport(session=session)
        self._own_transport = transport is None
        self._rate_limiter = _RateLimiter(requests_per_second) if requests_per_second else None
        self._max_retries = max(0, int(max_retries))
        self._retry_backoff_base = max(0.05, float(retry_backoff_base))

    async def __aenter__(self) -> "Bot":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._own_transport and hasattr(self._transport, "close"):
            await self._transport.close()

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Json | None = None,
        json_body: Any | None = None,
        data: Any | None = None,
        headers: Json | None = None,
        allow_external_auth: bool = False,
    ) -> Any:
        # Some API calls (uploads) return absolute URLs.
        url = path if path.startswith("http://") or path.startswith("https://") else f"{self.base_url}{path}"

        # SECURITY: never leak bot token to an arbitrary external URL.
        # For uploads MAX may return an upload URL on a different host, and that host
        # may still require Authorization. In that case callers must explicitly set
        # allow_external_auth=True.
        base_host = urlsplit(self.base_url).netloc
        req_host = urlsplit(url).netloc
        is_external = bool(req_host) and req_host != base_host
        if is_external and not allow_external_auth:
            raise ValueError(
                "Refusing to send request to external URL with bot Authorization header. "
                "If this is an upload URL returned by MAX, call with allow_external_auth=True."
            )

        hdrs: Json = {"Authorization": self.token}
        if headers:
            hdrs.update(headers)
        if json_body is not None and data is not None:
            raise ValueError("Provide only one: json_body or data")
        if json_body is not None:
            hdrs.setdefault("Content-Type", "application/json")

        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            if self._rate_limiter is not None:
                await self._rate_limiter.acquire()

            try:
                status, resp_headers, text = await self._transport.request(
                    method, url, params=params, json=json_body, data=data, headers=hdrs
                )

                if status >= 400:
                    # retry only on 429 and 5xx
                    if status == 429 or 500 <= status <= 599:
                        last_exc = MaxAPIError(status, text, headers=resp_headers)
                        await self._sleep_before_retry(resp_headers, attempt)
                        continue
                    raise MaxAPIError(status, text, headers=resp_headers)

                if not text:
                    return None
                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    return text

            except (aiohttp.ClientError, asyncio.TimeoutError) as e:

                last_exc = e
                await self._sleep_before_retry(None, attempt)
                continue

        # retries exhausted
        if last_exc:
            raise last_exc
        raise RuntimeError("Request failed with unknown error")

    async def _sleep_before_retry(self, headers: Dict[str, str] | None, attempt: int) -> None:
        if attempt >= self._max_retries:
            return
        # Respect Retry-After if present
        retry_after = None
        if headers is not None:
            ra = headers.get("Retry-After")
            if ra:
                try:
                    retry_after = float(ra)
                except ValueError:
                    retry_after = None
        if retry_after is None:
            # exponential backoff with small jitter
            base = self._retry_backoff_base * (2 ** attempt)
            retry_after = base + random.uniform(0, base * 0.1)
        await asyncio.sleep(retry_after)

    # ---------- MAX endpoints wrappers ----------

    async def get_updates(
        self,
        *,
        marker: int | None = None,
        limit: int = 100,
        timeout: int = 30,
        types: Sequence[str] | None = None,
    ) -> Json:
        params: Json = {"limit": limit, "timeout": timeout}
        if marker is not None:
            params["marker"] = marker
        if types:
            params["types"] = ",".join(types)
        return await self.request("GET", "/updates", params=params)

    async def send_message(
        self,
        *,
        chat_id: int | None = None,
        user_id: int | None = None,
        text: str | None = None,
        attachments: list[Json] | None = None,
        reply_markup: Json | InlineKeyboardMarkup | None = None,
        notify: bool = True,
        format: str | None = None,
        disable_link_preview: bool | None = None,
        wait_attachment_ready: bool = False,
        attachment_retry_attempts: int = 6,
        attachment_retry_backoff_base: float = 0.6,
        attachment_retry_max: float = 10.0,
    ) -> Json:
        """Send a message (POST /messages).

        If you just uploaded a file and immediately send it as an attachment,
        MAX can respond with `attachment.not.ready`. The docs recommend retrying
        with an increasing delay.

        Set `wait_attachment_ready=True` to enable this behaviour.
        """

        if (chat_id is None) == (user_id is None):
            raise ValueError("Provide exactly one: chat_id or user_id")

        params: Json = {}
        if chat_id is not None:
            params["chat_id"] = chat_id
        if user_id is not None:
            params["user_id"] = user_id
        if disable_link_preview is not None:
            params["disable_link_preview"] = disable_link_preview

        # Merge attachments + reply_markup (aiogram-like)
        at: list[Json] = []
        if attachments:
            at.extend(list(attachments))
        if reply_markup is not None:
            if hasattr(reply_markup, "as_attachment"):
                at.append(reply_markup.as_attachment())  # InlineKeyboardMarkup
            else:
                at.append(reply_markup)  # raw attachment dict

        body: Json = {"notify": notify}
        if text is not None:
            body["text"] = text
        if at:
            body["attachments"] = at
        if format is not None:
            body["format"] = format

        if not wait_attachment_ready:
            return await self.request("POST", "/messages", params=params, json_body=body)

        # Retry on attachment.not.ready (usually 400 with a JSON body).
        attempts = max(1, int(attachment_retry_attempts))
        base = max(0.05, float(attachment_retry_backoff_base))
        mx = max(base, float(attachment_retry_max))

        for i in range(attempts):
            try:
                return await self.request("POST", "/messages", params=params, json_body=body)
            except MaxAPIError as e:
                if not _is_attachment_not_ready(e.body) or i == attempts - 1:
                    raise
                delay = min(mx, base * (2 ** i))
                delay = delay + random.uniform(0, delay * 0.1)
                await asyncio.sleep(delay)

        # unreachable
        return await self.request("POST", "/messages", params=params, json_body=body)


    async def answer_callback(
        self,
        *,
        callback_id: str,
        notification: str | None = None,
        message: Json | None = None,
    ) -> Json:
        """Answer callback (POST /answers).

        MAX expects callback_id in JSON body.
        """
        body: Json = {"callback_id": callback_id}
        if notification is not None:
            body["notification"] = notification
        if message is not None:
            body["message"] = message
        return await self.request("POST", "/answers", json_body=body)

    async def set_webhook(
        self,
        *,
        url: str,
        update_types: Sequence[str] | None = None,
        secret: str | None = None,
    ) -> Json:
        body: Json = {"url": url}
        if update_types is not None:
            body["update_types"] = list(update_types)
        if secret is not None:
            body["secret"] = secret
        return await self.request("POST", "/subscriptions", json_body=body)

    async def delete_webhook(self, *, url: str) -> Json:
        return await self.request("DELETE", "/subscriptions", params={"url": url})

    async def get_subscriptions(self) -> Json:
        """Get current webhook subscriptions (GET /subscriptions)."""
        return await self.request("GET", "/subscriptions")

    # aiogram-ish aliases
    async def subscribe(self, *, url: str, update_types: Sequence[str] | None = None, secret: str | None = None) -> Json:
        return await self.set_webhook(url=url, update_types=update_types, secret=secret)

    async def unsubscribe(self, *, url: str) -> Json:
        return await self.delete_webhook(url=url)

    async def get_webhooks(self) -> Json:
        """List active webhook subscriptions."""
        return await self.request("GET", "/subscriptions")

    async def get_me(self) -> Json:
        """Get current bot info."""
        return await self.request("GET", "/bots")

    # --- Message management (best-effort; endpoints may vary by MAX API version) ---

    async def get_message(self, message_id: str) -> Json:
        """Get message by id (if supported by your MAX API deployment)."""
        return await self.request("GET", f"/messages/{message_id}")

    async def edit_message(
        self,
        message_id: str,
        *,
        text: str | None = None,
        attachments: list[Json] | None = None,
        reply_markup: Json | InlineKeyboardMarkup | None = None,
        notify: bool | None = None,
        format: str | None = None,
    ) -> Json:
        """Edit message (text/attachments).

        MAX: PUT /messages with body containing message_id.
        """
        at: list[Json] = []
        if attachments:
            at.extend(list(attachments))
        if reply_markup is not None:
            if hasattr(reply_markup, "as_attachment"):
                at.append(reply_markup.as_attachment())
            else:
                at.append(reply_markup)

        body: Json = {"message_id": message_id}
        if text is not None:
            body["text"] = text
        # `attachments=None` means keep current; empty list means remove all.
        if attachments is not None or reply_markup is not None:
            body["attachments"] = at
        if notify is not None:
            body["notify"] = notify
        if format is not None:
            body["format"] = format

        return await self.request("PUT", "/messages", json_body=body)

    async def delete_message(self, message_id: str) -> Json:
        """Delete message by id (MAX: DELETE /messages?message_id=...)."""
        return await self.request("DELETE", "/messages", params={"message_id": message_id})

    async def get_messages(
        self,
        *,
        chat_id: int | None = None,
        message_ids: Sequence[str] | None = None,
    ) -> Json:
        """Get messages from chat OR by ids (MAX: GET /messages)."""
        if (chat_id is None) == (message_ids is None):
            raise ValueError("Provide exactly one: chat_id or message_ids")
        params: Json = {}
        if chat_id is not None:
            params["chat_id"] = chat_id
        if message_ids:
            params["message_ids"] = ",".join(message_ids)
        return await self.request("GET", "/messages", params=params)

    async def get_video(self, video_token: str) -> Json:
        return await self.request("GET", f"/videos/{video_token}")

    # ---------- Chats ----------

    async def get_chats(self, *, count: int = 50, marker: int | None = None) -> Json:
        params: Json = {"count": count}
        if marker is not None:
            params["marker"] = marker
        return await self.request("GET", "/chats", params=params)

    async def get_chat(self, chat_id: int) -> Json:
        return await self.request("GET", f"/chats/{chat_id}")

    async def get_chat_by_link(self, chat_link: str) -> Json:
        # '@' is optional per docs.
        chat_link = chat_link[1:] if chat_link.startswith("@") else chat_link
        return await self.request("GET", f"/chats/{chat_link}")

    async def edit_chat(
        self,
        chat_id: int,
        *,
        title: str | None = None,
        icon: Json | None = None,
        notify: bool | None = None,
    ) -> Json:
        body: Json = {}
        if title is not None:
            body["title"] = title
        if icon is not None:
            body["icon"] = icon
        if notify is not None:
            body["notify"] = notify
        return await self.request("PATCH", f"/chats/{chat_id}", json_body=body or None)

    async def delete_chat(self, chat_id: int) -> Json:
        return await self.request("DELETE", f"/chats/{chat_id}")

    async def send_chat_action(self, chat_id: int, action: str) -> Json:
        return await self.request("POST", f"/chats/{chat_id}/actions", json_body={"action": action})

    async def get_chat_pin(self, chat_id: int) -> Json:
        return await self.request("GET", f"/chats/{chat_id}/pin")

    async def set_chat_pin(self, chat_id: int, *, message_id: str, notify: bool = True) -> Json:
        return await self.request(
            "PUT",
            f"/chats/{chat_id}/pin",
            json_body={"message_id": message_id, "notify": notify},
        )

    async def delete_chat_pin(self, chat_id: int) -> Json:
        return await self.request("DELETE", f"/chats/{chat_id}/pin")

    async def get_chat_membership(self, chat_id: int) -> Json:
        return await self.request("GET", f"/chats/{chat_id}/members/me")

    async def leave_chat(self, chat_id: int) -> Json:
        return await self.request("DELETE", f"/chats/{chat_id}/members/me")

    async def get_chat_admins(self, chat_id: int) -> Json:
        return await self.request("GET", f"/chats/{chat_id}/members/admins")

    async def add_chat_admins(self, chat_id: int, *, admins: list[Json]) -> Json:
        return await self.request("POST", f"/chats/{chat_id}/members/admins", json_body={"admins": admins})

    async def remove_chat_admin(self, chat_id: int, user_id: int) -> Json:
        return await self.request("DELETE", f"/chats/{chat_id}/members/admins/{user_id}")

    async def get_chat_members(self, chat_id: int) -> Json:
        return await self.request("GET", f"/chats/{chat_id}/members")

    async def add_chat_members(self, chat_id: int, *, user_ids: Sequence[int]) -> Json:
        return await self.request(
            "POST",
            f"/chats/{chat_id}/members",
            json_body={"user_ids": [int(u) for u in user_ids]},
        )

    async def remove_chat_member(self, chat_id: int, *, user_id: int, block: bool | None = None) -> Json:
        params: Json = {"user_id": user_id}
        if block is not None:
            params["block"] = block
        return await self.request("DELETE", f"/chats/{chat_id}/members", params=params)




    # ---------- Uploads ----------

    async def get_upload_url(self, *, type: str) -> Json:
        """Initialize upload and return upload URL (POST /uploads?type=...)."""
        return await self.request("POST", "/uploads", params={"type": type})

    async def upload_multipart(
        self,
        *,
        upload_url: str,
        file_path: str,
        field_name: str = "data",
    ) -> Json:
        """Upload a file to the returned upload URL (multipart/form-data).

        The upload URL can point to a different domain.
        MAX expects the same `Authorization` header.

        Note: This method streams the file from disk (does not read it fully into memory).
        """
        form = aiohttp.FormData()
        filename = file_path.split("/")[-1]
        f = open(file_path, "rb")
        try:
            form.add_field(field_name, f, filename=filename)
            return await self.request("POST", upload_url, data=form, allow_external_auth=True)
        finally:
            try:
                f.close()
            except Exception:
                pass

    async def upload_resumable(
        self,
        *,
        upload_url: str,
        file_path: str,
        chunk_size: int = 8 * 1024 * 1024,
        start_offset: int = 0,
        http_method: str = "POST",
        content_type: str = "application/octet-stream",
    ) -> Json:
        """Experimental resumable upload.

        MAX docs: if `Content-Type` is NOT `multipart/form-data`, upload becomes resumable.
        The public docs page does not fully specify the chunking protocol, so this
        implementation uses a common `Content-Range` style upload.

        If your MAX deployment expects a different protocol, use multipart upload instead.
        """
        import os

        total = os.path.getsize(file_path)
        offset = max(0, int(start_offset))
        last_json: Json = {}

        with open(file_path, "rb") as f:
            f.seek(offset)
            while offset < total:
                chunk = f.read(chunk_size)
                if not chunk:
                    break
                start = offset
                end = offset + len(chunk) - 1
                headers = {
                    "Content-Type": content_type,
                    "Content-Range": f"bytes {start}-{end}/{total}",
                }
                resp = await self.request(http_method.upper(), upload_url, data=chunk, headers=headers, allow_external_auth=True)
                if isinstance(resp, dict):
                    last_json = resp
                offset = end + 1

        return last_json

    async def upload_file(
        self,
        *,
        file_path: str,
        type: str = "file",
        method: str = "multipart",
        chunk_size: int = 8 * 1024 * 1024,
    ) -> Json:
        """High-level upload helper.

        Flow (per docs):
          1) POST /uploads?type=... -> returns upload URL (+ optional token)
          2) Upload file to returned URL -> returns JSON payload
          3) Use returned object as attachment payload in POST /messages

        This method returns an attachment dict:
            {"type": <type>, "payload": <payload>}

        For video/audio the docs/examples use payload {"token": ...}.
        Token may appear either in step 1 or step 2, so we normalize it.

        method:
          - "multipart" (default)
          - "resumable" (experimental)
        """
        meta = await self.get_upload_url(type=type)
        upload_url = str(meta.get("url") or "") if isinstance(meta, dict) else ""
        if not upload_url:
            raise RuntimeError(f"MAX upload init returned no url: {meta!r}")

        token_from_meta = meta.get("token") if isinstance(meta, dict) else None

        if method == "multipart":
            payload = await self.upload_multipart(upload_url=upload_url, file_path=file_path)
        elif method == "resumable":
            payload = await self.upload_resumable(upload_url=upload_url, file_path=file_path, chunk_size=chunk_size)
        else:
            raise ValueError("method must be 'multipart' or 'resumable'")

        token = None
        if isinstance(payload, dict) and payload.get("token"):
            token = payload.get("token")
        elif token_from_meta:
            token = token_from_meta

        if type in {"video", "audio"} and token is not None:
            return {"type": type, "payload": {"token": token}}

        if not isinstance(payload, dict):
            payload = {"result": payload}

        return {"type": type, "payload": payload}

    async def send_media(
        self,
        *,
        chat_id: int | None = None,
        user_id: int | None = None,
        file_path: str,
        type: str = "file",
        text: str | None = None,
        reply_markup: Json | InlineKeyboardMarkup | None = None,
        notify: bool = True,
        format: str | None = None,
        upload_method: str = "multipart",
        wait_attachment_ready: bool = True,
        attachment_retry_attempts: int = 8,
        attachment_retry_backoff_base: float = 0.6,
        disable_link_preview: bool | None = None,
    ) -> Json:
        """Upload a media file and send it as an attachment.

        Equivalent to aiogram's send_document/send_photo/etc, adapted to MAX.
        """
        att = await self.upload_file(file_path=file_path, type=type, method=upload_method)
        return await self.send_message(
            chat_id=chat_id,
            user_id=user_id,
            text=text,
            attachments=[att],
            reply_markup=reply_markup,
            notify=notify,
            format=format,
            disable_link_preview=disable_link_preview,
            wait_attachment_ready=wait_attachment_ready,
            attachment_retry_attempts=attachment_retry_attempts,
            attachment_retry_backoff_base=attachment_retry_backoff_base,
        )
