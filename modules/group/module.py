"""GroupModule — named groups of creatures (enemy packs, party groups).

Storage: data/groups/<id>.json.

Group shape:
    {
      "id": "goblin_pack",
      "name": "Гоблины-разведчики",
      "description": "",
      "members": [{"ref": "goblin", "count": 5}],
      "sources": {"goblin": "bestiary"}
    }

`sources` maps ref -> 'bestiary' | 'character' | 'player'. On create/add the
source is detected from catalogs (bestiary preferred on ambiguity; explicit
'source:ref' syntax overrides).

Commands:
    create <id> [refs...] [--name "..."] [--desc "..."] [--force]
    add <id> <ref> [--count N]
    remove <id> <ref> [--count N]
    delete <id> --confirm
    duplicate <id> <new_id>
    list
    show <id>
"""

from core.module import Module
from core.result import Result
from core.errors import InvalidArgs, NotFound
from core.flags import flag_value, flag_truthy
from core.util import slugify
from core.render import table

from .catalog import GroupsCatalog


def _parse_ref(spec: str):
    """Parse 'N*ref' or 'ref*N' or 'ref' → (ref, count, explicit_source)."""
    spec = spec.strip()
    if "*" in spec:
        a, b = spec.split("*", 1)
        a, b = a.strip(), b.strip()
        if a.isdigit():
            count = int(a); ref = b
        elif b.isdigit():
            ref = a; count = int(b)
        else:
            raise InvalidArgs(f"Некорректная ссылка '{spec}'. Формат: 'ref' или 'N*ref'.")
        if count < 1:
            raise InvalidArgs(f"Количество должно быть ≥ 1: '{spec}'.")
    else:
        ref = spec
        count = 1

    source = None
    if ":" in ref:
        head, tail = ref.split(":", 1)
        if head.lower() in ("bestiary", "character", "player"):
            source = head.lower()
            ref = tail
    if not ref:
        raise InvalidArgs(f"Пустая ссылка в '{spec}'.")
    return ref, count, source


def _parse_ref_source(s: str):
    """Parse optional 'source:ref' → (ref, source)."""
    s = s.strip()
    if ":" in s:
        head, tail = s.split(":", 1)
        if head.lower() in ("bestiary", "character", "player"):
            return tail, head.lower()
    return s, None


class GroupModule(Module):
    name = "group"

    def __init__(self, ctx):
        super().__init__(ctx)
        self._catalog = None
        self._players = None
        self._characters = None
        self._bestiary = None

    def init(self):
        groups_s = self.ctx.storage.catalog("groups")
        self._catalog = GroupsCatalog(groups_s)
        self.ctx.services.provide("catalog.groups", self._catalog)

    def start(self):
        self._players = self.ctx.services.optional("catalog.players")
        self._characters = self.ctx.services.optional("catalog.characters")
        self._bestiary = self.ctx.services.optional("catalog.bestiary")

    def _cat_for_source(self, source):
        return {
            "player": self._players,
            "character": self._characters,
            "bestiary": self._bestiary,
        }.get(source)

    def _resolve_source(self, ref: str, explicit: str | None):
        if explicit:
            cat = self._cat_for_source(explicit)
            if cat is not None and not cat.exists(ref):
                raise NotFound(f"{explicit} '{ref}' не найден.")
            return explicit
        avail = []
        if self._bestiary is not None and self._bestiary.exists(ref):
            avail.append("bestiary")
        if self._characters is not None and self._characters.exists(ref):
            avail.append("character")
        if self._players is not None and self._players.exists(ref):
            avail.append("player")
        if not avail:
            return None
        if "bestiary" in avail:
            return "bestiary"
        if "character" in avail:
            return "character"
        return "player"

    def _merge_member(self, members: list, sources: dict, ref: str,
                      count: int, source: str | None):
        for m in members:
            if m.get("ref") == ref:
                existing_source = sources.get(ref)
                if existing_source and source and existing_source != source:
                    raise InvalidArgs(
                        f"'{ref}' уже в группе с источником {existing_source}; "
                        f"укажите {source}:{ref} для другого источника."
                    )
                if source and not existing_source:
                    sources[ref] = source
                m["count"] = int(m.get("count", 1)) + count
                return
        members.append({"ref": ref, "count": count})
        if source:
            sources[ref] = source

    def _remove_member(self, members: list, sources: dict, ref: str,
                       count: int, source: str | None = None) -> int:
        for i, m in enumerate(members):
            if m.get("ref") != ref:
                continue
            if source and sources.get(ref) != source:
                continue
            cur = int(m.get("count", 1))
            removed = min(cur, count)
            cur -= removed
            if cur <= 0:
                members.pop(i)
                sources.pop(ref, None)
            else:
                m["count"] = cur
            return removed
        return 0

    def _total_count(self, group: dict) -> int:
        return sum(int(m.get("count", 1)) for m in group.get("members", []))

    # ---------- actions ----------

    def cmd_create(self, positional, flags):
        if not positional:
            raise InvalidArgs("Укажите id группы. Пример: group create goblin_pack 5*goblin")
        gid = slugify(positional[0])
        ref_specs = positional[1:]

        if self._catalog.exists(gid) and not flag_truthy(flags, "force"):
            raise InvalidArgs(
                f"Группа '{gid}' уже существует. Используйте --force или group delete."
            )

        members = []
        sources = {}
        for spec in ref_specs:
            ref, count, explicit_source = _parse_ref(spec)
            source = self._resolve_source(ref, explicit_source)
            self._merge_member(members, sources, ref, count, source)

        data = {
            "id": gid,
            "name": flag_value(flags, "name") or gid,
            "description": flag_value(flags, "desc") or "",
            "members": members,
            "sources": sources,
        }
        self._catalog.save(gid, data)

        return Result.data(
            kind="group_create",
            payload={"group": data},
            text=(f"Создана группа '{gid}' ({self._total_count(data)} участников). "
                  f"Имя: {data['name']}."),
        )

    def cmd_add(self, positional, flags):
        if len(positional) < 2:
            raise InvalidArgs("Использование: group add <id> <ref> [--count N]")
        gid = slugify(positional[0])
        if not self._catalog.exists(gid):
            raise NotFound(f"Группа '{gid}' не найдена.")

        ref, count, explicit_source = _parse_ref(positional[1])
        explicit_count = flag_value(flags, "count")
        if explicit_count is not None:
            try:
                count = int(explicit_count)
            except (ValueError, TypeError):
                raise InvalidArgs(f"--count: ожидается число, получено {explicit_count!r}")
            if count < 1:
                raise InvalidArgs("--count должно быть ≥ 1.")

        source = self._resolve_source(ref, explicit_source)

        data = self._catalog.get(gid)
        data.setdefault("members", [])
        data.setdefault("sources", {})
        self._merge_member(data["members"], data["sources"], ref, count, source)
        self._catalog.save(gid, data)

        return Result.data(
            kind="group_add",
            payload={"group": data, "ref": ref, "count": count},
            text=f"{gid}: добавлено {count}× {ref} (всего: {self._total_count(data)}).",
        )

    def cmd_remove(self, positional, flags):
        if len(positional) < 2:
            raise InvalidArgs("Использование: group remove <id> <ref> [--count N]")
        gid = slugify(positional[0])
        if not self._catalog.exists(gid):
            raise NotFound(f"Группа '{gid}' не найдена.")

        ref, source = _parse_ref_source(positional[1])
        count_raw = flag_value(flags, "count")
        if count_raw is None:
            count = None
        else:
            try:
                count = int(count_raw)
            except (ValueError, TypeError):
                raise InvalidArgs(f"--count: ожидается число, получено {count_raw!r}")
            if count < 1:
                raise InvalidArgs("--count должно быть ≥ 1.")

        data = self._catalog.get(gid)
        data.setdefault("sources", {})
        members = data.get("members", [])
        sources = data.get("sources", {})

        if count is None:
            for m in members:
                if m.get("ref") == ref and (source is None or sources.get(ref) == source):
                    count = int(m.get("count", 1))
                    break
            else:
                raise NotFound(f"В группе '{gid}' нет участника '{ref}'.")

        removed = self._remove_member(members, sources, ref, count, source)
        if removed == 0:
            raise NotFound(f"В группе '{gid}' нет участника '{ref}'.")
        self._catalog.save(gid, data)

        return Result.data(
            kind="group_remove",
            payload={"group": data, "ref": ref, "removed": removed},
            text=f"{gid}: убрано {removed}× {ref} (осталось: {self._total_count(data)}).",
        )

    def cmd_delete(self, positional, flags):
        if not positional:
            raise InvalidArgs("Укажите id группы.")
        gid = slugify(positional[0])
        if not self._catalog.exists(gid):
            raise NotFound(f"Группа '{gid}' не найдена.")
        if not flag_truthy(flags, "confirm"):
            raise InvalidArgs(f"Удалить группу '{gid}'? Добавьте --confirm.")
        self._catalog.delete(gid)
        return Result.text_only(f"Удалено: группа '{gid}'.")

    def cmd_duplicate(self, positional, flags):
        if len(positional) < 2:
            raise InvalidArgs("Использование: group duplicate <id> <new_id>")
        gid = slugify(positional[0])
        new_gid = slugify(positional[1])
        if not self._catalog.exists(gid):
            raise NotFound(f"Группа '{gid}' не найдена.")
        if self._catalog.exists(new_gid) and not flag_truthy(flags, "force"):
            raise InvalidArgs(f"Группа '{new_gid}' уже существует. Используйте --force.")
        data = dict(self._catalog.get(gid))
        data["id"] = new_gid
        data["name"] = flag_value(flags, "name") or data.get("name", new_gid)
        data["members"] = [dict(m) for m in data.get("members", [])]
        data["sources"] = dict(data.get("sources", {}))
        self._catalog.save(new_gid, data)
        return Result.text_only(f"Скопировано: '{gid}' → '{new_gid}'.")

    def cmd_list(self, positional, flags):
        ids = self._catalog.list_ids()
        if not ids:
            return Result.text_only("Групп нет.")
        headers = ["ID", "Имя", "Участников", "Описание"]
        rows = []
        for gid in ids:
            g = self._catalog.get(gid) or {}
            rows.append([gid, g.get("name", gid),
                         self._total_count(g), g.get("description", "—")])
        return Result.data(
            kind="group_list",
            payload={"groups": [self._catalog.get(i) for i in ids]},
            text=table(headers, rows),
        )

    def cmd_show(self, positional, flags):
        if not positional:
            raise InvalidArgs("Укажите id группы.")
        gid = slugify(positional[0])
        data = self._catalog.get(gid)
        if data is None:
            raise NotFound(f"Группа '{gid}' не найдена.")

        lines = [f"{gid} — {data.get('name', gid)}"]
        lines.append("─" * max(30, len(lines[0])))
        if data.get("description"):
            lines.append(f"Описание: {data['description']}")
        members = data.get("members", [])
        sources = data.get("sources", {})
        if not members:
            lines.append("Участников нет.")
        else:
            lines.append("")
            lines.append("Участники:")
            for m in members:
                ref = m.get("ref")
                src = sources.get(ref)
                suffix = f" ({src})" if src else ""
                lines.append(f"  {m.get('count', 1)}× {ref}{suffix}")
            lines.append("")
            lines.append(f"Всего: {self._total_count(data)}")

        return Result.data(kind="group_show", payload={"group": data},
                           text="\n".join(lines))
