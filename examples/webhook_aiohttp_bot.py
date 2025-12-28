import asyncio
import os
import logging

from aiogram_myself import Bot, Dispatcher, Router, Command, F, Message, CallbackQuery

logging.basicConfig(level=logging.INFO)

TOKEN = os.environ["MAX_BOT_TOKEN"]
WEBHOOK_SECRET = os.environ.get("MAX_WEBHOOK_SECRET")

# If you have a public URL (e.g., https://example.com/max/webhook), set it here.
# If not set, the server will still start, but MAX won't send updates to it.
PUBLIC_WEBHOOK_URL = os.environ.get("MAX_PUBLIC_WEBHOOK_URL")


dp = Dispatcher()
router = Router()
dp.include_router(router)


@router.message(Command("start"))
async def start(message: Message):
    await message.answer("Webhook (aiohttp) работает ✅")


@router.callback_query(F.data.contains("ping"))
async def cb(cq: CallbackQuery):
    await cq.answer(notification="pong")


async def main():
    async with Bot(TOKEN) as bot:
        await dp.start_webhook(
            bot,
            host="0.0.0.0",
            port=int(os.environ.get("PORT", "8080")),
            path="/max/webhook",
            secret=WEBHOOK_SECRET,
            setup_webhook_url=PUBLIC_WEBHOOK_URL,
            update_types=["message_created", "message_callback", "bot_started"],
        )


if __name__ == "__main__":
    asyncio.run(main())
