"""EntityCatalog implementations for the creature module.

Provides three contracts via services:
    "catalog.bestiary"   → bestiary templates
    "catalog.characters" → DM's creatures (with inheritance from bestiary)
    "catalog.players"    → players and their pets

Each catalog exposes:
    get(id) → dict | None       (with inheritance applied for characters)
    exists(id) → bool
    list_ids() → list[str]
    save(id, data) → None       (applies schema defaults)
    delete(id) → bool
"""

from .schema import apply_defaults
from .inheritance import apply_inheritance


class BestiaryCatalog:
    def __init__(self, scoped_storage):
        self._s = scoped_storage

    def get(self, id: str) -> dict | None:
        return self._s.read_json(id)

    def exists(self, id: str) -> bool:
        return self._s.exists(id)

    def list_ids(self) -> list[str]:
        return self._s.list()

    def save(self, id: str, data: dict) -> None:
        data = dict(data)
        data.setdefault("id", id)
        full = apply_defaults(data, "bestiary")
        self._s.write_json(id, full)

    def delete(self, id: str) -> bool:
        if not self._s.exists(id):
            return False
        self._s.delete(id)
        return True


class CharactersCatalog:
    def __init__(self, scoped_storage, bestiary_catalog: BestiaryCatalog):
        self._s = scoped_storage
        self._bestiary = bestiary_catalog

    def get(self, id: str) -> dict | None:
        data = self._s.read_json(id)
        if data is None:
            return None
        return apply_inheritance(data, self._bestiary.get)

    def get_raw(self, id: str) -> dict | None:
        """Without inheritance — for edit."""
        return self._s.read_json(id)

    def exists(self, id: str) -> bool:
        return self._s.exists(id)

    def list_ids(self) -> list[str]:
        return self._s.list()

    def save(self, id: str, data: dict) -> None:
        data = dict(data)
        data.setdefault("id", id)
        if "hp" in data and "max_hp" not in data:
            data["max_hp"] = data["hp"]
        full = apply_defaults(data, "character")
        self._s.write_json(id, full)

    def delete(self, id: str) -> bool:
        if not self._s.exists(id):
            return False
        self._s.delete(id)
        return True


class PlayersCatalog:
    def __init__(self, scoped_storage):
        self._s = scoped_storage

    def get(self, id: str) -> dict | None:
        return self._s.read_json(id)

    def exists(self, id: str) -> bool:
        return self._s.exists(id)

    def list_ids(self) -> list[str]:
        return self._s.list()

    def save(self, id: str, data: dict) -> None:
        data = dict(data)
        data.setdefault("id", id)
        data.setdefault("type", "player")
        if "hp" in data and "max_hp" not in data:
            data["max_hp"] = data["hp"]
        full = apply_defaults(data, "player")
        self._s.write_json(id, full)

    def delete(self, id: str) -> bool:
        if not self._s.exists(id):
            return False
        self._s.delete(id)
        return True
