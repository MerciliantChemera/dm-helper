"""Target resolution for battle edit.

Supports:
  - exact id (case-insensitive)
  - exact name (case-insensitive; may match multiple)
  - selectors: 'all', 'enemy', 'ally', 'player'
  - group selector: '@group_name' (combatants added from that group)
  - wildcard on id: 'goblin*' (fnmatch)
  - multiple tokens: union of results
"""

import fnmatch
from core.errors import NotFound


def resolve_targets(battle: dict, tokens: list[str]) -> list[dict]:
    combatants = battle.get("combatants", [])
    result = []
    seen = set()

    def add(c):
        if c["id"] not in seen:
            seen.add(c["id"])
            result.append(c)

    for raw in tokens:
        tok = raw.strip()
        if not tok:
            continue
        low = tok.lower()
        matched_token = False

        if low in ("all", "*"):
            for c in combatants:
                add(c)
            matched_token = True
        elif low in ("enemy", "ally", "player"):
            for c in combatants:
                if (c.get("type") or "enemy").lower() == low:
                    add(c)
                    matched_token = True
        elif tok.startswith("@"):
            gname = tok[1:].strip().lower()
            for c in combatants:
                groups = c.get("groups") or []
                if any(g.lower() == gname for g in groups):
                    add(c)
                    matched_token = True
        elif "*" in tok:
            pat = low
            for c in combatants:
                if fnmatch.fnmatchcase(c["id"].lower(), pat):
                    add(c)
                    matched_token = True
        else:
            for c in combatants:
                if c["id"].lower() == low:
                    add(c)
                    matched_token = True
            if not matched_token:
                for c in combatants:
                    if (c.get("name") or "").lower() == low:
                        add(c)
                        matched_token = True

        if not matched_token:
            raise NotFound(f'Цель "{raw}" не найдена в сражении.')

    if not result:
        raise NotFound("Не найдено ни одной цели.")
    return result
