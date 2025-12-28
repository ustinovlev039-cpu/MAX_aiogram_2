# aiogram-myself (MAX)

Мини-фреймворк **в стиле aiogram**, но под **MAX Bot API**.

Что есть:
- polling через `GET /updates`
- webhook (пример на FastAPI)
- встроенный webhook-сервер на aiohttp: `Dispatcher.start_webhook(...)`
- `Dispatcher` + `Router`, middleware chain
- FSM: `MemoryStorage` и `RedisStorage`
- inline-клавиатуры (attachment `inline_keyboard`)
- `F`-фильтры (aiogram-like)
- `CallbackData` (aiogram-like) + `.filter()` с автопарсингом в хендлер

Отдельно про обновления (update types):
- `@router.message(...)` — срабатывает для **любого** апдейта, где есть `message`
- `@router.callback_query(...)` — для апдейтов, где есть `callback`
- `@router.event("<update_type>")` — точная подписка на конкретный `update_type`
- `@router.on("<update_type>")` — то же самое, но как фильтр на `update`

## Быстрый старт (polling)

```python
import asyncio, os
from aiogram_myself import Bot, Dispatcher, Router, Command, F, Message, CallbackQuery, InlineKeyboardBuilder

TOKEN = os.environ["MAX_BOT_TOKEN"]

dp = Dispatcher()
router = Router()
dp.include_router(router)

@router.message(Command("start"))
async def start(message: Message):
    kb = InlineKeyboardBuilder().button(text="Нажми", callback_data="btn:1").as_markup()
    await message.answer("Привет!", reply_markup=kb)

@router.callback_query(F.data == "btn:1")
async def on_btn(cq: CallbackQuery):
    await cq.answer(notification="✅ clicked")

async def main():
    async with Bot(TOKEN) as bot:
        await dp.start_polling(bot)

asyncio.run(main())
```

## CallbackData (aiogram-like)

```python
from dataclasses import dataclass
from aiogram_myself import Router, CallbackData

router = Router()

@dataclass
class MyCb(CallbackData, prefix="t"):
    action: str
    id: int

@router.callback_query(MyCb.filter())
async def on_cb(callback_data: MyCb):
    # callback_data.id уже int
    ...
```

## Webhook

FastAPI пример: `examples/webhook_bot.py`

Встроенный aiohttp webhook:

```bash
export MAX_BOT_TOKEN="YOUR_TOKEN"
export MAX_WEBHOOK_SECRET="optional_secret"
export MAX_PUBLIC_WEBHOOK_URL="https://your-domain.example/max/webhook"   # если хотите, чтобы он сам зарегистрировал webhook
python examples/webhook_aiohttp_bot.py
```

## Redis FSM storage (production)

```python
from aiogram_myself import Dispatcher, RedisStorage

storage = RedisStorage(
    redis_url="redis://localhost:6379/0",
    prefix="mybot",
    state_ttl=24*3600,
    data_ttl=24*3600,
)

dp = Dispatcher(storage=storage)
```

```bash
pip install redis
```

## Tests

```bash
pytest
```

## Security notes (production)

1) **Do not leak the bot token to external URLs**

The client refuses to send requests to an absolute URL outside of `base_url` unless
you explicitly set `allow_external_auth=True`. This protects you from accidental SSRF/token leakage.
Upload helpers (`upload_multipart`, `upload_resumable`, `upload_file`) set this flag automatically.

2) **Webhook secret**

If you use webhook mode, set `MAX_WEBHOOK_SECRET` (or pass `secret=...`). The aiohttp webhook handler
verifies the `X-Max-Bot-Api-Secret` header using a constant-time comparison.

3) **Dependency hygiene**

Keep dependencies updated and run an audit in CI (examples):

```bash
python -m pip install -U pip
python -m pip install pip-audit
pip-audit
```

4) **Redis**

If you enable Redis storage, run Redis with authentication and keep it patched.
Never expose Redis to the public internet.
