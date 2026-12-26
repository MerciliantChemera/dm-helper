"""Event bus — publish / subscribe.

Mechanism: subscribers are registered against event names (strings),
emitters notify them. Core does not know the semantics of the names.

An event is a notification, not a command: emit() does not return results
and does not block the emitter. If a response is needed, that's a contract
through services, not an event.

Exceptions inside subscribers are swallowed (optionally reported via
on_error) so a broken subscriber cannot break the emitter.
"""

from collections import defaultdict
from typing import Callable


class EventBus:
    def __init__(self, on_error: Callable | None = None):
        self._subs: dict[str, list[Callable]] = defaultdict(list)
        self._on_error = on_error

    def subscribe(self, event: str, handler: Callable) -> None:
        self._subs[event].append(handler)

    def emit(self, event: str, payload: dict) -> None:
        for handler in self._subs.get(event, []):
            try:
                handler(payload)
            except Exception as e:
                if self._on_error:
                    self._on_error(event, handler, e)

    def subscribers(self, event: str) -> list[Callable]:
        return list(self._subs.get(event, []))
