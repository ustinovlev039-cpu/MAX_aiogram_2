import pytest

from aiogram_myself.keyboards.inline import InlineKeyboardBuilder, InlineKeyboardMarkup


def test_inline_keyboard_builder_roundtrip():
    b = InlineKeyboardBuilder()
    b.button(text="One", callback_data="a:1")
    b.button(text="Two", url="https://example.com")
    b.adjust(2)
    attachment = b.as_attachment()

    mk = InlineKeyboardMarkup.from_attachment(attachment)
    assert mk is not None
    assert len(mk.buttons) == 1
    assert mk.buttons[0][0].type == "callback"
    assert mk.buttons[0][0].payload == "a:1"
    assert mk.buttons[0][1].type == "link"
    assert mk.buttons[0][1].url == "https://example.com"
