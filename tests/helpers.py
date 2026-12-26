"""Helpers for tests: build an isolated App with temp data root."""

import tempfile
from pathlib import Path

from app.facade import bootstrap
from core.settings import Settings


def fresh_data_root() -> Path:
    """Temp directory with the standard catalog layout."""
    tmp = Path(tempfile.mkdtemp(prefix="dm_test_"))
    return tmp


def make_app(data_root: Path | None = None, lang: str = "ru"):
    """Build an App with isolated data root and all current modules."""
    root = data_root or fresh_data_root()
    settings_data = {
        "root": str(root),
        "lang": lang,
        "catalogs": {
            "bestiary": "bestiary",
            "characters": "characters",
            "players": "players",
            "groups": "groups",
            "battles": "battles",
            "logs": "logs",
            "tables": "tables",
            "notes": "notes",
        },
        "aliases": {},
        "engine": {"default_seed": None},
    }
    settings = Settings(settings_data, root)
    # modules_root = project root / modules
    project_root = Path(__file__).parent.parent
    app = bootstrap(settings, modules_root=project_root / "modules")
    return app, root
