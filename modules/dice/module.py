"""DiceModule — dice rolls, checks, saves, tables.

Services provided:
    dice.roll      — evaluate(expression, rng) → RollResult
    dice.roll-d20  — roll_d20(rng, adv, dis, modifier) → dict

Commands:
    roll <expr> [--adv|--dis] [--mod N] [--seed N]
    check <dc> [--mod N] [--adv|--dis] [--seed N]
    save <dc> [--mod N] [--adv|--dis] [--seed N]
    table [<name>] [--seed N]

--seed creates a one-shot RNG (does not affect ctx.rng).
--adv / --dis turn a plain 'd20' notation into 'd20adv' / 'd20dis';
if the notation is not a plain d20, an error is raised.
"""

from core.module import Module
from core.result import Result
from core.errors import InvalidArgs, NotFound, ExpressionError
from core.flags import flag_value, flag_truthy
from core.expression import evaluate
from core.rng import RNG


class DiceModule(Module):
    name = "dice"

    def __init__(self, ctx):
        super().__init__(ctx)
        self._tables_storage = None

    # ---------- lifecycle ----------

    def init(self):
        self.ctx.services.provide("dice.roll", self._service_roll)
        self.ctx.services.provide("dice.roll-d20", self._service_roll_d20)

    def start(self):
        self._tables_storage = self.ctx.storage.catalog("tables")

    # ---------- services (for other modules) ----------

    def _service_roll(self, expression: str, rng=None):
        return evaluate(expression, rng or self.ctx.rng)

    def _service_roll_d20(self, rng=None, advantage=False, disadvantage=False,
                          modifier=0) -> dict:
        return self._roll_d20(rng or self.ctx.rng, advantage, disadvantage,
                              modifier)

    # ---------- helpers ----------

    def _rng_for(self, flags):
        """Return (rng, seed_used). --seed → one-shot RNG(seed)."""
        seed_raw = flag_value(flags, "seed")
        if seed_raw is not None:
            try:
                seed = int(seed_raw)
            except (ValueError, TypeError):
                raise InvalidArgs(f"--seed: ожидается число, получено {seed_raw!r}")
            return RNG(seed), seed
        return self.ctx.rng, None

    def _roll_d20(self, rng, advantage: bool = False,
                  disadvantage: bool = False, modifier: int = 0) -> dict:
        adv = bool(advantage) and not bool(disadvantage)
        dis = bool(disadvantage) and not bool(advantage)
        if adv or dis:
            rolls = [rng.randint(1, 20), rng.randint(1, 20)]
            kept = max(rolls) if adv else min(rolls)
            mode = "adv" if adv else "dis"
        else:
            rolls = [rng.randint(1, 20)]
            kept = rolls[0]
            mode = "normal"
        return {
            "total": kept + modifier,
            "kept": kept,
            "rolls": rolls,
            "modifier": modifier,
            "mode": mode,
        }

    def _format_d20_roll(self, roll: dict) -> str:
        if roll["mode"] == "normal":
            base = f"{roll['kept']}"
        else:
            mode_label = "выгода" if roll["mode"] == "adv" else "помеха"
            rolls_str = ", ".join(str(r) for r in roll["rolls"])
            base = f"{roll['kept']} ({mode_label}: {rolls_str})"
        if roll["modifier"]:
            sign = "+" if roll["modifier"] > 0 else ""
            return f"{base} {sign}{roll['modifier']} = {roll['total']}"
        return base

    def _is_plain_d20(self, expression: str) -> bool:
        return expression.strip().lower().replace(" ", "") in ("d20", "1d20")

    def _apply_adv_dis_to_notation(self, expression: str, adv: bool,
                                   dis: bool) -> str:
        if not adv and not dis:
            return expression
        if not self._is_plain_d20(expression):
            raise InvalidArgs(
                "Флаги --adv/--dis применимы только к нотации 'd20' "
                "(например: dice roll d20 --adv). Для других кубиков "
                "используйте нотацию с adv/dis: 2d6adv."
            )
        if adv and dis:
            return "d20"
        return "d20adv" if adv else "d20dis"

    # ---------- commands ----------

    def cmd_roll(self, positional, flags):
        if not positional:
            raise InvalidArgs("Укажите нотацию. Пример: dice roll 3d6+2")
        expression = " ".join(positional)
        rng, seed_used = self._rng_for(flags)

        adv = flag_truthy(flags, "adv")
        dis = flag_truthy(flags, "dis")
        mod_raw = flag_value(flags, "mod")
        mod = 0
        if mod_raw is not None:
            try:
                mod = int(mod_raw)
            except (ValueError, TypeError):
                raise InvalidArgs(f"--mod: ожидается число, получено {mod_raw!r}")

        expression = self._apply_adv_dis_to_notation(expression, adv, dis)

        try:
            result = evaluate(expression, rng)
        except ExpressionError as e:
            raise InvalidArgs(f"Ошибка в нотации: {e}")

        total = result.total
        breakdown = result.breakdown

        if mod:
            total += mod
            sign = "+" if mod > 0 else ""
            breakdown = f"{breakdown} {sign}{mod} = {total}"

        text = f"{expression} → {breakdown}"

        payload = {
            "expression": expression,
            "total": total,
            "breakdown": breakdown,
            "parts": result.parts,
            "modifier": mod,
            "seed": seed_used if seed_used is not None else result.seed,
        }
        return Result.data(kind="dice_roll", payload=payload, text=text)

    def cmd_check(self, positional, flags):
        if not positional:
            raise InvalidArgs("Укажите DC. Пример: dice check 15 --mod 5")
        try:
            dc = int(positional[0])
        except ValueError:
            raise InvalidArgs(f"DC должен быть числом: {positional[0]!r}")
        rng, seed_used = self._rng_for(flags)

        adv = flag_truthy(flags, "adv")
        dis = flag_truthy(flags, "dis")
        mod_raw = flag_value(flags, "mod")
        mod = 0
        if mod_raw is not None:
            try:
                mod = int(mod_raw)
            except (ValueError, TypeError):
                raise InvalidArgs(f"--mod: ожидается число, получено {mod_raw!r}")

        roll = self._roll_d20(rng, adv, dis, mod)
        success = roll["total"] >= dc
        crit_success = roll["kept"] == 20
        crit_fail = roll["kept"] == 1

        verdict = "УСПЕХ" if success else "ПРОВАЛ"
        if crit_success:
            verdict = "КРИТ. УСПЕХ"
        if crit_fail:
            verdict = "КРИТ. ПРОВАЛ"

        text = f"Проверка DC {dc}: [{self._format_d20_roll(roll)}] → {verdict}"
        payload = {
            "dc": dc,
            "roll": roll,
            "success": success,
            "critical_success": crit_success,
            "critical_fail": crit_fail,
            "seed": seed_used,
        }
        return Result.data(kind="dice_check", payload=payload, text=text)

    def cmd_save(self, positional, flags):
        if not positional:
            raise InvalidArgs("Укажите DC. Пример: dice save 14 --mod 2")
        try:
            dc = int(positional[0])
        except ValueError:
            raise InvalidArgs(f"DC должен быть числом: {positional[0]!r}")
        rng, seed_used = self._rng_for(flags)

        adv = flag_truthy(flags, "adv")
        dis = flag_truthy(flags, "dis")
        mod_raw = flag_value(flags, "mod")
        mod = 0
        if mod_raw is not None:
            try:
                mod = int(mod_raw)
            except (ValueError, TypeError):
                raise InvalidArgs(f"--mod: ожидается число, получено {mod_raw!r}")

        roll = self._roll_d20(rng, adv, dis, mod)
        success = roll["total"] >= dc
        crit_success = roll["kept"] == 20
        crit_fail = roll["kept"] == 1

        verdict = "УСПЕХ" if success else "ПРОВАЛ"
        if crit_success:
            verdict = "КРИТ. УСПЕХ"
        if crit_fail:
            verdict = "КРИТ. ПРОВАЛ"

        text = f"Спасбросок DC {dc}: [{self._format_d20_roll(roll)}] → {verdict}"
        payload = {
            "dc": dc,
            "roll": roll,
            "success": success,
            "critical_success": crit_success,
            "critical_fail": crit_fail,
            "seed": seed_used,
        }
        return Result.data(kind="dice_save", payload=payload, text=text)

    def cmd_table(self, positional, flags):
        if not positional:
            tables = self._tables_storage.list()
            if not tables:
                return Result.text_only(
                    "Пользовательских таблиц нет. Добавьте data/tables/<имя>.json."
                )
            return Result.data(
                kind="dice_table_list",
                payload={"tables": tables},
                text="Таблицы: " + ", ".join(tables),
            )
        name = positional[0]
        if not self._tables_storage.exists(name):
            raise NotFound(f"Таблица '{name}' не найдена в data/tables/.")
        try:
            data = self._tables_storage.read_json(name)
        except Exception as e:
            raise InvalidArgs(f"Не удалось прочитать таблицу '{name}': {e}")
        entries = data.get("entries") if isinstance(data, dict) else data
        if not entries:
            raise InvalidArgs(f"Таблица '{name}' пустая.")

        rng, seed_used = self._rng_for(flags)
        weights = [e.get("weight", 1) if isinstance(e, dict) else 1 for e in entries]
        total = sum(weights)
        pick = rng.randint(1, total)
        acc = 0
        chosen = entries[0]
        for e, w in zip(entries, weights):
            acc += w
            if pick <= acc:
                chosen = e
                break
        text_result = (chosen.get("text", str(chosen))
                       if isinstance(chosen, dict) else str(chosen))
        return Result.data(
            kind="dice_table",
            payload={"table": name, "result": chosen, "pick": pick,
                     "seed": seed_used},
            text=f"[{name}] → {text_result}",
        )
