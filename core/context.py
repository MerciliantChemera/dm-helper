"""Engine context — the 'toolbox' passed to every module.

EngineContext bundles everything a module might need:
    rng       — random number generator (session-wide)
    storage   — storage abstraction (with catalog() for scoped access)
    settings  — loaded settings
    services  — service registry
    events    — event bus
    translation — core translation (module's own translation is layered on top)
"""

from dataclasses import dataclass

from .events import EventBus
from .rng import RNG
from .services import ServiceRegistry
from .settings import Settings
from .storage import Storage
from .translation import Translation


@dataclass
class EngineContext:
    rng: RNG
    storage: Storage
    settings: Settings
    services: ServiceRegistry
    events: EventBus
    translation: Translation

    def reseed(self, seed: int | None) -> None:
        self.rng.reseed(seed)
