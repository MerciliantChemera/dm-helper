"""Turn order: sorting, advancing, finding current turn."""


def sorted_combatants(battle: dict) -> list[dict]:
    """Combatants sorted by initiative descending; ties keep insertion order."""
    indexed = list(enumerate(battle["combatants"]))
    indexed.sort(key=lambda x: (-x[1]["init"], x[0]))
    return [c for _, c in indexed]


def current_combatant(battle: dict) -> dict | None:
    """The combatant whose turn it is, or None if no alive combatant."""
    order = sorted_combatants(battle)
    tid = battle.get("turn_id")
    if tid is not None:
        for c in order:
            if c["id"] == tid:
                return c if c["hp"] > 0 else None
    for c in order:
        if c["hp"] > 0:
            return c
    return None


def find_combatant(battle: dict, target: str) -> dict | None:
    """Find by id or name (case-insensitive)."""
    t = target.lower()
    for c in battle["combatants"]:
        if c["id"].lower() == t or c["name"].lower() == t:
            return c
    return None


def advance_turn(battle: dict) -> dict | None:
    """Advance to the next alive combatant. Returns it, or None if no alive."""
    order = sorted_combatants(battle)
    alive = [c for c in order if c["hp"] > 0]
    if not alive:
        return None
    tid = battle.get("turn_id")
    if tid is None:
        battle["turn_id"] = alive[0]["id"]
        return alive[0]

    ids = [c["id"] for c in alive]
    if tid in ids:
        idx = ids.index(tid)
        nxt = (idx + 1) % len(alive)
        if nxt == 0:
            battle["round"] += 1
        battle["turn_id"] = alive[nxt]["id"]
        return alive[nxt]

    # current turn belongs to a defeated/removed combatant
    order_ids = [c["id"] for c in order]
    if tid in order_ids:
        pos = order_ids.index(tid)
        for c in order[pos + 1:] + order[: pos + 1]:
            if c["hp"] > 0:
                battle["turn_id"] = c["id"]
                return c

    battle["turn_id"] = alive[0]["id"]
    return alive[0]
