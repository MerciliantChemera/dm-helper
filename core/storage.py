"""Storage abstraction and filesystem implementation.

Storage — minimal interface with relative POSIX paths. No domain semantics:
read, write, exists, list, delete, ensure_dir.

FsStorage — filesystem implementation for desktop and CLI.

ScopedStorage — a view of Storage rooted at a catalog path (returned by
storage.catalog("characters")). Convenience methods read_json / write_json
take stems (no .json extension) and handle JSON serialization.

Catalog names are resolved via Settings. FsStorage keeps a reference to
Settings solely for catalog() — everything else is path-in, data-out.
"""

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING

from .errors import StorageError

if TYPE_CHECKING:
    from .settings import Settings


class Storage(ABC):
    @abstractmethod
    def read(self, path: str) -> str | None: ...

    @abstractmethod
    def write(self, path: str, text: str) -> None: ...

    @abstractmethod
    def exists(self, path: str) -> bool: ...

    @abstractmethod
    def list(self, dir_path: str, pattern: str = "*.json") -> list[str]: ...

    @abstractmethod
    def delete(self, path: str) -> None: ...

    @abstractmethod
    def ensure_dir(self, dir_path: str) -> None: ...

    @abstractmethod
    def catalog(self, name: str) -> "ScopedStorage": ...


class FsStorage(Storage):
    def __init__(self, root, settings: "Settings | None" = None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._settings = settings

    def _path(self, rel: str) -> Path:
        return self.root / rel.lstrip("/")

    def read(self, path: str) -> str | None:
        p = self._path(path)
        if not p.exists():
            return None
        return p.read_text(encoding="utf-8")

    def write(self, path: str, text: str) -> None:
        p = self._path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def exists(self, path: str) -> bool:
        return self._path(path).exists()

    def list(self, dir_path: str, pattern: str = "*.json") -> list[str]:
        p = self._path(dir_path)
        if not p.exists():
            return []
        return sorted(x.stem for x in p.glob(pattern))

    def delete(self, path: str) -> None:
        p = self._path(path)
        if p.exists():
            p.unlink()

    def ensure_dir(self, dir_path: str) -> None:
        self._path(dir_path).mkdir(parents=True, exist_ok=True)

    def catalog(self, name: str) -> "ScopedStorage":
        if self._settings is None:
            raise StorageError(
                "Storage was constructed without Settings; catalog() is unavailable."
            )
        rel = self._settings.catalog(name)
        return ScopedStorage(self, rel)


class ScopedStorage:
    """Storage view rooted at a catalog path.

    read / write / exists / delete take a stem (no .json extension).
    list() returns stems.
    read_json / write_json wrap JSON (de)serialization.
    """

    def __init__(self, base: Storage, prefix: str):
        self._base = base
        self._prefix = prefix.strip("/")

    def _full(self, stem: str) -> str:
        stem = stem.lstrip("/")
        if stem.endswith(".json"):
            return f"{self._prefix}/{stem}"
        return f"{self._prefix}/{stem}.json"

    # --- low-level (text) ---

    def read(self, stem: str) -> str | None:
        return self._base.read(self._full(stem))

    def write(self, stem: str, text: str) -> None:
        self._base.write(self._full(stem), text)

    def exists(self, stem: str) -> bool:
        return self._base.exists(self._full(stem))

    def delete(self, stem: str) -> None:
        self._base.delete(self._full(stem))

    def list(self, pattern: str = "*.json") -> list[str]:
        return self._base.list(self._prefix, pattern)

    # --- JSON helpers ---

    def read_json(self, stem: str) -> dict | None:
        raw = self.read(stem)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            raise StorageError(f"Invalid JSON in {self._full(stem)}: {e}") from e

    def write_json(self, stem: str, data: dict) -> None:
        self.write(stem, json.dumps(data, ensure_ascii=False, indent=2))

    def ensure_dir(self) -> None:
        self._base.ensure_dir(self._prefix)
