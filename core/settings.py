"""Project settings loader.

Settings reads settings.json (next to main.py) and gives modules:
  - catalog paths (settings.catalog("characters") → "characters");
  - command aliases (settings.aliases());
  - engine defaults (settings.engine("default_seed"));
  - language code (settings.lang(), default "ru").

Aliases format:
    "aliases": {
        "pins":     { "tokens": "note pins" },
        "bestiary": {
            "tokens": "creature --bestiary",
            "default_action": "creature list --bestiary"
        }
    }
`tokens` and `default_action` are command strings (parsed with shlex.split),
so values with spaces can be quoted:  "creature add -name 'Two Words'".
Old formats are also accepted:
    "aliases": { "pins": ["note", "pins"] }              (list)
    "aliases": { "pins": { "tokens": ["note", "pins"] } } (dict with lists)
and normalized internally to list[str].

default_action is used when the alias has no continuation (the next token is
the end of the line or a flag). Any extra tokens after the alias are appended
to default_action.

All catalog paths are relative to `root` (from settings.json). `root` itself
may be absolute or relative — relative is resolved against settings.json dir.

If settings.json is missing → SettingsError.
"""

import json
import shlex
from pathlib import Path

from .errors import SettingsError


def _tokens_from(value) -> list[str] | None:
    """Normalize a command value (string or list) into a list of tokens."""
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return shlex.split(value)
        except ValueError:
            return value.split()
    if isinstance(value, list):
        return [str(x) for x in value]
    return None


class Settings:
    def __init__(self, data: dict, base_dir):
        self._data = data
        self.base_dir = Path(base_dir)
        self.root = self._resolve_root(data.get("root", "data"))

    def _resolve_root(self, root_str: str) -> Path:
        p = Path(root_str)
        return p if p.is_absolute() else (self.base_dir / p).resolve()

    @classmethod
    def load(cls, path) -> "Settings":
        p = Path(path)
        if not p.exists():
            raise SettingsError(
                f"settings.json not found: {p}. Create it next to main.py."
            )
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise SettingsError(f"Invalid JSON in {p}: {e}") from e
        return cls(data, p.parent)

    # --- accessors ---

    def catalog(self, name: str) -> str:
        return self._data.get("catalogs", {}).get(name, name)
    
    def file(self, name: str) -> str:
        return self._data.get("files", {}).get(name, name)

    def aliases(self) -> dict[str, dict]:
        """Return normalized alias map: {name: {tokens: list[str], default_action: list[str] | None}}.

        Accepts strings (parsed via shlex), lists, or dict forms.
        """
        raw = self._data.get("aliases", {})
        out: dict[str, dict] = {}
        for name, val in raw.items():
            if isinstance(val, (str, list)):
                tokens = _tokens_from(val)
                if tokens:
                    out[name] = {"tokens": tokens, "default_action": None}
            elif isinstance(val, dict):
                tokens = _tokens_from(val.get("tokens"))
                if not tokens:
                    continue
                default_action = _tokens_from(val.get("default_action"))
                out[name] = {"tokens": tokens, "default_action": default_action}
        return out

    def engine(self, key: str, default=None):
        return self._data.get("engine", {}).get(key, default)

    def lang(self) -> str:
        return self._data.get("lang", "ru")
