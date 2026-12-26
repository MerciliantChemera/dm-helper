"""FactsRepository — CRUD for DM facts in data/facts.json.

File structure:
    {
      "schema_version": 1,
      "next_id": N,
      "facts": [
        {
          "id": "f_001",
          "subject": "player1",
          "text": "...",
          "title": "...",
          "pinned": false,
          "tags": [],
          "created_at": "2024-01-15T10:00:00",
          "updated_at": "2024-01-15T10:00:00"
        },
        ...
      ]
    }

IDs are generated as f_001, f_002, ... (incrementing next_id).

Repository is passed a Storage and the file path (from settings.file("facts")).
"""

import datetime
import json

from core.errors import StorageError


DEFAULT_DATA = {"schema_version": 1, "next_id": 1, "facts": []}


class FactsRepository:
    def __init__(self, storage, path: str = "facts.json"):
        self._storage = storage
        self._path = path

    # ---------- low-level ----------

    def _read(self) -> dict:
        raw = self._storage.read(self._path)
        if raw is None:
            return {"schema_version": 1, "next_id": 1, "facts": []}
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            raise StorageError(f"Invalid JSON in {self._path}: {e}")
        if not isinstance(data, dict):
            raise StorageError(f"{self._path}: expected object at top level")
        data.setdefault("schema_version", 1)
        data.setdefault("facts", [])
        data.setdefault("next_id", len(data["facts"]) + 1)
        return data

    def _write(self, data: dict) -> None:
        self._storage.write(self._path, json.dumps(data, ensure_ascii=False, indent=2))

    def _gen_id(self, data: dict) -> str:
        n = data["next_id"]
        data["next_id"] = n + 1
        return f"f_{n:03d}"

    def _now(self) -> str:
        return datetime.datetime.now().isoformat(timespec="seconds")

    # ---------- public ----------

    def add(self, subject: str, text: str, title: str = "",
            pinned: bool = False, tags: list | None = None) -> dict:
        data = self._read()
        fid = self._gen_id(data)
        now = self._now()
        fact = {
            "id": fid,
            "subject": subject,
            "text": text,
            "title": title,
            "pinned": pinned,
            "tags": list(tags or []),
            "created_at": now,
            "updated_at": now,
        }
        data["facts"].append(fact)
        self._write(data)
        return fact

    def list(self, subject: str | None = None, pinned_only: bool = False) -> list[dict]:
        facts = self._read()["facts"]
        if subject is not None:
            facts = [f for f in facts if f.get("subject") == subject]
        if pinned_only:
            facts = [f for f in facts if f.get("pinned")]
        return facts

    def get(self, fid: str) -> dict | None:
        for f in self._read()["facts"]:
            if f.get("id") == fid:
                return f
        return None

    def pin(self, fid: str) -> dict | None:
        data = self._read()
        for f in data["facts"]:
            if f.get("id") == fid:
                f["pinned"] = True
                f["updated_at"] = self._now()
                self._write(data)
                return f
        return None

    def unpin(self, fid: str) -> dict | None:
        data = self._read()
        for f in data["facts"]:
            if f.get("id") == fid:
                f["pinned"] = False
                f["updated_at"] = self._now()
                self._write(data)
                return f
        return None

    def update(self, fid: str, text: str | None = None,
               title: str | None = None, tags: list | None = None) -> dict | None:
        data = self._read()
        for f in data["facts"]:
            if f.get("id") == fid:
                if text is not None:
                    f["text"] = text
                if title is not None:
                    f["title"] = title
                if tags is not None:
                    f["tags"] = list(tags)
                f["updated_at"] = self._now()
                self._write(data)
                return f
        return None

    def remove(self, fid: str) -> bool:
        data = self._read()
        before = len(data["facts"])
        data["facts"] = [f for f in data["facts"] if f.get("id") != fid]
        if len(data["facts"]) < before:
            self._write(data)
            return True
        return False

    def find(self, query: str) -> list[dict]:
        q = query.lower()
        out = []
        for f in self._read()["facts"]:
            haystack = " ".join([
                str(f.get("text", "")),
                str(f.get("title", "")),
                str(f.get("subject", "")),
                " ".join(str(t) for t in f.get("tags", [])),
            ]).lower()
            if q in haystack:
                out.append(f)
        return out
