"""Battle file I/O — reads and writes data/battles/<id>.json.

A battle is a JSON dict:
    {
      "schema_version": 1,
      "id": "<battle_id>",
      "round": int,
      "turn_id": str | None,
      "combatants": [Combatant, ...]
    }

Storage is scoped to the "battles" catalog. The `--id` flag on commands
selects the file; default "battle".
"""

from core.util import slugify


DEFAULT_ID = "battle"


def resolve_battle_id(flags) -> str:
    """Take --id from flags (default "battle") and slugify it."""
    from core.flags import flag_value
    raw = flag_value(flags, "id")
    return slugify(raw) if raw else DEFAULT_ID


def load_battle(scoped_storage, battle_id: str):
    """Return the battle dict or None if the file does not exist."""
    return scoped_storage.read_json(battle_id)


def save_battle(scoped_storage, battle_id: str, data: dict) -> None:
    scoped_storage.write_json(battle_id, data)


def clear_battle(scoped_storage, battle_id: str) -> bool:
    if not scoped_storage.exists(battle_id):
        return False
    scoped_storage.delete(battle_id)
    return True


def new_battle(battle_id: str) -> dict:
    return {
        "schema_version": 1,
        "id": battle_id,
        "round": 1,
        "turn_id": None,
        "combatants": [],
    }
