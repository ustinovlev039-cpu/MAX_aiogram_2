import pytest

from aiogram_myself import Bot, Dispatcher
from aiogram_myself.transport import FakeTransport


@pytest.mark.asyncio
async def test_dispatcher_emits_update_type_and_categories():
    bot = Bot("TOKEN", base_url="https://example.invalid", transport=FakeTransport())
    dp = Dispatcher()

    calls: list[str] = []

    @dp.update()
    async def h_update():
        calls.append("update")

    @dp.on("message_created")
    async def h_on():
        calls.append("on")

    @dp.event("message_created")
    async def h_event():
        calls.append("event")

    @dp.message()
    async def h_message():
        calls.append("message")

    raw = {
        "update_type": "message_created",
        "timestamp": 1,
        "message": {
            "message_id": "m1",
            "timestamp": 1,
            "sender": {"user_id": 1, "first_name": "A"},
            "recipient": {"chat_id": 10, "type": "chat"},
            "body": {"text": "hi", "attachments": []},
        },
    }

    await dp.feed_update(bot, raw)

    assert calls == ["update", "on", "event", "message"]
