"""Field schemas and defaults for creatures."""

import copy

DEFAULT_SCHEMA_VERSION = 1.3


BESTIARY_SCHEMA = {
    "id":                {"default": None,          "comment": "Unique id (= filename stem)"},
    "name":              {"default": "",            "comment": "Display name"},
    "hp":                {"default": "2d4+4",       "comment": "HP formula: '2d6', '40+4d6', '10'"},
    "ac":                {"default": 10,            "comment": "Armor class"},
    "initiative_mod":    {"default": 0,             "comment": "Initiative modifier"},
    "type":              {"default": "enemy",       "comment": "enemy | ally | player"},
    "creature_type":     {"default": "humanoid",    "comment": "humanoid, undead, dragon, beast, ..."},
    "cr":                {"default": "",            "comment": "CR string: '1/4', '5', ..."},
    "size":              {"default": "medium",      "comment": "tiny | small | medium | large | huge | gargantuan"},
    "terrain":           {"default": [],            "comment": "List of terrains"},
    "source":            {"default": "",            "comment": "MM, Volo, homebrew, ..."},
    "tags":              {"default": [],            "comment": "DM tags"},
    "description":       {"default": "",            "comment": "Short description"},
    "notes":             {"default": "",            "comment": "DM notes"},
    "skills":            {"default": [],            "comment": "List of skills"},
    "schema_version":    {"default": DEFAULT_SCHEMA_VERSION},
}


CHARACTER_SCHEMA = {
    "id":                {"default": None},
    "name":              {"default": ""},
    "hp":                {"default": 10,            "comment": "Current HP (number)"},
    "max_hp":            {"default": 10,            "comment": "Max HP (number)"},
    "temp_hp":           {"default": 0,             "comment": "Temp HP (number)"},
    "ac":                {"default": 10},
    "initiative_mod":    {"default": 0},
    "type":              {"default": "enemy",       "comment": "enemy | ally | player"},
    "bestiary_ref":      {"default": None,          "comment": "Bestiary id, or null if custom"},
    "tags":              {"default": [],            "inherit": True},
    "notes":             {"default": "",            "inherit": True},
    "skills":            {"default": [],            "inherit": True},
    "schema_version":    {"default": DEFAULT_SCHEMA_VERSION},
}


PLAYER_SCHEMA = {
    "id":                {"default": None},
    "name":              {"default": ""},
    "hp":                {"default": 10,            "comment": "Current HP (number)"},
    "max_hp":            {"default": 10,            "comment": "Max HP (number)"},
    "temp_hp":           {"default": 0,             "comment": "Temp HP (number)"},
    "ac":                {"default": 10},
    "initiative_mod":    {"default": 0},
    "type":              {"default": "player"},
    "class":             {"default": "",            "comment": "fighter, wizard, ..."},
    "level":             {"default": 1},
    "player":            {"default": "",            "comment": "Name of the human player"},
    "tags":              {"default": ["player"]},
    "notes":             {"default": ""},
    "schema_version":    {"default": DEFAULT_SCHEMA_VERSION},
}


SCHEMAS = {
    "bestiary": BESTIARY_SCHEMA,
    "character": CHARACTER_SCHEMA,
    "player": PLAYER_SCHEMA,
}


def defaults(schema_name: str) -> dict:
    """Default values for the given schema (deep-copied)."""
    schema = SCHEMAS.get(schema_name) or SCHEMAS["character"]
    return {field: copy.deepcopy(meta["default"]) for field, meta in schema.items()}


def apply_defaults(data: dict, schema_name: str) -> dict:
    """Fill missing fields with defaults. Preserves order and extra keys."""
    schema = SCHEMAS[schema_name]
    result = {}
    for field, meta in schema.items():
        if field in data:
            result[field] = data[field]
        else:
            result[field] = copy.deepcopy(meta["default"])
    for k, v in data.items():
        if k not in result:
            result[k] = v
    return result


def inherited_fields(schema_name: str) -> list[str]:
    schema = SCHEMAS[schema_name]
    return [f for f, m in schema.items() if m.get("inherit")]


def inheritable_default(schema_name: str, field: str):
    return SCHEMAS[schema_name][field]["default"]
