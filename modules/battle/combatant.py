"""Combatant model and operations."""

from core.util import slugify
from core.flags import flag_value
from core.expression import evaluate
from core.errors import InvalidArgs, NotFound


def parse_battle_spec(spec: str):
    """Parse 'N*name:init' / '@name' / 'name:init' → (name, init, count, forced_group)."""
    s = spec.strip()
    forced_group = False
    if s.startswith("@"):
        forced_group = True
        s = s[1:]

    count = 1
    if "*" in s:
        a, b = s.split("*", 1)
        a, b = a.strip(), b.strip()
        if a.isdigit():
            count = int(a); s = b
        elif b.isdigit():
            s = a; count = int(b)
        else:
            raise InvalidArgs(f"Некорректная ссылка '{spec}'. Формат: 'ref' или 'N*ref'.")

    init_override = None
    if ":" in s:
        name, init_s = s.split(":", 1)
        try:
            init_override = int(init_s)
        except ValueError:
            raise InvalidArgs(f"Инициатива должна быть числом: {init_s!r} (в '{spec}')")
        s = name

    if not s:
        raise InvalidArgs(f"Пустая ссылка в '{spec}'.")
    if count < 1:
        raise InvalidArgs(f"Количество должно быть ≥ 1: '{spec}'.")

    return s, init_override, count, forced_group


def check_alive(cat_kind: str, entry, cid: str) -> None:
    """Raise InvalidArgs if creature from player/character is dead."""
    if entry is None:
        return
    if cat_kind not in ("player", "character"):
        return

    hp = entry.get("hp")
    if hp is not None:
        try:
            hp_val = int(hp)
        except (TypeError, ValueError):
            hp_val = None
        if hp_val is not None and hp_val <= 0:
            raise InvalidArgs(
                f"'{cid}' с HP {hp_val} не может участвовать в бою. "
                f"Сначала вылечите его (creature edit {cid} --hp N)."
            )


def resolve_stats(characters, bestiary, players, cid: str, flags,
                  defaults: dict | None = None,
                  source_override: str | None = None) -> dict:
    """Build stats from catalogs + explicit flags.

    Precedence: explicit flags > catalog entry (source_override or priority
    player > character > bestiary) > defaults (Creature) > hardcoded fallback.
    """
    explicit_hp = flag_value(flags, "hp")
    explicit_ac = flag_value(flags, "ac")
    explicit_name = flag_value(flags, "name")
    explicit_type = flag_value(flags, "type")

    base = defaults or {}
    data = {
        "hp": base.get("hp", 10),
        "temp_hp": base.get("temp_hp", 0),
        "ac": base.get("ac", 10),
        "name": cid,
        "type": base.get("type", "enemy"),
        "initiative_mod": base.get("initiative_mod", 0),
    }
    source = "default"

    cats = {"player": players, "character": characters, "bestiary": bestiary}

    if source_override:
        cat = cats.get(source_override)
        if cat is None:
            raise InvalidArgs(f"Источник '{source_override}' недоступен.")
        entry = cat.get(cid)
        if not entry:
            raise NotFound(f"'{cid}' не найден в {source_override}.")
        data.update({k: v for k, v in entry.items() if v is not None})
        source = source_override
    else:
        for label, cat in (
            ("player", players),
            ("character", characters),
            ("bestiary", bestiary),
        ):
            if cat is None:
                continue
            entry = cat.get(cid)
            if entry:
                data.update({k: v for k, v in entry.items() if v is not None})
                source = label
                break

    if source == "player":
        data["type"] = "player"

    if explicit_name is not None:
        data["name"] = explicit_name
    if explicit_ac is not None:
        data["ac"] = explicit_ac
    if explicit_type is not None:
        data["type"] = explicit_type
    if explicit_hp is not None:
        data["hp"] = explicit_hp

    return {"id": cid, "data": data, "source": source}


def _roll_init(rng, modifier: int = 0) -> int:
    return rng.randint(1, 20) + modifier


def make_combatant(battle: dict, cid: str, stats: dict,
                   init_override, init_mod: int, rng):
    data = stats["data"]

    hp_expr = data.get("hp", 10)
    hp_result = evaluate(str(hp_expr), rng)
    hp = hp_result.total
    hp_note = hp_result.breakdown if str(hp) != str(hp_expr) else None

    cid_base = slugify(cid)
    final_id = cid_base
    n = 2
    existing = {c["id"] for c in battle["combatants"]}
    while final_id in existing:
        final_id = f"{cid_base}_{n}"
        n += 1

    init = init_override if init_override is not None else _roll_init(rng, init_mod)

    c = {
        "id": final_id,
        "name": data.get("name", cid),
        "hp": hp,
        "max_hp": data.get("max_hp", hp),
        "temp_hp": data.get("temp_hp", 0),
        "ac": data.get("ac", 10),
        "init": init,
        "type": data.get("type", "enemy"),
        "source": stats["source"],
        "conditions": [],
    }
    battle["combatants"].append(c)
    return c, {"source": stats["source"], "hp_note": hp_note, "init": init}


def deal_damage(c: dict, amount: int):
    absorbed = min(c["temp_hp"], amount)
    c["temp_hp"] -= absorbed
    left = amount - absorbed
    before = c["hp"]
    c["hp"] = max(0, c["hp"] - left)
    return absorbed, c["hp"], (c["hp"] == 0 and before > 0)


def heal(c: dict, amount: int) -> int:
    c["hp"] = min(c["max_hp"], c["hp"] + amount)
    return c["hp"]


def set_temp(c: dict, amount: int) -> int:
    c["temp_hp"] = amount
    return c["temp_hp"]
