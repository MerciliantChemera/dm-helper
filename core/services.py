"""Service registry — mechanism for cross-module dependencies.

Modules register objects under string names (provide), other modules
request them (require / optional). Core does not know what the names mean —
it's an agreement between modules, fixed in a contracts file or README.

Typical bootstrap usage (two phases):

    # Phase 1 — providers
    for m in modules:
        m.init()          # services.provide("...", impl)

    # Phase 2 — consumers
    for m in modules:
        m.start()         # self.x = services.require("...")
"""

from .errors import MissingService


class ServiceRegistry:
    def __init__(self):
        self._impls: dict[str, object] = {}

    def provide(self, name: str, impl) -> None:
        if name in self._impls:
            raise RuntimeError(f"Service '{name}' already provided")
        self._impls[name] = impl

    def require(self, name: str):
        if name not in self._impls:
            raise MissingService(f"Required service '{name}' not registered")
        return self._impls[name]

    def optional(self, name: str, default=None):
        return self._impls.get(name, default)

    def has(self, name: str) -> bool:
        return name in self._impls

    def names(self) -> list[str]:
        return sorted(self._impls.keys())
