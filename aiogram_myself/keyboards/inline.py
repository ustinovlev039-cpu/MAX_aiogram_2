from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Union

Json = Dict[str, Any]

@dataclass(slots=True)
class InlineKeyboardButton:
    type: str
    text: str
    payload: Optional[str] = None
    url: Optional[str] = None

    @classmethod
    def callback(cls, text: str, callback_data: str) -> "InlineKeyboardButton":
        return cls(type="callback", text=text, payload=callback_data)

    @classmethod
    def url_button(cls, text: str, url: str) -> "InlineKeyboardButton":
        return cls(type="link", text=text, url=url)

    @classmethod
    def message(cls, text: str, message_text: str) -> "InlineKeyboardButton":
        return cls(type="message", text=text, payload=message_text)

    def as_dict(self) -> Json:
        d: Json = {"type": self.type, "text": self.text}
        if self.type == "callback":
            d["payload"] = self.payload or ""
        elif self.type == "link":
            d["url"] = self.url or ""
        elif self.type == "message":
            # payload contains message text
            d["payload"] = self.payload or ""
        else:
            # other types: open_app / request_contact / request_geo_location, etc.
            if self.payload is not None:
                d["payload"] = self.payload
            if self.url is not None:
                d["url"] = self.url
        return d



@dataclass(slots=True)
class InlineKeyboardMarkup:
    """Typed inline keyboard markup (aiogram-like).

    In MAX it is sent as an attachment with type `inline_keyboard`. 
    """
    buttons: List[List[InlineKeyboardButton]]

    def as_attachment(self) -> Json:
        return {
            "type": "inline_keyboard",
            "payload": {"buttons": [[b.as_dict() for b in row] for row in self.buttons]},
        }

    def to_dict(self) -> Json:
        return self.as_attachment()

    @classmethod
    def from_attachment(cls, attachment: Json) -> "InlineKeyboardMarkup | None":
        if not isinstance(attachment, dict) or attachment.get("type") != "inline_keyboard":
            return None
        payload = attachment.get("payload") or {}
        rows = payload.get("buttons") or []
        if not isinstance(rows, list):
            return None
        buttons: List[List[InlineKeyboardButton]] = []
        for row in rows:
            if not isinstance(row, list):
                continue
            btn_row: List[InlineKeyboardButton] = []
            for b in row:
                if not isinstance(b, dict):
                    continue
                btn_row.append(
                    InlineKeyboardButton(
                        type=str(b.get("type", "")),
                        text=str(b.get("text", "")),
                        payload=b.get("payload"),
                        url=b.get("url"),
                    )
                )
            if btn_row:
                buttons.append(btn_row)
        return cls(buttons=buttons) if buttons else cls(buttons=[])

class InlineKeyboardBuilder:
    """
    Aiogram-like builder for MAX inline keyboards.

    It produces MAX attachment:
      {"type":"inline_keyboard","payload":{"buttons":[[...],[...]]}}

    Docs show this shape for POST /messages. (See MAX API docs.)
    """
    def __init__(self) -> None:
        self._buttons: List[InlineKeyboardButton] = []
        self._rows: List[List[InlineKeyboardButton]] = []

    def button(
        self,
        *,
        text: str,
        callback_data: Optional[str] = None,
        url: Optional[str] = None,
        message: Optional[str] = None,
        button_type: Optional[str] = None,
        payload: Optional[str] = None,
    ) -> "InlineKeyboardBuilder":
        if button_type is None:
            if callback_data is not None:
                button_type = "callback"
                payload = callback_data
            elif url is not None:
                button_type = "link"
            elif message is not None:
                button_type = "message"
                payload = message
            else:
                raise ValueError("Provide one of: callback_data, url, message, or button_type")
        btn = InlineKeyboardButton(type=button_type, text=text, payload=payload, url=url)
        self._buttons.append(btn)
        return self

    def row(self, *buttons: InlineKeyboardButton) -> "InlineKeyboardBuilder":
        self._rows.append(list(buttons))
        return self

    def add(self, *buttons: InlineKeyboardButton) -> "InlineKeyboardBuilder":
        self._buttons.extend(buttons)
        return self

    def adjust(self, *sizes: int) -> "InlineKeyboardBuilder":
        """
        Split the accumulated buttons into rows with given sizes.
        Example: builder.adjust(2, 1) -> first row 2 buttons, second row 1, then repeat last size.
        """
        if not self._buttons:
            return self
        if not sizes:
            sizes = (1,)
        sizes = tuple(int(s) for s in sizes if int(s) > 0)
        if not sizes:
            sizes = (1,)
        rows: List[List[InlineKeyboardButton]] = []
        i = 0
        si = 0
        while i < len(self._buttons):
            take = sizes[si] if si < len(sizes) else sizes[-1]
            rows.append(self._buttons[i:i+take])
            i += take
            si += 1
        self._rows = rows
        self._buttons = []
        return self

    def as_attachment(self) -> Json:
        if self._buttons and not self._rows:
            # default: one row
            self._rows = [self._buttons]
            self._buttons = []
        return {
            "type": "inline_keyboard",
            "payload": {"buttons": [[b.as_dict() for b in row] for row in self._rows]},
        }

    def as_markup(self) -> InlineKeyboardMarkup:
        """aiogram-like name: return a typed markup object."""
        if self._buttons and not self._rows:
            self._rows = [self._buttons]
            self._buttons = []
        return InlineKeyboardMarkup(buttons=[list(row) for row in self._rows])
