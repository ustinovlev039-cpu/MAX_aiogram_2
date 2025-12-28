from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .keyboards.inline import InlineKeyboardMarkup

Json = Dict[str, Any]


@dataclass(slots=True)
class Attachment:
    """Generic attachment wrapper."""
    raw: Json

    @property
    def type(self) -> str:
        return str(self.raw.get("type", ""))

    @property
    def payload(self) -> Any:
        return self.raw.get("payload")

    def to_dict(self) -> Json:
        return dict(self.raw)


@dataclass(slots=True)
class InlineKeyboardAttachment(Attachment):
    """Inline keyboard attachment."""

    @property
    def markup(self) -> InlineKeyboardMarkup:
        mk = InlineKeyboardMarkup.from_attachment(self.raw)
        return mk if mk is not None else InlineKeyboardMarkup(buttons=[])


# --- Common media/utility attachment wrappers (best-effort) ---

@dataclass(slots=True)
class FileAttachment(Attachment):
    @property
    def file_id(self) -> Optional[str]:
        p = self.payload if isinstance(self.payload, dict) else {}
        v = p.get("file_id") or p.get("id")
        return str(v) if v is not None else None

    @property
    def url(self) -> Optional[str]:
        p = self.payload if isinstance(self.payload, dict) else {}
        v = p.get("url")
        return str(v) if v is not None else None

    @property
    def name(self) -> Optional[str]:
        p = self.payload if isinstance(self.payload, dict) else {}
        v = p.get("name") or p.get("filename")
        return str(v) if v is not None else None

    @property
    def mime_type(self) -> Optional[str]:
        p = self.payload if isinstance(self.payload, dict) else {}
        v = p.get("mime") or p.get("mime_type")
        return str(v) if v is not None else None

    @property
    def size(self) -> Optional[int]:
        p = self.payload if isinstance(self.payload, dict) else {}
        v = p.get("size")
        try:
            return int(v) if v is not None else None
        except (TypeError, ValueError):
            return None


@dataclass(slots=True)
class ImageAttachment(FileAttachment):
    """Photo/image attachment."""


@dataclass(slots=True)
class VideoAttachment(FileAttachment):
    @property
    def duration(self) -> Optional[float]:
        p = self.payload if isinstance(self.payload, dict) else {}
        v = p.get("duration")
        try:
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None


@dataclass(slots=True)
class AudioAttachment(FileAttachment):
    @property
    def duration(self) -> Optional[float]:
        p = self.payload if isinstance(self.payload, dict) else {}
        v = p.get("duration")
        try:
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None


@dataclass(slots=True)
class LocationAttachment(Attachment):
    @property
    def latitude(self) -> Optional[float]:
        p = self.payload if isinstance(self.payload, dict) else {}
        v = p.get("latitude") or p.get("lat")
        try:
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None

    @property
    def longitude(self) -> Optional[float]:
        p = self.payload if isinstance(self.payload, dict) else {}
        v = p.get("longitude") or p.get("lng") or p.get("lon")
        try:
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None


@dataclass(slots=True)
class ContactAttachment(Attachment):
    @property
    def phone(self) -> Optional[str]:
        p = self.payload if isinstance(self.payload, dict) else {}
        v = p.get("phone") or p.get("phone_number")
        return str(v) if v is not None else None

    @property
    def name(self) -> Optional[str]:
        p = self.payload if isinstance(self.payload, dict) else {}
        v = p.get("name")
        return str(v) if v is not None else None


def parse_attachment(raw: Any) -> Attachment | None:
    if not isinstance(raw, dict):
        return None
    t = raw.get("type")
    if t == "inline_keyboard":
        return InlineKeyboardAttachment(raw)
    if t in {"file", "document"}:
        return FileAttachment(raw)
    if t in {"image", "photo", "picture"}:
        return ImageAttachment(raw)
    if t in {"video"}:
        return VideoAttachment(raw)
    if t in {"audio", "voice"}:
        return AudioAttachment(raw)
    if t in {"location"}:
        return LocationAttachment(raw)
    if t in {"contact"}:
        return ContactAttachment(raw)
    return Attachment(raw)


def parse_attachments(raw_list: Any) -> List[Attachment]:
    if not isinstance(raw_list, list):
        return []
    out: List[Attachment] = []
    for item in raw_list:
        a = parse_attachment(item)
        if a is not None:
            out.append(a)
    return out
