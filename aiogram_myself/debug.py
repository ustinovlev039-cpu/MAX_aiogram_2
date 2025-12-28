"""Small troubleshooting helper.

Usage:
  MAX_BOT_TOKEN=... python -m aiogram_myself.debug

It will poll /updates and print:
  - raw update JSON
  - extracted fields (update_type, chat_id/user_id, message_id, text, callback_id)

This is meant to help users adapt to any minor schema differences in their MAX deployment
without sharing sensitive data.
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any, Dict

from .bot import Bot
from .types import Update


async def main() -> None:
    token = os.environ.get("MAX_BOT_TOKEN")
    if not token:
        raise SystemExit("MAX_BOT_TOKEN env var is required")

    timeout = int(os.environ.get("MAX_POLL_TIMEOUT", "30"))
    limit = int(os.environ.get("MAX_POLL_LIMIT", "20"))

    marker = None
    async with Bot(token) as bot:
        while True:
            payload = await bot.get_updates(marker=marker, timeout=timeout, limit=limit)
            updates = payload.get("updates", []) or []
            marker = payload.get("marker", marker)

            if not updates:
                continue

            for raw in updates:
                if not isinstance(raw, dict):
                    continue
                upd = Update(raw)
                msg = upd.message
                cb = upd.callback
                print("\n=== RAW UPDATE ===")
                print(json.dumps(raw, ensure_ascii=False, indent=2))
                print("--- extracted ---")
                print(
                    json.dumps(
                        {
                            "update_type": upd.update_type,
                            "chat_id": msg.recipient.chat_id if msg else None,
                            "user_id": msg.recipient.user_id if msg else None,
                            "message_id": msg.id if msg else None,
                            "text": msg.body.text if msg else None,
                            "callback_id": cb.id if cb else None,
                            "callback_data": cb.data if cb else None,
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                )


if __name__ == "__main__":
    asyncio.run(main())
