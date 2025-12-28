"""aiogram-like control-flow exceptions.

Raise these inside handlers (or middlewares) to control routing flow.

- SkipHandler: skip current handler and continue to next matched handler.
- StopPropagation: stop processing the current update entirely.
"""


class SkipHandler(Exception):
    """Skip current handler and continue to the next matched handler."""


class StopPropagation(Exception):
    """Stop processing this update (no more handlers will be executed)."""
