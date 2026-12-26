"""Application facade and bootstrap.

App — the single entry point for any UI (console, Android, tests).
bootstrap() — auto-discovers modules, instantiates them, runs init → start,
builds the Dispatcher, returns App.

Module auto-discovery:
    modules/<name>/
      ├── __init__.py        (must define __version__; missing → "unknown")
      ├── module.py          (exactly one Module subclass)
      ├── help.json          (required — otherwise the module is skipped with an error)
      └── translation.json   (optional)

If a folder under modules/ has no module.py — it is silently skipped (may be
a temporary folder). If module.py exists but doesn't follow the contract —
bootstrap raises an error (fail fast).
"""

import importlib
import sys
from pathlib import Path

from core.context import EngineContext
from core.dispatch import Dispatcher
from core.errors import DmError, MissingService
from core.events import EventBus
from core.result import Result
from core.rng import RNG
from core.services import ServiceRegistry
from core.settings import Settings
from core.storage import FsStorage
from core.translation import Translation
from core.module import Module


class App:
    """Single entry point for any UI."""

    def __init__(self, dispatcher: Dispatcher, ctx: EngineContext, modules: dict):
        self.dispatcher = dispatcher
        self.ctx = ctx
        self.modules = modules

    def execute(self, line_or_tokens) -> Result:
        return self.dispatcher.run(line_or_tokens)

    def execute_tokens(self, tokens: list) -> Result:
        return self.dispatcher.run(list(tokens))

    def help(self, module: str | None = None) -> Result:
        if module:
            return self.dispatcher.run(["help", module])
        return self.dispatcher.run(["help"])

    def list_modules(self) -> list[dict]:
        return [
            {"name": n, "summary": m.get_spec().summary, "version": getattr(m, "__version__", "unknown")}
            for n, m in sorted(self.modules.items())
        ]


# ---------- bootstrap ----------

def _find_modules_root(start: Path | None = None) -> Path:
    """Locate the `modules/` directory.

    Search order:
      1. next to main.py (if __file__ available)
      2. walk up from cwd
    """
    if start is None:
        try:
            start = Path(__file__).resolve().parent.parent
        except NameError:
            start = Path.cwd()

    p = start.resolve()
    while p.parent != p:
        if (p / "modules").is_dir():
            return p / "modules"
        p = p.parent
    raise RuntimeError("Cannot find modules/ directory. Run from the project root.")

def _discover_modules(modules_root: Path) -> list[tuple[str, Path]]:
    """Scan modules/ for subfolders with module.py. Returns [(name, folder), ...]."""
    found = []
    if not modules_root.exists():
        return found
    for entry in sorted(modules_root.iterdir()):
        if not entry.is_dir():
            continue
        if entry.name.startswith("_") or entry.name == "__pycache__":
            continue
        if not (entry / "module.py").exists():
            continue
        found.append((entry.name, entry))
    return found


def _load_module_class(name: str, folder: Path):
    """Import modules.<name>.module and find the single Module subclass."""
    module_path = f"modules.{name}.module"
    if module_path in sys.modules:
        mod = importlib.reload(sys.modules[module_path])
    else:
        mod = importlib.import_module(module_path)

    subclasses = [
        obj for obj in vars(mod).values()
        if isinstance(obj, type) and issubclass(obj, Module) and obj is not Module
    ]
    if len(subclasses) == 0:
        raise RuntimeError(f"Module '{name}': no Module subclass in module.py")
    if len(subclasses) > 1:
        names = ", ".join(c.__name__ for c in subclasses)
        raise RuntimeError(f"Module '{name}': multiple Module subclasses ({names})")
    cls = subclasses[0]
    if cls.name != name:
        raise RuntimeError(
            f"Module '{name}': class name attribute is '{cls.name}', expected '{name}'"
        )
    if not (folder / "help.json").exists():
        raise RuntimeError(f"Module '{name}': help.json is required")
    return cls


def _load_version(name: str) -> str:
    """Read __version__ from modules.<name>.__init__ (missing → 'unknown')."""
    init_path = f"modules.{name}"
    try:
        init_mod = importlib.import_module(init_path)
    except Exception:
        return "unknown"
    return getattr(init_mod, "__version__", "unknown") or "unknown"


def bootstrap(settings: Settings, modules_root: Path | None = None) -> App:
    """Build the application: storage, context, modules, dispatcher.

    If modules_root is None — auto-detect `modules/` next to main.py.
    """
    # 1. root detection
    if modules_root is None:
        modules_root = _find_modules_root(Path(sys.argv[0]).parent if sys.argv else Path.cwd())

    # 2. storage + core context
    storage = FsStorage(settings.root, settings=settings)
    rng = RNG()  # randomized on each start
    services = ServiceRegistry()
    events = EventBus(on_error=_log_event_error)
    core_lang_dir = Path(__file__).parent.parent / "core" / "lang"
    core_translation = Translation.from_dir(
        core_lang_dir,
        lang=settings.lang(),
        fallback_lang="en",
    )

    ctx = EngineContext(
        rng=rng,
        storage=storage,
        settings=settings,
        services=services,
        events=events,
        translation=core_translation,
    )

    # 3. discover + instantiate modules
    discovered = _discover_modules(modules_root)
    modules: dict[str, Module] = {}
    for name, folder in discovered:
        cls = _load_module_class(name, folder)
        version = _load_version(name)
        cls.__version__ = version
        instance = cls(ctx)
        modules[name] = instance

    # 4. two-phase wiring: init (register) → start (consume)
    for name, mod in modules.items():
        mod.init()
    for name, mod in modules.items():
        mod.start()

    # 5. dispatcher
    dispatcher = Dispatcher(ctx, settings, modules)

    return App(dispatcher, ctx, modules)


def _log_event_error(event: str, handler, exc: Exception) -> None:
    """Default error handler for EventBus — prints to stderr, does not raise."""
    print(f"[event error] {event} → {handler.__name__}: {exc!r}", file=sys.stderr)


# ---------- convenience for tests ----------

def bootstrap_with_settings_dict(data: dict, base_dir) -> App:
    """Bootstrap with in-memory settings (used by tests)."""
    settings = Settings(data, base_dir)
    return bootstrap(settings)
