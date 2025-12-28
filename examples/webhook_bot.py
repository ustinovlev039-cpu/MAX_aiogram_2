import os
import logging

from fastapi import FastAPI, Request, Header, HTTPException
import uvicorn

from aiogram_myself import Bot, Dispatcher, Router, Command, F, Message, CallbackQuery

logging.basicConfig(level=logging.INFO)

TOKEN = os.environ["MAX_BOT_TOKEN"]
WEBHOOK_SECRET = os.environ.get("MAX_WEBHOOK_SECRET")

app = FastAPI()
dp = Dispatcher()
router = Router()
dp.include_router(router)


@router.message(Command("start"))
async def start(message: Message):
    await message.answer("Webhook работает ✅")


@router.callback_query(F.data.contains("ping"))
async def cb(cq: CallbackQuery):
    await cq.answer(notification="pong")


@app.post("/max/webhook")
async def max_webhook(
    request: Request,
    x_max_bot_api_secret: str | None = Header(default=None),
):
    if WEBHOOK_SECRET and x_max_bot_api_secret != WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Bad secret")

    payload = await request.json()

    async with Bot(TOKEN) as bot:
        if isinstance(payload, dict) and "update_type" in payload:
            await dp.feed_update(bot, payload)
        elif isinstance(payload, dict) and "updates" in payload and isinstance(payload["updates"], list):
            for u in payload["updates"]:
                if isinstance(u, dict):
                    await dp.feed_update(bot, u)

    return {"ok": True}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
