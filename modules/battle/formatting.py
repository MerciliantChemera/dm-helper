"""Presentation helpers for the battle module."""

from core.render import table, kv_block

from .turn import sorted_combatants, current_combatant


def format_status_table(battle: dict, header: str | None = None) -> str:
    order = sorted_combatants(battle)
    cur = current_combatant(battle)
    lines = []
    if header:
        lines += [header, "─" * len(header), ""]
    who = cur["name"] if cur else "(ход не назначен)"
    lines.append(f"Раунд {battle['round']}  |  Ход: {who}")
    lines.append("")
    headers = ["Иниц.", "Имя", "HP", "КД", "Врем.", "Состояния"]
    aligns = ["right", "left", "right", "right", "right", "left"]
    rows = []
    for c in order:
        conds = ", ".join(
            x["name"] + (f"({x['duration']})" if "duration" in x else "")
            for x in c.get("conditions", [])
        ) or "—"
        marker = "▶ " if cur and c["id"] == cur["id"] else "  "
        hp = f"{c['hp']}/{c['max_hp']}" + (" ✝" if c["hp"] <= 0 else "")
        rows.append([
            c["init"], marker + c["name"] + " (" + c["id"] + ")",
            hp, c["ac"], c["temp_hp"], conds,
        ])
    lines.append(table(headers, rows, aligns=aligns))
    return "\n".join(lines)


def build_status_payload(battle: dict) -> dict:
    order = sorted_combatants(battle)
    cur = current_combatant(battle)
    return {
        "battle_id": battle.get("id"),
        "round": battle["round"],
        "current_turn": cur["id"] if cur else None,
        "combatants": [
            {
                "id": c["id"],
                "name": c["name"] + " (" + c["id"] + ")",
                "hp": c["hp"], "max_hp": c["max_hp"], "temp_hp": c["temp_hp"],
                "ac": c["ac"], "init": c["init"], "type": c["type"],
                "conditions": c.get("conditions", []),
                "is_current": bool(cur and c["id"] == cur["id"]),
                "is_defeated": c["hp"] <= 0,
            }
            for c in order
        ],
    }


def format_start_note(c: dict, meta: dict) -> str:
    return (
        f"  · {c['name']} (id={c['id']}, HP {c['hp']}, КД {c['ac']}, "
        f"иниц. {c['init']}) ← {meta['source']}"
        + (f", HP={meta['hp_note']}" if meta.get("hp_note") else "")
    )


def format_added_block(c: dict, meta: dict) -> str:
    return "\n".join([
        f"Добавлено: {c['name']} (id={c['id']})",
        "",
        kv_block([
            ("HP", f"{c['hp']}/{c['max_hp']}"
                   + (f"  ({meta['hp_note']})" if meta.get("hp_note") else "")),
            ("КД", c["ac"]),
            ("Иниц.", c["init"]),
            ("Тип", c["type"]),
            ("Статы из", meta["source"]),
        ]),
    ])


def format_added_text(added_pairs, group_name: str | None = None) -> str:
    blocks = [format_added_block(c, meta) for c, meta in added_pairs]
    body = "\n\n".join(blocks)
    n = len(added_pairs)
    if group_name:
        return f'Добавлено из группы "{group_name}": {n} участников.\n\n' + body
    if n > 1:
        return f"Добавлено {n} участников:\n\n" + body
    return body


def format_skipped_note(skipped) -> str:
    if not skipped:
        return ""
    items = []
    for cid, src in skipped:
        items.append(f"{cid} ({src})" if src else cid)
    return "Пропущены (уже в бою): " + ", ".join(items)


def format_damage(c: dict, amount: int, dmg_type: str | None,
                  absorbed: int, defeated: bool) -> str:
    suf = f" ({dmg_type})" if dmg_type else ""
    notes = []
    if absorbed:
        notes.append(f"временные HP поглотили {absorbed}")
    if defeated:
        notes.append("ПОВЕРЖЕН")
    suffix = (" — " + "; ".join(notes)) if notes else ""
    return (f"{c['name']} получает {amount}{suf}. "
            f"HP {c['hp']}/{c['max_hp']}{suffix}")


def format_heal(c: dict) -> str:
    return f"{c['name']} лечится. HP {c['hp']}/{c['max_hp']}"


def format_temp(c: dict) -> str:
    return f"{c['name']} получает {c['temp_hp']} временных HP."


def format_hp(c: dict) -> str:
    return (f"{c['name']}: {c['hp']}/{c['max_hp']} "
            f"(временные {c['temp_hp']})")


def format_next_turn(battle: dict, c: dict) -> str:
    return (f"Раунд {battle['round']}: ход {c['name']} "
            f"(HP {c['hp']}/{c['max_hp']})")


def format_turn(battle: dict, c: dict | None) -> str:
    if not c:
        return f"Раунд {battle['round']}: ход не назначен."
    return f"Раунд {battle['round']}: {c['name']} (HP {c['hp']}/{c['max_hp']})"


def format_init(c: dict, roll: dict | None = None, manual: bool = False) -> str:
    if manual or roll is None:
        return f"{c['name']}: инициатива {c['init']} (задано вручную)"
    return (f"{c['name']}: инициатива {roll['total']} "
            f"[d20 → {roll['kept']}]")


def format_condition_add(c: dict, cond: str, duration) -> str:
    return (f"{c['name']} получает состояние: {cond}"
            + (f" ({duration} раундов)" if duration else ""))


def format_condition_remove(c: dict, cond: str) -> str:
    return f"{c['name']} больше не {cond}"


def format_edit_line(c: dict) -> str:
    return (f"{c['name']} ({c['id']}): HP {c['hp']}/{c['max_hp']}, "
            f"temp {c['temp_hp']}, AC {c['ac']}, init {c['init']}, type {c['type']}")


def format_end_summary(bid: str, survivors: list, defeated: list,
                       synced: list, sync: bool) -> str:
    lines = [f'Сражение "{bid}" завершено.']
    if survivors:
        lines.append("Выжили: " + ", ".join(
            f"{c['name']} ({c['hp']}/{c['max_hp']})" for c in survivors))
    if defeated:
        lines.append("Повержены: " + ", ".join(c["name"] for c in defeated))
    if sync:
        if synced:
            lines.append("HP сохранено: " + ", ".join(synced))
        else:
            lines.append("HP не сохранено (нет player/character).")
    else:
        lines.append("Синхронизация HP пропущена (--no-sync).")
    return "\n".join(lines)
