from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class State:
    name: str

    def __str__(self) -> str:
        return self.name


class StatesGroup:
    """
    Использование как в aiogram:
      class Form(StatesGroup):
          name = State("Form:name")
          age = State("Form:age")
    """
    pass
