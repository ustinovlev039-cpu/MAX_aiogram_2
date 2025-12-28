from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from .storage import BaseStorage, Key


@dataclass
class FSMContext:
    storage: BaseStorage
    key: Key

    async def get_state(self) -> Optional[str]:
        return await self.storage.get_state(self.key)

    async def set_state(self, state: Optional[str]) -> None:
        await self.storage.set_state(self.key, state)

    async def get_data(self) -> Dict[str, Any]:
        return await self.storage.get_data(self.key)

    async def update_data(self, **kwargs: Any) -> None:
        data = await self.storage.get_data(self.key)
        data.update(kwargs)
        await self.storage.set_data(self.key, data)

    async def clear(self) -> None:
        await self.storage.set_state(self.key, None)
        await self.storage.set_data(self.key, {})
