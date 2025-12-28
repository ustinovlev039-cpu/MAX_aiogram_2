import asyncio
import logging
import os

from aiogram_myself import (
    Bot,
    Dispatcher,
    Router,
    Command,
    F,
    InlineKeyboardBuilder,
    State,
    StatesGroup,
    FSMContext,
    StateFilter,
    Message,
    CallbackQuery,
    BotStarted,
)

logging.basicConfig(level=logging.INFO)

TOKEN = os.environ["MAX_BOT_TOKEN"]

router = Router()
dp = Dispatcher()
dp.include_router(router)


class Form(StatesGroup):
    name = State("Form:name")
    age = State("Form:age")


@router.bot_started()
async def on_bot_started(event: BotStarted):
    # When a user opens the bot via deep link, MAX sends update_type="bot_started".
    await event.bot.send_message(chat_id=event.chat_id, text="Привет! Напиши /start")


@router.message(Command("start"))
async def start(message: Message, state: FSMContext):
    await state.set_state(str(Form.name))
    kb = InlineKeyboardBuilder().button(text="Нажми меня", callback_data="btn:hello").as_markup()
    await message.answer("Как тебя зовут?", reply_markup=kb)


@router.message(StateFilter(str(Form.name)))
async def got_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text)
    await state.set_state(str(Form.age))
    await message.answer("Сколько тебе лет?")


@router.message(StateFilter(str(Form.age)))
async def got_age(message: Message, state: FSMContext):
    data = await state.get_data()
    name = data.get("name", "друг")
    await state.clear()
    await message.answer(f"Приятно познакомиться, {name}! ✅")


@router.callback_query(F.data.startswith("btn:"))
async def on_btn(cq: CallbackQuery):
    await cq.answer(notification=f"payload={cq.data}")


async def main():
    async with Bot(TOKEN) as bot:
        await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
