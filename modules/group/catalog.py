"""GroupsCatalog — CRUD for named groups of creatures.

Storage: data/groups/<id>.json.

Group shape:
    {
      "id": "goblin_pack",
      "name": "Гоблины-разведчики",
      "description": "",
      "members": [
        {"ref": "goblin", "count": 5},
        {"ref": "wolf",   "count": 1}
      ]
    }

Service "catalog.groups" exposes:
    get(id) -> dict | None
    exists(id) -> bool
    list_ids() -> list[str]
    save(id, data)
    delete(id) -> bool
"""


class GroupsCatalog:
    def __init__(self, scoped_storage):
        self._s = scoped_storage

    def get(self, id: str) -> dict | None:
        data = self._s.read_json(id)
        if data is None:
            return None
        # ensure defaults
        data.setdefault("id", id)
        data.setdefault("name", id)
        data.setdefault("description", "")
        data.setdefault("members", [])
        return data

    def exists(self, id: str) -> bool:
        return self._s.exists(id)

    def list_ids(self) -> list[str]:
        return self._s.list()

    def save(self, id: str, data: dict) -> None:
        data = dict(data)
        data.setdefault("id", id)
        data.setdefault("name", id)
        data.setdefault("description", "")
        data.setdefault("members", [])
        self._s.write_json(id, data)

    def delete(self, id: str) -> bool:
        if not self._s.exists(id):
            return False
        self._s.delete(id)
        return True
