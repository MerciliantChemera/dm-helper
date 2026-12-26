"""CreatureModule — CRUD for bestiary / characters / players.

Default catalog: characters (DM creatures). With --bestiary → bestiary.

Commands:
    add, show, edit, remove, list,
    skill (add/edit/remove/list/reset),
    tag / untag,
    link / unlink,
    reroll-hp

Flag names in code use dashes (same as in help.json and CLI):
    from-bestiary, init-mod, tag-rm, terrain-rm, skill-rm,
    creature-type, keep-ratio.
"""

import json

from core.module import Module
from core.result import Result
from core.errors import InvalidArgs, NotFound
from core.flags import flag_value, flag_truthy, flag_list
from core.util import slugify
from core.expression import evaluate
from core.render import table, kv_block

from .creature import Creature
from .skills import parse_skill, parse_kv
from .schema import apply_defaults


DEFAULT_LIST_LIMIT = 100


class CreatureModule(Module):
    name = "creature"

    def __init__(self, ctx):
        super().__init__(ctx)
        self._bestiary = None
        self._characters = None
        self._players = None

    # ---------- lifecycle ----------

    def init(self):
        from .catalog import BestiaryCatalog, CharactersCatalog, PlayersCatalog

        bestiary_s = self.ctx.storage.catalog("bestiary")
        characters_s = self.ctx.storage.catalog("characters")
        players_s = self.ctx.storage.catalog("players")

        bestiary = BestiaryCatalog(bestiary_s)
        characters = CharactersCatalog(characters_s, bestiary)
        players = PlayersCatalog(players_s)

        self.ctx.services.provide("catalog.bestiary", bestiary)
        self.ctx.services.provide("catalog.characters", characters)
        self.ctx.services.provide("catalog.players", players)
        self.ctx.services.provide("creature.defaults", Creature.defaults)

        self._bestiary = bestiary
        self._characters = characters
        self._players = players

    def start(self):
        pass

    # ---------- helpers ----------

    def _catalog(self, flags):
        if flag_truthy(flags, "bestiary"):
            return "bestiary", self._bestiary
        return "character", self._characters

    def _apply_list_ops(self, data: dict, field: str, add_flag: str,
                        rm_flag: str, set_flag: str, flags,
                        lower: bool = True) -> bool:
        add_vals = flag_list(flags, add_flag)
        rm_vals = flag_list(flags, rm_flag)
        set_vals = flag_list(flags, set_flag) if set_flag in flags else None

        if not add_vals and not rm_vals and set_vals is None:
            return False

        def split(vals):
            out = []
            for item in vals:
                for t in str(item).split(","):
                    t = t.strip()
                    if lower:
                        t = t.lower()
                    if t:
                        out.append(t)
            return out

        if set_vals is not None:
            current = split(set_vals)
        else:
            current = list(data.get(field, []))

        if rm_vals:
            to_rm = set(split(rm_vals))
            current = [x for x in current if x not in to_rm]
        if add_vals:
            for x in split(add_vals):
                if x not in current:
                    current.append(x)

        data[field] = current
        return True

    def _apply_skills_ops(self, data: dict, flags) -> bool:
        add_vals = flag_list(flags, "skill")
        rm_vals = flag_list(flags, "skill-rm")
        set_vals = flag_list(flags, "skills") if "skills" in flags else None

        if not add_vals and not rm_vals and set_vals is None:
            return False

        if set_vals is not None:
            current = [parse_skill(str(s)) for s in set_vals if str(s).strip()]
        else:
            current = list(data.get("skills", []))

        if rm_vals:
            to_rm = {str(x).strip() for x in rm_vals}
            current = [s for s in current if s.get("name") not in to_rm]

        if add_vals:
            for raw in add_vals:
                skill = parse_skill(str(raw))
                for i, existing in enumerate(current):
                    if existing.get("name") == skill["name"]:
                        current[i] = skill
                        break
                else:
                    current.append(skill)

        data["skills"] = current
        return True

    def _apply_common_fields(self, data: dict, flags, catalog_kind: str,
                             is_add: bool = False) -> list:
        applied = []

        scalar_map = {
            "name": ("name", None),
            "temp-hp": ("temp_hp", int),
            "ac": ("ac", int),
            "init-mod": ("initiative_mod", int),
            "type": ("type", None),
            "notes": ("notes", None),
            "description": ("description", None),
            "creature-type": ("creature_type", lambda x: str(x).lower()),
            "cr": ("cr", str),
            "size": ("size", lambda x: str(x).lower()),
            "source": ("source", None),
            "class": ("class", None),
            "level": ("level", int),
            "player": ("player", None),
        }
        for flag_key, (field_key, conv) in scalar_map.items():
            if flag_key in flags:
                raw = flag_value(flags, flag_key)
                data[field_key] = conv(raw) if conv else raw
                applied.append(field_key)

        if "hp" in flags:
            hp_raw = flag_value(flags, "hp")
            if catalog_kind == "bestiary":
                data["hp"] = str(hp_raw)
            else:
                r = evaluate(str(hp_raw), self.ctx.rng)
                data["hp"] = r.total
                if is_add and "max_hp" not in data:
                    data["max_hp"] = r.total
            applied.append("hp")

        if self._apply_list_ops(data, "tags", "tag", "tag-rm", "tags", flags):
            applied.append("tags")
        if self._apply_list_ops(data, "terrain", "terrain", "terrain-rm",
                                "terrains", flags):
            applied.append("terrain")
        if self._apply_skills_ops(data, flags):
            applied.append("skills")

        return applied

    # ---------- actions ----------

    def cmd_add(self, positional, flags):
        if not positional:
            raise InvalidArgs(
                "Укажите id существа. Пример: creature add goblin_2 --from-bestiary goblin"
            )
        cid = slugify(positional[0])
        catalog_kind, catalog = self._catalog(flags)

        if not flag_truthy(flags, "force"):
            if catalog.exists(cid):
                raise InvalidArgs(
                    f"Запись '{cid}' уже существует в {catalog_kind}. "
                    f"Используйте 'creature edit {cid}' или флаг --force."
                )

        data = {}

        from_b = flag_value(flags, "from-bestiary")
        if catalog_kind == "character" and from_b:
            b = self._bestiary.get(from_b)
            if b is None:
                raise NotFound(f"Бестиарий '{from_b}' не найден.")
            data["bestiary_ref"] = from_b
            for field in ("name", "ac", "initiative_mod", "type"):
                if b.get(field) is not None:
                    data[field] = b[field]
            hp_formula = b.get("hp", 10)
            r = evaluate(str(hp_formula), self.ctx.rng)
            data["hp"] = r.total
            data["max_hp"] = r.total
            data["temp_hp"] = 0

        self._apply_common_fields(data, flags, catalog_kind, is_add=True)
        catalog.save(cid, data)
        saved = catalog.get(cid)

        lines = [f"Создано [{catalog_kind}]: {cid}"]
        if saved.get("bestiary_ref"):
            lines.append(f"  bestiary_ref: {saved['bestiary_ref']}")
        if catalog_kind == "bestiary":
            lines.append(f"  HP {saved.get('hp')}  КД {saved.get('ac')}  CR {saved.get('cr', '—')}")
        else:
            lines.append(
                f"  HP {saved.get('hp')}/{saved.get('max_hp', saved.get('hp'))}  "
                f"КД {saved.get('ac')}  иниц. +{saved.get('initiative_mod', 0)}"
            )

        return Result.data(
            kind="creature_add",
            payload={"creature": saved, "catalog": catalog_kind, "id": cid},
            text="\n".join(lines),
        )

    def cmd_show(self, positional, flags):
        if not positional:
            raise InvalidArgs("Укажите id существа.")
        cid = slugify(positional[0])
        catalog_kind, catalog = self._catalog(flags)
        data = catalog.get(cid)
        if data is None:
            raise NotFound(f"Запись '{cid}' не найдена в {catalog_kind}.")
        text = self._format_show(data, catalog_kind)
        return Result.data(
            kind="creature_show",
            payload={"creature": data, "catalog": catalog_kind, "id": cid},
            text=text,
        )

    def _format_show(self, data: dict, catalog_kind: str) -> str:
        cid = data.get("id", "?")
        name = data.get("name") or cid
        lines = [f"{cid} — {name} [{catalog_kind}]"]
        lines.append("─" * max(30, len(lines[0])))

        if catalog_kind == "bestiary":
            pairs = [
                ("HP", str(data.get("hp", "?"))),
                ("КД", data.get("ac", "?")),
                ("Иниц.", f"+{data.get('initiative_mod', 0)}"),
                ("Роль", data.get("type", "enemy")),
                ("Тип", data.get("creature_type") or "—"),
                ("CR", data.get("cr") or "—"),
                ("Размер", data.get("size") or "—"),
                ("Местность", ", ".join(data.get("terrain", [])) or "—"),
                ("Источник", data.get("source") or "—"),
            ]
        else:
            pairs = [
                ("HP", f"{data.get('hp', '?')}/{data.get('max_hp', data.get('hp', '?'))}"),
                ("КД", data.get("ac", "?")),
                ("Иниц.", f"+{data.get('initiative_mod', 0)}"),
                ("Роль", data.get("type", "enemy")),
                ("В Бестиарии", data.get("bestiary_ref") or "— (кастомный)"),
            ]

        lines.append(kv_block(pairs))
        if data.get("tags"):
            lines.append(f"Теги: {', '.join(data['tags'])}")
        if data.get("notes"):
            lines.append(f"Заметки: {data['notes']}")
        if data.get("description"):
            lines.append(f"Описание: {data['description']}")
        skills = data.get("skills") or []
        if skills:
            lines.append("")
            lines.append(self._format_skills(skills))
        return "\n".join(lines)

    def _format_skills(self, skills: list) -> str:
        if not skills:
            return "Навыков нет."
        headers = ["#", "Название", "Действие", "Атака/DC", "Урон", "Тип", "Цель", "Использ."]
        aligns = ["right", "left", "left", "right", "right", "left", "left", "right"]
        rows = []
        for i, s in enumerate(skills, 1):
            atk = ""
            if "attack_bonus" in s:
                atk = f"+{s['attack_bonus']}"
            elif "save_dc" in s:
                save = s.get("save", "")
                atk = f"DC {s['save_dc']}" + (f" {save}" if save else "")
            dmg = s.get("damage", "")
            if dmg and s.get("dmg_type"):
                dmg = f"{dmg} {s['dmg_type']}"
            tg = s.get("target", "")
            if s.get("range"):
                tg = f"{tg} {s['range']}".strip()
            uses = ""
            if "uses" in s:
                uses = str(s["uses"]) + (f" ({s['restore']})" if s.get("restore") else "")
            rows.append([i, s.get("name", "?"), s.get("action", "action"), atk or "—",
                         dmg or "—", s.get("dmg_type", "—"), tg or "—", uses or "—"])
        return table(headers, rows, aligns=aligns, truncate_width=30)

    def cmd_edit(self, positional, flags):
        if not positional:
            raise InvalidArgs("Укажите id существа.")
        cid = slugify(positional[0])
        catalog_kind, catalog = self._catalog(flags)
        if not catalog.exists(cid):
            raise NotFound(f"Запись '{cid}' не найдена в {catalog_kind}.")
        data = catalog.get(cid)
        applied = self._apply_common_fields(data, flags, catalog_kind)
        if not applied:
            raise InvalidArgs("Не указано ни одно поле для изменения.")
        catalog.save(cid, data)
        return Result.data(
            kind="creature_edit",
            payload={"id": cid, "catalog": catalog_kind, "fields": applied},
            text=f"Изменено [{catalog_kind}]: {cid} — поля: {', '.join(applied)}",
        )

    def cmd_remove(self, positional, flags):
        if not positional:
            raise InvalidArgs("Укажите id существа.")
        cid = slugify(positional[0])
        catalog_kind, catalog = self._catalog(flags)
        if not catalog.exists(cid):
            raise NotFound(f"Запись '{cid}' не найдена в {catalog_kind}.")
        if not flag_truthy(flags, "confirm"):
            raise InvalidArgs(f"Удалить '{cid}' из {catalog_kind}? Добавьте --confirm.")
        catalog.delete(cid)
        return Result.text_only(f"Удалено из {catalog_kind}: {cid}")

    # ---------- list (с пагинацией) ----------

    def cmd_list(self, positional, flags):
        catalog_kind, catalog = self._catalog(flags)
        ids = catalog.list_ids()
        total = len(ids)
        if total == 0:
            return Result.text_only(f"В {catalog_kind} пусто.")

        if flag_truthy(flags, "count"):
            return Result.data(
                kind="creature_list_count",
                payload={"catalog": catalog_kind, "total": total},
                text=f"{catalog_kind}: {total}.",
            )

        offset_raw = flag_value(flags, "offset")
        try:
            offset = max(0, int(offset_raw)) if offset_raw is not None else 0
        except (ValueError, TypeError):
            offset = 0

        if flag_truthy(flags, "all"):
            limit = total
        else:
            limit_raw = flag_value(flags, "limit")
            if limit_raw is not None:
                try:
                    limit = int(limit_raw)
                    if limit <= 0:
                        limit = total
                except (ValueError, TypeError):
                    limit = DEFAULT_LIST_LIMIT
            else:
                limit = DEFAULT_LIST_LIMIT

        page_ids = ids[offset:offset + limit]
        items = []
        rows = []
        for i in page_ids:
            d = catalog.get(i) or {}
            if catalog_kind == "bestiary":
                item = {
                    "id": i,
                    "name": d.get("name", i),
                    "hp": d.get("hp", "?"),
                    "ac": d.get("ac", "?"),
                    "cr": d.get("cr", "—"),
                    "creature_type": d.get("creature_type", ""),
                    "size": d.get("size", ""),
                    "tags": d.get("tags", []),
                }
                rows.append([i, item["name"], str(item["hp"]),
                             str(item["ac"]), str(item["cr"])])
            else:
                item = {
                    "id": i,
                    "name": d.get("name", i),
                    "hp": d.get("hp", "?"),
                    "max_hp": d.get("max_hp", d.get("hp", "?")),
                    "ac": d.get("ac", "?"),
                    "bestiary_ref": d.get("bestiary_ref"),
                    "type": d.get("type", "enemy"),
                }
                hp = f"{item['hp']}/{item['max_hp']}"
                rows.append([i, item["name"], hp, str(item["ac"]),
                             item["bestiary_ref"] or "—"])
            items.append(item)

        headers = ["ID", "Имя", "HP", "КД",
                   "CR" if catalog_kind == "bestiary" else "В Бестиарии"]
        text = table(headers, rows, truncate_width=40)

        shown = len(items)
        has_more = offset + shown < total
        if has_more or offset > 0:
            parts = [f"показано {offset + 1}–{offset + shown} из {total}"]
            if has_more:
                parts.append("ещё есть — --limit N / --offset N / --all / find")
            text += "\n\n(" + "; ".join(parts) + ")"

        payload = {
            "catalog": catalog_kind,
            "items": items,
            "ids": page_ids,
            "total": total,
            "offset": offset,
            "shown": shown,
            "has_more": has_more,
        }

        if flag_truthy(flags, "json"):
            return Result.data(
                kind="json",
                payload=payload,
                text=json.dumps(payload, ensure_ascii=False, indent=2),
            )

        return Result.data(kind="creature_list", payload=payload, text=text)

    # ---------- skill ----------

    def cmd_skill(self, positional, flags):
        if len(positional) < 2:
            raise InvalidArgs(
                "Использование: creature skill add|edit|remove|list|reset <id> ..."
            )
        op = positional[0].lower()
        cid = slugify(positional[1])
        rest = positional[2:]
        catalog_kind, catalog = self._catalog(flags)

        if not catalog.exists(cid):
            raise NotFound(f"Запись '{cid}' не найдена в {catalog_kind}.")

        if op == "list":
            data = catalog.get(cid)
            skills = data.get("skills") or []
            return Result.data(
                kind="creature_skill_list",
                payload={"id": cid, "skills": skills},
                text=self._format_skills(skills),
            )
        if op == "add":
            if not rest:
                raise InvalidArgs(
                    'Укажите навык: creature skill add <id> "name=...;damage=..."'
                )
            data = catalog.get(cid)
            skills = list(data.get("skills") or [])
            new_skill = parse_skill(" ".join(rest))
            if any(s.get("name") == new_skill["name"] for s in skills):
                raise InvalidArgs(
                    f"Навык '{new_skill['name']}' уже есть. Используйте skill edit."
                )
            skills.append(new_skill)
            data["skills"] = skills
            catalog.save(cid, data)
            return Result.data(
                kind="creature_skill_add",
                payload={"id": cid, "skill": new_skill},
                text=f"{cid}: добавлен навык '{new_skill['name']}'.",
            )
        if op == "edit":
            if len(rest) < 2:
                raise InvalidArgs(
                    'Использование: creature skill edit <id> "<имя>" "key=value;..."'
                )
            skill_name = rest[0]
            changes = parse_kv(" ".join(rest[1:]))
            data = catalog.get(cid)
            skills = list(data.get("skills") or [])
            target = next((s for s in skills if s.get("name") == skill_name), None)
            if not target:
                raise NotFound(f"Навык '{skill_name}' не найден.")
            for k, v in changes.items():
                if k == "name":
                    raise InvalidArgs("Переименование навыка не поддерживается.")
                if k in ("attack_bonus", "save_dc", "uses"):
                    try:
                        target[k] = int(v)
                    except ValueError:
                        raise InvalidArgs(f"Поле '{k}' должно быть числом.")
                else:
                    target[k] = v
            data["skills"] = skills
            catalog.save(cid, data)
            return Result.data(
                kind="creature_skill_edit",
                payload={"id": cid, "skill_name": skill_name, "changes": changes},
                text=f"{cid}: навык '{skill_name}' изменён.",
            )
        if op == "remove":
            if not rest:
                raise InvalidArgs('Укажите имя навыка: creature skill remove <id> "<имя>"')
            skill_name = " ".join(rest)
            data = catalog.get(cid)
            skills = list(data.get("skills") or [])
            new_skills = [s for s in skills if s.get("name") != skill_name]
            if len(new_skills) == len(skills):
                raise NotFound(f"Навык '{skill_name}' не найден.")
            data["skills"] = new_skills
            catalog.save(cid, data)
            return Result.data(
                kind="creature_skill_remove",
                payload={"id": cid, "skill_name": skill_name, "count": len(new_skills)},
                text=f"{cid}: навык '{skill_name}' удалён.",
            )
        if op == "reset":
            if catalog_kind != "character":
                raise InvalidArgs("reset применим только к character.")
            data = catalog.get_raw(cid) if hasattr(catalog, "get_raw") else catalog.get(cid)
            if "skills" in data:
                del data["skills"]
                catalog.save(cid, data)
            return Result.text_only(
                f"{cid}: навыки сброшены (наследуются из bestiary/{data.get('bestiary_ref')})."
            )
        raise InvalidArgs(f"Неизвестная операция: {op}.")

    # ---------- tag / untag ----------

    def cmd_tag(self, positional, flags):
        if len(positional) < 2:
            raise InvalidArgs("Использование: creature tag <id> <тег>")
        cid = slugify(positional[0])
        tag = " ".join(positional[1:]).strip().lower()
        catalog_kind, catalog = self._catalog(flags)
        if not catalog.exists(cid):
            raise NotFound(f"Запись '{cid}' не найдена.")
        data = catalog.get(cid)
        tags = list(data.get("tags") or [])
        if tag in tags:
            return Result.text_only(f"{cid}: тег '{tag}' уже есть.")
        tags.append(tag)
        data["tags"] = tags
        catalog.save(cid, data)
        return Result.data(
            kind="creature_tag",
            payload={"id": cid, "tag": tag, "tags": tags},
            text=f"{cid}: добавлен тег '{tag}'.",
        )

    def cmd_untag(self, positional, flags):
        if len(positional) < 2:
            raise InvalidArgs("Использование: creature untag <id> <тег>")
        cid = slugify(positional[0])
        tag = " ".join(positional[1:]).strip().lower()
        catalog_kind, catalog = self._catalog(flags)
        if not catalog.exists(cid):
            raise NotFound(f"Запись '{cid}' не найдена.")
        data = catalog.get(cid)
        tags = list(data.get("tags") or [])
        if tag not in tags:
            return Result.text_only(f"{cid}: тега '{tag}' нет.")
        tags.remove(tag)
        data["tags"] = tags
        catalog.save(cid, data)
        return Result.data(
            kind="creature_untag",
            payload={"id": cid, "tag": tag, "tags": tags},
            text=f"{cid}: убран тег '{tag}'.",
        )

    # ---------- link / unlink ----------

    def cmd_link(self, positional, flags):
        if len(positional) < 2:
            raise InvalidArgs("Использование: creature link <character_id> <bestiary_id>")
        cid = slugify(positional[0])
        bid = slugify(positional[1])
        if not self._characters.exists(cid):
            raise NotFound(f"Персонаж '{cid}' не найден.")
        if not self._bestiary.exists(bid):
            raise NotFound(f"Бестиарий '{bid}' не найден.")
        data = self._characters.get_raw(cid)
        data["bestiary_ref"] = bid
        self._characters.save(cid, data)
        return Result.text_only(f"{cid}: bestiary_ref = {bid}")

    def cmd_unlink(self, positional, flags):
        if not positional:
            raise InvalidArgs("Использование: creature unlink <character_id>")
        cid = slugify(positional[0])
        if not self._characters.exists(cid):
            raise NotFound(f"Персонаж '{cid}' не найден.")
        data = self._characters.get_raw(cid)
        data["bestiary_ref"] = None
        self._characters.save(cid, data)
        return Result.text_only(f"{cid}: отвязан от бестиария.")

    # ---------- reroll-hp ----------

    def cmd_reroll_hp(self, positional, flags):
        if not positional:
            raise InvalidArgs("Укажите id персонажа: creature reroll-hp <id>")
        cid = slugify(positional[0])
        if not self._characters.exists(cid):
            raise NotFound(f"Персонаж '{cid}' не найден.")
        raw = self._characters.get_raw(cid)
        ref = raw.get("bestiary_ref")
        if not ref:
            raise InvalidArgs(
                f"Персонаж '{cid}' не привязан к бестиарию (bestiary_ref=None)."
            )
        b = self._bestiary.get(ref)
        if not b:
            raise NotFound(f"Бестиарий '{ref}' не найден.")
        formula = b.get("hp")
        if formula is None:
            raise InvalidArgs(f"У бестиария '{ref}' нет hp.")
        old_hp = raw.get("hp", 0)
        old_max = raw.get("max_hp", old_hp)
        r = evaluate(str(formula), self.ctx.rng)
        new_max = r.total

        if flag_truthy(flags, "keep-ratio") and old_max > 0:
            ratio = old_hp / old_max
            new_hp = max(0, min(new_max, round(new_max * ratio)))
        else:
            new_hp = new_max

        raw["hp"] = new_hp
        raw["max_hp"] = new_max
        self._characters.save(cid, raw)

        return Result.data(
            kind="creature_reroll_hp",
            payload={"id": cid, "bestiary_ref": ref, "formula": formula,
                     "old_hp": old_hp, "old_max_hp": old_max,
                     "hp": new_hp, "max_hp": new_max},
            text=(f"{cid}: HP переброшено из bestiary/{ref} ({r.breakdown}). "
                  f"Было {old_hp}/{old_max} → стало {new_hp}/{new_max}."),
        )
