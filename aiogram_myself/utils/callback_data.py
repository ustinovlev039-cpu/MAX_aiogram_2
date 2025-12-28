from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from typing import Any, ClassVar, Dict, Optional, Type, TypeVar, get_type_hints, get_origin, get_args

T = TypeVar("T", bound="CallbackData")

class CallbackDataError(ValueError):
    pass

@dataclass
class CallbackData:
    """
    Aiogram-like helper to build compact callback payload strings.

    Usage:

        @dataclass
        class MyCb(CallbackData, prefix="my"):
            action: str
            id: int

        payload = MyCb(action="open", id=5).pack()
        obj = MyCb.unpack(payload)  # -> MyCb(action="open", id=5)

    It encodes as: "prefix:action:5"
    """
    prefix: ClassVar[str]
    sep: ClassVar[str] = ":"

    def __init_subclass__(cls, *, prefix: str, sep: str = ":", **kwargs: Any):
        super().__init_subclass__(**kwargs)
        cls.prefix = prefix
        cls.sep = sep

    def pack(self) -> str:
        if not is_dataclass(self):
            raise CallbackDataError("CallbackData subclasses must be dataclasses")
        parts = [self.prefix]
        for f in fields(self):
            v = getattr(self, f.name)
            if v is None:
                parts.append("")
            else:
                parts.append(str(v))
        return self.sep.join(parts)

    @classmethod
    def unpack(cls: Type[T], payload: str) -> T:
        if not payload:
            raise CallbackDataError("Empty payload")
        parts = payload.split(cls.sep)
        if not parts or parts[0] != cls.prefix:
            raise CallbackDataError(f"Unexpected prefix, expected '{cls.prefix}'")
        values = parts[1:]
        flds = fields(cls)
        if len(values) != len(flds):
            raise CallbackDataError("Wrong number of fields")
        kwargs: Dict[str, Any] = {}
        # Resolve field types even when `from __future__ import annotations` is used.
        type_hints = {}
        try:
            type_hints = get_type_hints(cls)
        except Exception:
            type_hints = {}

        def _unwrap_optional(tp):
            origin = get_origin(tp)
            if origin is None:
                return tp, False
            if origin is type(None):
                return tp, True
            if origin is list or origin is dict or origin is tuple or origin is set:
                return tp, False
            if origin is getattr(__import__('typing'), 'Union', None):
                args = [a for a in get_args(tp) if a is not type(None)]
                if len(args) == 1:
                    return args[0], True
            return tp, False

        for f, raw in zip(flds, values):
            hinted = type_hints.get(f.name, f.type)
            base_t, is_opt = _unwrap_optional(hinted)

            if raw == "" and (is_opt or f.default is None):
                kwargs[f.name] = None
                continue

            if base_t is int:
                kwargs[f.name] = int(raw)
            elif base_t is float:
                kwargs[f.name] = float(raw)
            elif base_t is bool:
                kwargs[f.name] = raw.lower() in ("1", "true", "yes", "y", "on")
            else:
                kwargs[f.name] = raw

        return cls(**kwargs)  # type: ignore[arg-type]


    @classmethod
    def filter(cls, *, key: str | None = None):
        """Build a filter that matches and parses callback payload into an object.

        When matched, the parsed object is stored into ctx.data and can be injected
        into handlers by: 
          - parameter annotated with this CallbackData subclass
          - parameter named `callback_data`
          - parameter named as `key` (if provided)
        """
        def _flt(ctx) -> bool:
            cq = getattr(ctx, "callback_query", None)
            payload = getattr(cq, "data", None) if cq is not None else None
            if not payload:
                return False
            try:
                obj = cls.unpack(payload)
            except Exception:
                return False
            data = getattr(ctx, "data", None)
            if isinstance(data, dict):
                data[cls] = obj
                data.setdefault("callback_data", obj)
                data.setdefault(cls.__name__.lower(), obj)
                if key:
                    data.setdefault(key, obj)
            return True
        return _flt
