"""BattleModule — command layer for battles."""

from core.module import Module
from core.result import Result
from core.errors import InvalidArgs, NotFound
from core.flags import flag_value, flag_truthy

from . import battle_file
from . import formatting as fmt
from .combatant import deal_damage, heal, set_temp
from .roster import Roster
from .targets import resolve_targets
from .turn import advance_turn, current_combatant, find_combatant


def _int_flag(flags, key, err_message):
    raw = flag_value(flags, key)
    if raw is None:
        return None
    try:
        return int(raw)
    except (ValueError, TypeError):
        raise InvalidArgs(err_message.format(value=raw))


def _int_arg(positional, index, err_message):
    try:
        return int(positional[index])
    except (ValueError, IndexError):
        raise InvalidArgs(err_message)


class BattleModule(Module):
    name = "battle"

    def __init__(self, ctx):
        super().__init__(ctx)
        self._roster = None
        self._battles_storage = None
        self._dice_roll_d20 = None
        self._players = None
        self._characters = None

    def start(self):
        characters = self.ctx.services.require("catalog.characters")
        bestiary = self.ctx.services.require("catalog.bestiary")
        players = self.ctx.services.require("catalog.players")
        groups = self.ctx.services.optional("catalog.groups")
        self._battles_storage = self.ctx.storage.catalog("battles")
        self._dice_roll_d20 = self.ctx.services.optional("dice.roll-d20")
        self._players = players
        self._characters = characters

        defaults_fn = self.ctx.services.optional("creature.defaults")
        defaults = defaults_fn("character") if defaults_fn else None
        self._roster = Roster(characters, bestiary, players, groups, defaults=defaults)

    def _battle_id(self, flags):
        return battle_file.resolve_battle_id(flags)

    def _load(self, flags):
        bid = self._battle_id(flags)
        battle = battle_file.load_battle(self._battles_storage, bid)
        if battle is None:
            raise NotFound(f'Сражение "{bid}" не найдено. Начните с "battle start".')
        return bid, battle

    def _save(self, bid, battle):
        battle_file.save_battle(self._battles_storage, bid, battle)

    def _target(self, battle, target):
        c = find_combatant(battle, target)
        if not c:
            raise NotFound(f'Цель "{target}" не найдена.')
        return c

    def _roll_d20(self, adv, dis, modifier):
        if self._dice_roll_d20 is not None:
            return self._dice_roll_d20(
                advantage=adv, disadvantage=dis, modifier=modifier,
            )
        use_adv = bool(adv) and not bool(dis)
        use_dis = bool(dis) and not bool(adv)
        if use_adv or use_dis:
            rolls = [self.ctx.rng.randint(1, 20), self.ctx.rng.randint(1, 20)]
            kept = max(rolls) if use_adv else min(rolls)
            mode = "adv" if use_adv else "dis"
        else:
            rolls = [self.ctx.rng.randint(1, 20)]
            kept = rolls[0]
            mode = "normal"
        return {"total": kept + modifier, "kept": kept, "rolls": rolls,
                "modifier": modifier, "mode": mode}

    def _sync_hp(self, battle):
        synced = []
        for c in battle["combatants"]:
            src = c.get("source")
            if src == "player" and self._players is not None:
                existing = self._players.get(c["id"])
                if existing:
                    existing["hp"] = c["hp"]
                    existing["max_hp"] = c["max_hp"]
                    existing["temp_hp"] = c["temp_hp"]
                    self._players.save(c["id"], existing)
                    synced.append(c["id"])
            elif src == "character" and self._characters is not None:
                existing = (self._characters.get_raw(c["id"])
                            if hasattr(self._characters, "get_raw")
                            else self._characters.get(c["id"]))
                if existing:
                    existing["hp"] = c["hp"]
                    existing["max_hp"] = c["max_hp"]
                    existing["temp_hp"] = c["temp_hp"]
                    self._characters.save(c["id"], existing)
                    synced.append(c["id"])
        return synced

    # ---------- actions ----------

    def cmd_start(self, positional, flags):
        bid = self._battle_id(flags)
        if self._battles_storage.exists(bid) and not flag_truthy(flags, "force"):
            raise InvalidArgs(
                f'Сражение "{bid}" уже существует. Используйте "battle end" '
                f"или флаг --force."
            )
        if not positional:
            raise InvalidArgs("Укажите хотя бы одного участника: battle start <id> ...")

        explicit_init = _int_flag(flags, "init", "Инициатива должна быть числом: {value!r}")

        battle = battle_file.new_battle(bid)
        added = []
        skipped = []
        for spec in positional:
            pairs, _group_name, sk = self._roster.add_spec(
                battle, spec, flags, self.ctx.rng, explicit_init=explicit_init,
            )
            added.extend(pairs)
            skipped.extend(sk)

        first = advance_turn(battle)
        battle["turn_id"] = first["id"] if first else None
        self._save(bid, battle)

        res = Result.data(
            kind="battle_status",
            payload=fmt.build_status_payload(battle),
            text=fmt.format_status_table(battle, header=f'Сражение "{bid}" началось'),
        )
        if added:
            res.text += "\n\nДобавлены:\n" + "\n".join(
                fmt.format_start_note(c, meta) for c, meta in added)
        sk_note = fmt.format_skipped_note(skipped)
        if sk_note:
            res.text += "\n\n" + sk_note
        return res

    def cmd_add(self, positional, flags):
        bid, battle = self._load(flags)
        if not positional:
            raise InvalidArgs("Укажите id существа. Пример: battle add goblin --hp 40+4d6")
        explicit_init = _int_flag(flags, "init", "Инициатива должна быть числом: {value!r}")

        added, group_name, skipped = self._roster.add_spec(
            battle, positional[0], flags, self.ctx.rng,
            explicit_init=explicit_init,
        )
        self._save(bid, battle)

        combatants = [c for c, _ in added]
        payload = {
            "battle_id": bid,
            "combatants": combatants,
            "added": combatants,
            "skipped": [{"id": cid, "source": src} for cid, src in skipped],
        }
        if group_name:
            payload["group"] = group_name
        if len(combatants) == 1:
            payload["combatant"] = combatants[0]
            payload["source"] = added[0][1]["source"]

        if group_name and not combatants:
            text = f'Группа "{group_name}": все участники уже в бою.'
        else:
            text = fmt.format_added_text(added, group_name)
        sk_note = fmt.format_skipped_note(skipped)
        if sk_note:
            text += ("\n\n" if text else "") + sk_note

        return Result.data(
            kind="battle_add_group" if group_name else "battle_add",
            payload=payload,
            text=text,
        )

    def cmd_edit(self, positional, flags):
        """battle edit <targets...> [--hp N] [--max-hp N] [--temp-hp N]
        [--ac N] [--init N | --init-roll [--adv|--dis] [--mod N]]
        [--name "..."] [--type enemy|ally|player]
        Without flags — show current stats of targets.
        """
        bid, battle = self._load(flags)
        if not positional:
            raise InvalidArgs("Укажите цель(и): battle edit <targets...> [flags]")
        targets = resolve_targets(battle, positional)

        hp = _int_flag(flags, "hp", "HP должно быть числом: {value!r}")
        max_hp = _int_flag(flags, "max-hp", "max-hp должен быть числом: {value!r}")
        temp_hp = _int_flag(flags, "temp-hp", "temp-hp должен быть числом: {value!r}")
        ac = _int_flag(flags, "ac", "AC должен быть числом: {value!r}")
        init_val = _int_flag(flags, "init", "init должен быть числом: {value!r}")
        init_roll = flag_truthy(flags, "init-roll")
        adv = flag_truthy(flags, "adv")
        dis = flag_truthy(flags, "dis")
        mod = _int_flag(flags, "mod", "mod должен быть числом: {value!r}") or 0
        name = flag_value(flags, "name")
        ctype = flag_value(flags, "type")

        if init_val is not None and init_roll:
            raise InvalidArgs("Нельзя одновременно --init и --init-roll.")
        if ctype is not None and ctype not in ("enemy", "ally", "player"):
            raise InvalidArgs("type должен быть: enemy | ally | player.")
        if hp is not None and hp < 0:
            raise InvalidArgs("hp не может быть отрицательным.")
        if max_hp is not None and max_hp < 1:
            raise InvalidArgs("max-hp должен быть ≥ 1.")
        if temp_hp is not None and temp_hp < 0:
            raise InvalidArgs("temp-hp не может быть отрицательным.")
        if ac is not None and ac < 0:
            raise InvalidArgs("ac не может быть отрицательным.")

        has_changes = any(x is not None for x in (
            hp, max_hp, temp_hp, ac, init_val, name, ctype,
        )) or init_roll

        rolls = []
        if has_changes:
            for c in targets:
                if max_hp is not None:
                    c["max_hp"] = max(1, max_hp)
                if hp is not None:
                    if max_hp is None and hp > c["max_hp"]:
                        c["max_hp"] = hp
                    c["hp"] = max(0, min(hp, c["max_hp"]))
                elif max_hp is not None and c["hp"] > c["max_hp"]:
                    c["hp"] = c["max_hp"]
                if temp_hp is not None:
                    c["temp_hp"] = max(0, temp_hp)
                if ac is not None:
                    c["ac"] = ac
                if init_val is not None:
                    c["init"] = init_val
                if init_roll:
                    roll = self._roll_d20(adv, dis, mod)
                    c["init"] = roll["total"]
                    rolls.append({"id": c["id"], "roll": roll})
                if name is not None:
                    c["name"] = name
                if ctype is not None:
                    c["type"] = ctype
            self._save(bid, battle)

        text = "\n".join(fmt.format_edit_line(c) for c in targets)
        payload = {
            "battle_id": bid,
            "combatants": [dict(c) for c in targets],
            "count": len(targets),
            "updated": bool(has_changes),
        }
        if len(targets) == 1:
            payload["combatant"] = dict(targets[0])
        if rolls:
            payload["rolls"] = rolls
        return Result.data(kind="battle_edit", payload=payload, text=text)

    def cmd_remove(self, positional, flags):
        bid, battle = self._load(flags)
        if not positional:
            raise InvalidArgs("Укажите цель.")
        c = self._target(battle, positional[0])
        battle["combatants"] = [x for x in battle["combatants"] if x["id"] != c["id"]]
        self._save(bid, battle)
        return Result.data(kind="battle_remove",
                           payload={"id": c["id"], "name": c["name"]},
                           text=f"Убрано: {c['name']}")

    def cmd_defeat(self, positional, flags):
        bid, battle = self._load(flags)
        if not positional:
            raise InvalidArgs("Укажите цель.")
        c = self._target(battle, positional[0])
        c["hp"] = 0
        self._save(bid, battle)
        return Result.data(kind="battle_defeat",
                           payload={"id": c["id"], "name": c["name"]},
                           text=f"{c['name']}: побеждён.")

    def cmd_damage(self, positional, flags):
        bid, battle = self._load(flags)
        if len(positional) < 2:
            raise InvalidArgs("Использование: battle damage <цель> <N>")
        c = self._target(battle, positional[0])
        amount = _int_arg(positional, 1, "Урон должен быть числом.")
        absorbed, _hp, defeated = deal_damage(c, amount)
        self._save(bid, battle)
        dmg_type = flag_value(flags, "type")
        return Result.data(
            kind="battle_damage",
            payload={"id": c["id"], "name": c["name"], "damage": amount,
                     "type": dmg_type, "absorbed_by_temp": absorbed,
                     "hp": c["hp"], "max_hp": c["max_hp"], "defeated": defeated},
            text=fmt.format_damage(c, amount, dmg_type, absorbed, defeated),
        )

    def cmd_heal(self, positional, flags):
        bid, battle = self._load(flags)
        if len(positional) < 2:
            raise InvalidArgs("Использование: battle heal <цель> <N>")
        c = self._target(battle, positional[0])
        amount = _int_arg(positional, 1, "Лечение должно быть числом.")
        heal(c, amount)
        self._save(bid, battle)
        return Result.data(
            kind="battle_heal",
            payload={"id": c["id"], "name": c["name"], "heal": amount,
                     "hp": c["hp"], "max_hp": c["max_hp"]},
            text=fmt.format_heal(c),
        )

    def cmd_hp(self, positional, flags):
        """Deprecated alias: use 'battle edit <target>' (without flags)."""
        bid, battle = self._load(flags)
        if not positional:
            raise InvalidArgs("Укажите цель.")
        c = self._target(battle, positional[0])
        return Result.data(
            kind="battle_hp",
            payload={"id": c["id"], "name": c["name"], "hp": c["hp"],
                     "max_hp": c["max_hp"], "temp_hp": c["temp_hp"]},
            text=fmt.format_hp(c),
        )

    def cmd_temp(self, positional, flags):
        """Deprecated alias: use 'battle edit <target> --temp-hp N'."""
        bid, battle = self._load(flags)
        if len(positional) < 2:
            raise InvalidArgs("Использование: battle temp <цель> <N>")
        c = self._target(battle, positional[0])
        amount = _int_arg(positional, 1, "Временные HP должны быть числом.")
        set_temp(c, amount)
        self._save(bid, battle)
        return Result.data(
            kind="battle_temp",
            payload={"id": c["id"], "name": c["name"], "temp_hp": c["temp_hp"]},
            text=fmt.format_temp(c),
        )

    def cmd_next(self, positional, flags):
        bid, battle = self._load(flags)
        c = advance_turn(battle)
        self._save(bid, battle)
        if not c:
            return Result.text_only("Живых участников нет.")
        return Result.data(
            kind="battle_next",
            payload={"round": battle["round"],
                     "turn": {"id": c["id"], "name": c["name"],
                              "hp": c["hp"], "max_hp": c["max_hp"]}},
            text=fmt.format_next_turn(battle, c),
        )

    def cmd_turn(self, positional, flags):
        bid, battle = self._load(flags)
        c = current_combatant(battle)
        if not c:
            return Result.text_only(fmt.format_turn(battle, None))
        return Result.data(
            kind="battle_turn",
            payload={"round": battle["round"],
                     "turn": {"id": c["id"], "name": c["name"]}},
            text=fmt.format_turn(battle, c),
        )

    def cmd_init(self, positional, flags):
        """Deprecated alias: use 'battle edit <target> --init N' / '--init-roll'."""
        bid, battle = self._load(flags)
        if not positional:
            raise InvalidArgs("Укажите цель.")
        c = self._target(battle, positional[0])

        value = _int_flag(flags, "value", "Значение инициативы должно быть числом: {value!r}")
        if value is not None:
            c["init"] = value
            roll_payload = None
            text = fmt.format_init(c, manual=True)
        else:
            adv = flag_truthy(flags, "adv")
            dis = flag_truthy(flags, "dis")
            mod = _int_flag(flags, "mod", "Модификатор должен быть числом: {value!r}") or 0
            roll = self._roll_d20(adv, dis, mod)
            c["init"] = roll["total"]
            roll_payload = roll
            text = fmt.format_init(c, roll=roll)
        self._save(bid, battle)
        payload = {"id": c["id"], "name": c["name"], "init": c["init"]}
        if roll_payload is not None:
            payload["roll"] = roll_payload
        return Result.data(kind="battle_init", payload=payload, text=text)

    def cmd_condition(self, positional, flags):
        bid, battle = self._load(flags)
        if len(positional) < 3:
            raise InvalidArgs("Использование: battle condition add|remove <цель> <состояние>")
        op, target, cond = positional[0].lower(), positional[1], positional[2]
        c = self._target(battle, target)
        conds = c.setdefault("conditions", [])

        if op == "add":
            duration = _int_flag(flags, "duration",
                                 "Длительность должна быть числом: {value!r}")
            conds[:] = [x for x in conds if x["name"] != cond]
            entry = {"name": cond}
            if duration is not None:
                entry["duration"] = duration
            conds.append(entry)
            self._save(bid, battle)
            return Result.data(
                kind="battle_condition",
                payload={"id": c["id"], "op": "add", "condition": entry},
                text=fmt.format_condition_add(c, cond, duration),
            )
        if op == "remove":
            conds[:] = [x for x in conds if x["name"] != cond]
            self._save(bid, battle)
            return Result.data(
                kind="battle_condition",
                payload={"id": c["id"], "op": "remove", "condition": cond},
                text=fmt.format_condition_remove(c, cond),
            )
        raise InvalidArgs(f"Неизвестная операция: {op}")

    def cmd_status(self, positional, flags):
        bid, battle = self._load(flags)
        return Result.data(
            kind="battle_status",
            payload=fmt.build_status_payload(battle),
            text=fmt.format_status_table(battle),
        )

    def cmd_end(self, positional, flags):
        bid, battle = self._load(flags)
        survivors = [c for c in battle["combatants"] if c["hp"] > 0]
        defeated = [c for c in battle["combatants"] if c["hp"] <= 0]

        sync = not flag_truthy(flags, "no-sync")
        synced = self._sync_hp(battle) if sync else []

        battle_file.clear_battle(self._battles_storage, bid)
        return Result.data(
            kind="battle_end",
            payload={
                "battle_id": bid,
                "survivors": [{"id": c["id"], "name": c["name"],
                               "hp": c["hp"], "max_hp": c["max_hp"]}
                              for c in survivors],
                "defeated": [{"id": c["id"], "name": c["name"]}
                             for c in defeated],
                "synced": synced,
            },
            text=fmt.format_end_summary(bid, survivors, defeated, synced, sync),
        )
