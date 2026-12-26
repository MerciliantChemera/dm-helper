"""Creature — schema-backed creature model.

Defaults live in schema.py (SCHEMAS). Creature exposes them via Creature.defaults.
Battle uses service 'creature.defaults' (function kind -> dict) for unknown
creature defaults so both saving and battle share the same values.
"""

import copy
from .schema import SCHEMAS


class Creature:
    def __init__(self, data: dict | None = None, kind: str = "character"):
        self.kind = kind
        base = self.defaults(kind)
        if data:
            base.update(data)
        self.data = base

    @classmethod
    def defaults(cls, kind: str = "character") -> dict:
        schema = SCHEMAS.get(kind) or SCHEMAS["character"]
        return {field: copy.deepcopy(meta["default"]) for field, meta in schema.items()}

    def to_dict(self) -> dict:
        return dict(self.data)
