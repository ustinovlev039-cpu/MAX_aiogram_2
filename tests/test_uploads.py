import pytest

from aiogram_myself import Bot
from aiogram_myself.transport import FakeTransport


@pytest.mark.asyncio
async def test_send_media_retries_attachment_not_ready(monkeypatch, tmp_path):
    # Speed up backoff in test.
    async def _no_sleep(_delay: float):
        return None

    monkeypatch.setattr("aiogram_myself.bot.asyncio.sleep", _no_sleep)

    file_path = tmp_path / "hello.txt"
    file_path.write_text("hi", encoding="utf-8")

    tr = FakeTransport()
    # 1) init upload
    tr.queue_response(status=200, body='{"url": "https://upload.example/u"}')
    # 2) upload itself returns token
    tr.queue_response(status=200, body='{"token": "FILE_TOKEN"}')
    # 3) send message returns not ready once
    tr.queue_response(status=400, body='{"code": "attachment.not.ready", "message": "not yet"}')
    # 4) retry succeeds
    tr.queue_response(status=200, body='{"message_id": "m1"}')

    bot = Bot(
        "TOKEN",
        base_url="https://platform-api.max.ru",
        transport=tr,
        requests_per_second=None,
        max_retries=0,
    )

    res = await bot.send_media(chat_id=123, file_path=str(file_path), type="file", text="caption")
    assert res == {"message_id": "m1"}

    assert len(tr.calls) == 4
    assert tr.calls[0]["url"].endswith("/uploads")
    assert tr.calls[1]["url"] == "https://upload.example/u"
    assert tr.calls[2]["url"].endswith("/messages")
    assert tr.calls[3]["url"].endswith("/messages")

    body = tr.calls[2]["json"]
    assert body["attachments"][0]["type"] == "file"
    assert body["attachments"][0]["payload"]["token"] == "FILE_TOKEN"
