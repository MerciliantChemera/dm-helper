"""Resolve character inheritance from its bestiary_ref.

When a character has bestiary_ref = "goblin", and its own field is absent
or empty (for inheritable fields — tags, notes, skills), we pull that field
from bestiary/goblin.json.

The catalog layer (catalog.py) returns characters ALREADY with inheritance
applied — so battle and other consumers never think about it.

For an inheritable field:
  - if the character has a non-empty value → use it;
  - if the character has an empty value (None, "", [] ) → inherit from bestiary;
  - if the character has no such key at all → inherit from bestiary.
"""

from .schema import inherited_fields, inheritable_default, CHARACTER_SCHEMA


def _is_empty(value, default_value) -> bool:
    if value is None:
        return True
    if isinstance(value, (list, dict, str)) and len(value) == 0:
        return True
    return value == default_value


def apply_inheritance(character: dict, bestiary_getter) -> dict:
    """Return a merged dict: character's own fields + inherited from bestiary.

    bestiary_getter: callable(id) → bestiary dict | None.
    """
    result = dict(character)
    ref = character.get("bestiary_ref")
    if not ref:
        return result
    bestiary = bestiary_getter(ref)
    if not bestiary:
        return result

    for field in inherited_fields("character"):
        default = inheritable_default("character", field)
        if field not in character or _is_empty(character[field], default):
            if field in bestiary:
                result[field] = bestiary[field]
    return result
