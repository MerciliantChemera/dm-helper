"""Skill parsing and normalization.

A skill is a dict:
    name        (n)   required
    action      (a)   action | bonus | reaction | legendary | lair | free
    attack_bonus(atk) int
    save_dc     (dc)  int
    save        (sv)  STR | DEX | CON | INT | WIS | CHA
    damage      (d)   formula string ('2d4+2')
    dmg_type    (t)   bludgeoning, fire, ...
    target      (tg)  one | aoe | self | ...
    range       (r)   '15ft', ...
    uses        (u)   int
    restore           short | long | turn
    notes             free text

Input: a string like "name=Удар;a=action;atk=5;d=2d4+2;t=bludgeoning;tg=one"
Keys separated by ';' or ','. Aliases are canonicalized.
"""

from core.errors import InvalidArgs

_INT_FIELDS = {"attack_bonus", "save_dc", "uses"}
_VALID_ACTIONS = {"action", "bonus", "reaction", "legendary", "lair", "free"}
_ALIASES = {
    "n": "name", "a": "action", "d": "damage", "t": "dmg_type", "type": "dmg_type",
    "atk": "attack_bonus", "attack-bonus": "attack_bonus",
    "dc": "save_dc", "save-dc": "save_dc",
    "sv": "save", "save": "save",
    "tg": "target", "target": "target",
    "r": "range", "range": "range",
    "u": "uses", "use": "uses", "uses": "uses",
    "note": "notes", "notes": "notes",
    "restore": "restore",
}


def parse_kv(s: str) -> dict:
    parts = s.split(";") if ";" in s else s.split(",")
    out = {}
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise InvalidArgs(f"Навык: ожидается 'key=value', получено {part!r}")
        k, v = part.split("=", 1)
        k = k.strip().lower().replace("-", "_")
        k = _ALIASES.get(k, k)
        out[k] = v.strip()
    return out


def normalize(raw: dict) -> dict:
    skill = {}
    for k, v in raw.items():
        if k in _INT_FIELDS:
            try:
                skill[k] = int(v)
            except ValueError:
                raise InvalidArgs(f"Навык: поле '{k}' должно быть числом, получено {v!r}")
        else:
            skill[k] = v
    if not skill.get("name"):
        raise InvalidArgs("Навык: обязательно поле 'name'.")
    if "action" in skill and skill["action"] not in _VALID_ACTIONS:
        raise InvalidArgs(
            f"Навык: action должно быть одним из {sorted(_VALID_ACTIONS)}, "
            f"получено {skill['action']!r}"
        )
    return skill


def parse_skill(s: str) -> dict:
    return normalize(parse_kv(s))
