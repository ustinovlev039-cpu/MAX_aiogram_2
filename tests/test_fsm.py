import pytest
from unittest.mock import AsyncMock

from aiogram_myself.fsm.context import FSMContext
from aiogram_myself.fsm.storage import MemoryStorage, RedisStorage


@pytest.mark.asyncio
async def test_memory_storage_fsm_roundtrip():
    storage = MemoryStorage()
    ctx = FSMContext(storage=storage, key=("chat", "1"))
    assert await ctx.get_state() is None
    await ctx.set_state("S1")
    assert await ctx.get_state() == "S1"
    await ctx.update_data(foo=1, bar="x")
    data = await ctx.get_data()
    assert data == {"foo": 1, "bar": "x"}
    await ctx.clear()
    assert await ctx.get_state() is None
    assert await ctx.get_data() == {}


@pytest.mark.asyncio
async def test_redis_storage_uses_expected_keys_and_methods():
    mock = AsyncMock()
    mock.get.return_value = None

    storage = RedisStorage(redis_url="redis://example/0", redis=mock, prefix="t")
    key = ("chat", "123")

    await storage.set_state(key, "S")
    mock.set.assert_any_call("t:state:chat:123", "S")

    await storage.set_data(key, {"a": 1})
    # payload is json string; just assert key used
    assert any(call.args[0] == "t:data:chat:123" for call in mock.set.call_args_list)

    await storage.set_state(key, None)
    mock.delete.assert_any_call("t:state:chat:123")

    await storage.set_data(key, {})
    mock.delete.assert_any_call("t:data:chat:123")
