from __future__ import annotations

from dataclasses import dataclass

import pytest

from aiogram_myself import Bot, Dispatcher
from aiogram_myself.transport import FakeTransport
from aiogram_myself.utils.callback_data import CallbackData


@dataclass
class MyCb(CallbackData, prefix="t"):
    action: str
    id: int


@pytest.mark.asyncio
async def test_callback_data_filter_parses_and_injects():
    bot = Bot("TOKEN", base_url="https://example.invalid", transport=FakeTransport())
    dp = Dispatcher()

    seen = {}

    @dp.callback_query(MyCb.filter())
    async def handler(callback_data: MyCb, cb: MyCb):
        # both annotations should receive the same parsed object
        seen["a"] = callback_data.action
        seen["id"] = callback_data.id
        seen["b"] = cb.action

    raw = {
        "update_type": "message_callback",
        "timestamp": 1,
        "callback": {
            "callback_id": "c1",
            "payload": "t:open:5",
            "user": {"user_id": 7, "first_name": "U"},
            "message": {
                "message_id": "m1",
                "timestamp": 1,
                "sender": {"user_id": 1, "first_name": "A"},
                "recipient": {"chat_id": 10, "type": "chat"},
                "body": {"text": "hi", "attachments": []},
            },
        },
    }

    await dp.feed_update(bot, raw)

    assert seen == {"a": "open", "id": 5, "b": "open"}
