import pytest

from aiogram_myself import Bot
from aiogram_myself.transport import FakeTransport


@pytest.mark.asyncio
async def test_bot_retries_on_429_and_parses_json():
    tr = FakeTransport()
    tr.queue_response(status=429, body="Too Many", headers={"Retry-After": "0"})
    tr.queue_response(status=200, body='{"ok": true}')

    bot = Bot("TOKEN", base_url="https://example.invalid", transport=tr, max_retries=1, requests_per_second=None)
    res = await bot.request("GET", "/updates")
    assert res == {"ok": True}
    assert len(tr.calls) == 2
