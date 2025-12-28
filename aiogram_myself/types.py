from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, TYPE_CHECKING

Json = Dict[str, Any]

if TYPE_CHECKING:
    from .bot import Bot


from .attachments import parse_attachments
from .keyboards.inline import InlineKeyboardMarkup

def _get(d: Json, *keys: str, default=None):
    for k in keys:
        if k in d:
            return d[k]
    return default

@dataclass(slots=True)
class User:
    raw: Json

    @property
    def id(self) -> int:
        return int(_get(self.raw, "user_id", "id", default=0))

    @property
    def first_name(self) -> Optional[str]:
        return _get(self.raw, "first_name", default=None)

    @property
    def last_name(self) -> Optional[str]:
        return _get(self.raw, "last_name", default=None)

    @property
    def username(self) -> Optional[str]:
        return _get(self.raw, "username", default=None)

    @property
    def name(self) -> Optional[str]:
        # docs mention `name` as deprecated but may still appear
        return _get(self.raw, "name", default=None)

@dataclass(slots=True)
class Recipient:
    raw: Json

    @property
    def chat_id(self) -> Optional[int]:
        v = _get(self.raw, "chat_id", default=None)
        return int(v) if v is not None else None

    @property
    def user_id(self) -> Optional[int]:
        v = _get(self.raw, "user_id", default=None)
        return int(v) if v is not None else None

    @property
    def type(self) -> Optional[str]:
        return _get(self.raw, "type", default=None)

@dataclass(slots=True)
class MessageBody:
    raw: Json

    @property
    def text(self) -> Optional[str]:
        return _get(self.raw, "text", default=None)

    @property
    def attachments(self) -> List[Json]:
        at = _get(self.raw, "attachments", default=[]) or []
        return list(at) if isinstance(at, list) else []

    @property
    def attachments_parsed(self):
        # returns typed wrappers (InlineKeyboardAttachment, etc.)
        return parse_attachments(self.attachments)

    @property
    def reply_markup(self) -> Optional[InlineKeyboardMarkup]:
        # MAX inline keyboard is an attachment with type "inline_keyboard"
        for a in self.attachments:
            mk = InlineKeyboardMarkup.from_attachment(a)
            if mk is not None:
                return mk
        return None

@dataclass(slots=True)
class Message:
    raw: Json
    bot: "Bot"

    @property
    def id(self) -> str:
        v = _get(self.raw, "message_id", "id", default=None)
        return str(v) if v is not None else ""

    @property
    def sender(self) -> Optional[User]:
        s = _get(self.raw, "sender", default=None)
        return User(s) if isinstance(s, dict) else None

    @property
    def from_user(self) -> Optional[User]:
        return self.sender

    @property
    def recipient(self) -> Recipient:
        r = _get(self.raw, "recipient", default={}) or {}
        return Recipient(r if isinstance(r, dict) else {})

    @property
    def timestamp(self) -> int:
        return int(_get(self.raw, "timestamp", default=0))

    @property
    def body(self) -> Optional[MessageBody]:
        b = _get(self.raw, "body", default=None)
        return MessageBody(b) if isinstance(b, dict) else None

    @property
    def text(self) -> Optional[str]:
        return self.body.text if self.body else None

    @property
    def attachments(self) -> List[Json]:
        return self.body.attachments if self.body else []

    @property
    def attachments_parsed(self):
        return self.body.attachments_parsed if self.body else []

    @property
    def reply_markup(self) -> Optional[InlineKeyboardMarkup]:
        return self.body.reply_markup if self.body else None


    @property
    def chat_id(self) -> Optional[int]:
        return self.recipient.chat_id

    @property
    def user_id(self) -> Optional[int]:
        return self.recipient.user_id

    async def answer(
        self,
        text: str,
        *,
        reply_markup: Optional[Json | InlineKeyboardMarkup] = None,
        attachments: Optional[List[Json]] = None,
        notify: bool = True,
        format: Optional[str] = None,
        disable_link_preview: Optional[bool] = None,
    ) -> Json:
        """
        Aiogram-like shortcut: send a message to the same recipient.
        `reply_markup` is expected to be an InlineKeyboardAttachment dict (or similar),
        which will be appended to `attachments`.
        """
        at: List[Json] = []
        if attachments:
            at.extend(attachments)
        if reply_markup:
            if hasattr(reply_markup, "as_attachment"):
                at.append(reply_markup.as_attachment())
            else:
                at.append(reply_markup)
        return await self.bot.send_message(
            chat_id=self.chat_id,
            user_id=self.user_id,
            text=text,
            attachments=at or None,
            notify=notify,
            format=format,
            disable_link_preview=disable_link_preview,
        )



    async def answer_media(
        self,
        file_path: str,
        *,
        type: str = "file",
        text: str | None = None,
        reply_markup: Optional[Json | InlineKeyboardMarkup] = None,
        notify: bool = True,
        format: Optional[str] = None,
        upload_method: str = "multipart",
        wait_attachment_ready: bool = True,
        attachment_retry_attempts: int = 8,
        disable_link_preview: Optional[bool] = None,
    ) -> Json:
        """Upload a media file and send it to the same recipient.

        This is a MAX-adapted convenience similar to aiogram's
        `message.answer_photo/document/video/audio`.
        """
        return await self.bot.send_media(
            chat_id=self.chat_id,
            user_id=self.user_id,
            file_path=file_path,
            type=type,
            text=text,
            reply_markup=reply_markup,
            notify=notify,
            format=format,
            upload_method=upload_method,
            wait_attachment_ready=wait_attachment_ready,
            attachment_retry_attempts=attachment_retry_attempts,
            disable_link_preview=disable_link_preview,
        )

    async def answer_photo(self, file_path: str, *, caption: str | None = None, **kwargs) -> Json:
        return await self.answer_media(file_path, type="image", text=caption, **kwargs)

    async def answer_document(self, file_path: str, *, caption: str | None = None, **kwargs) -> Json:
        return await self.answer_media(file_path, type="file", text=caption, **kwargs)

    async def answer_video(self, file_path: str, *, caption: str | None = None, **kwargs) -> Json:
        return await self.answer_media(file_path, type="video", text=caption, **kwargs)

    async def answer_audio(self, file_path: str, *, caption: str | None = None, **kwargs) -> Json:
        return await self.answer_media(file_path, type="audio", text=caption, **kwargs)

    async def edit_text(
        self,
        text: str,
        *,
        reply_markup: Optional[Json | InlineKeyboardMarkup] = None,
        attachments: Optional[List[Json]] = None,
        notify: Optional[bool] = None,
        format: Optional[str] = None,
    ) -> Json:
        """Edit this message (best-effort, depends on MAX API support)."""
        if not self.id:
            raise RuntimeError("Message id is missing in update payload")
        at: List[Json] = []
        if attachments:
            at.extend(attachments)
        if reply_markup:
            if hasattr(reply_markup, "as_attachment"):
                at.append(reply_markup.as_attachment())
            else:
                at.append(reply_markup)
        return await self.bot.edit_message(
            self.id,
            text=text,
            attachments=at or None,
            notify=notify,
            format=format,
        )

    async def delete(self) -> Json:
        """Delete this message (best-effort, depends on MAX API support)."""
        if not self.id:
            raise RuntimeError("Message id is missing in update payload")
        return await self.bot.delete_message(self.id)

@dataclass(slots=True)
class CallbackQuery:
    raw: Json
    bot: "Bot"

    @property
    def id(self) -> str:
        return str(_get(self.raw, "callback_id", "id", default=""))

    @property
    def data(self) -> Optional[str]:
        return _get(self.raw, "payload", "data", default=None)

    @property
    def from_user(self) -> Optional[User]:
        u = _get(self.raw, "user", "from", "sender", default=None)
        return User(u) if isinstance(u, dict) else None

    @property
    def message(self) -> Optional[Message]:
        m = _get(self.raw, "message", default=None)
        return Message(m, bot=self.bot) if isinstance(m, dict) else None

    async def answer(
        self,
        *,
        notification: Optional[str] = None,
        text: Optional[str] = None,
        attachments: Optional[List[Json]] = None,
        reply_markup: Optional[Json | InlineKeyboardMarkup] = None,
        notify: bool = True,
        format: Optional[str] = None,
    ) -> Json:
        """
        Answer callback (POST /answers). You can send:
        - notification only, or
        - updated message (text/attachments), or both.
        """
        message: Optional[Json] = None
        if text is not None or attachments is not None or reply_markup is not None:
            at: List[Json] = []
            if attachments:
                at.extend(attachments)
            if reply_markup:
                if hasattr(reply_markup, "as_attachment"):
                    at.append(reply_markup.as_attachment())
                else:
                    at.append(reply_markup)
            message = {
                "text": text,
                "attachments": at if at else None,
                "notify": notify,
                "format": format,
            }
            # remove nulls
            message = {k: v for k, v in message.items() if v is not None}
        return await self.bot.answer_callback(callback_id=self.id, notification=notification, message=message)

@dataclass(slots=True)
class BotStarted:
    raw: Json
    bot: "Bot"

    @property
    def chat_id(self) -> int:
        return int(_get(self.raw, "chat_id", default=0))

    @property
    def from_user(self) -> Optional[User]:
        u = _get(self.raw, "user", default=None)
        return User(u) if isinstance(u, dict) else None

    @property
    def payload(self) -> Optional[str]:
        return _get(self.raw, "payload", default=None)

@dataclass(slots=True)
class Update:
    raw: Json
    bot: "Bot"

    @property
    def update_type(self) -> str:
        return str(_get(self.raw, "update_type", "type", default=""))

    @property
    def timestamp(self) -> int:
        return int(_get(self.raw, "timestamp", default=0))

    @property
    def message(self) -> Optional[Message]:
        m = _get(self.raw, "message", default=None)
        return Message(m, bot=self.bot) if isinstance(m, dict) else None

    @property
    def callback_query(self) -> Optional[CallbackQuery]:
        c = _get(self.raw, "callback", default=None)
        return CallbackQuery(c, bot=self.bot) if isinstance(c, dict) else None

    @property
    def bot_started(self) -> Optional[BotStarted]:
        if self.update_type != "bot_started":
            return None
        return BotStarted(self.raw, bot=self.bot)
