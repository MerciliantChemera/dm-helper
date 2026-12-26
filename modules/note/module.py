"""NoteModule — DM facts and pinned reminders.

Storage: data/facts.json (path from settings.file("facts")).

Commands:
    add <subject> "<text>" [--title "..."] [--pin] [--tag "a,b"]
    list [<subject>] [--pinned]
    show <id>
    pin <id> / unpin <id>
    edit <id> "<new text>" [--title "..."] [--tag "a,b"]
    remove <id>
    find "<query>"
    pins [--subject <id>] [--flat]

Alias "pins" → "note pins" (from settings.aliases).
"""

from core.module import Module
from core.result import Result
from core.errors import InvalidArgs, NotFound
from core.flags import flag_value, flag_truthy
from core.render import table, section

from .facts import FactsRepository


class NoteModule(Module):
    name = "note"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.repo = FactsRepository(ctx.storage, ctx.settings.file("facts"))

    # ---------- helpers ----------

    def _parse_tags(self, flags):
        raw = flag_value(flags, "tag")
        if raw is None:
            return None
        return [t.strip() for t in str(raw).split(",") if t.strip()]

    def _format_list(self, facts: list) -> str:
        headers = ["ID", "Кому", "Заголовок", "Текст", "📌"]
        rows = []
        for f in facts:
            rows.append([
                f["id"],
                f.get("subject", ""),
                f.get("title") or "—",
                f.get("text", ""),
                "📌" if f.get("pinned") else "",
            ])
        return table(headers, rows)

    def _format_pins(self, facts: list, flat: bool = False) -> str:
        title = "Доска закреплённых заметок"
        if flat:
            rows = [[f["id"], f.get("subject", ""),
                     f.get("title") or "—", f.get("text", "")] for f in facts]
            body = table(["ID", "Кому", "Заголовок", "Текст"], rows)
            return section(title, body)

        groups = {}
        for f in facts:
            groups.setdefault(f.get("subject", ""), []).append(f)

        lines = [title, "═" * max(20, len(title)), ""]
        for subj in sorted(groups.keys()):
            lines.append(f"  {subj}")
            for f in groups[subj]:
                ttl = f.get("title") or ""
                head = f"[{f['id']}]" + (f" {ttl}" if ttl else "")
                lines.append(f"    {head} — {f.get('text', '')}")
            lines.append("")
        return "\n".join(lines).rstrip()

    # ---------- commands ----------

    def cmd_add(self, positional, flags):
        if len(positional) < 2:
            raise InvalidArgs('Использование: note add <subject> "<текст>"')
        subject = positional[0]
        text = " ".join(positional[1:])
        title = flag_value(flags, "title", default="") or ""
        pinned = flag_truthy(flags, "pin")
        tags = self._parse_tags(flags) or []

        fact = self.repo.add(subject=subject, text=text, title=title,
                             pinned=pinned, tags=tags)
        status = "закреплено" if fact["pinned"] else "добавлено"
        line = f"Заметка {status}: [{fact['id']}] {fact['subject']}"
        if fact["title"]:
            line += f" — {fact['title']}"
        return Result.data(
            kind="note_add",
            payload={"fact": fact},
            text=line + f"\n  {fact['text']}",
        )

    def cmd_list(self, positional, flags):
        subject = positional[0] if positional else None
        pinned_only = flag_truthy(flags, "pinned")
        facts = self.repo.list(subject=subject, pinned_only=pinned_only)
        if not facts:
            return Result.text_only("Заметок нет.")
        return Result.data(
            kind="note_list",
            payload={"facts": facts},
            text=self._format_list(facts),
        )

    def cmd_show(self, positional, flags):
        if not positional:
            raise InvalidArgs("Укажите id заметки.")
        f = self.repo.get(positional[0])
        if not f:
            raise NotFound(f"Заметка '{positional[0]}' не найдена.")
        head = f"[{f['id']}] {f.get('subject', '')}"
        if f.get("title"):
            head += f" — {f['title']}"
        lines = [head, "", f.get("text", "")]
        if f.get("tags"):
            lines += ["", "Теги: " + ", ".join(f["tags"])]
        if f.get("pinned"):
            lines += ["", "📌 закреплено"]
        return Result.data(kind="note_show", payload={"fact": f},
                           text="\n".join(lines))

    def cmd_pin(self, positional, flags):
        if not positional:
            raise InvalidArgs("Укажите id заметки.")
        f = self.repo.pin(positional[0])
        if not f:
            raise NotFound(f"Заметка '{positional[0]}' не найдена.")
        head = f"[{f['id']}] {f.get('subject', '')}"
        if f.get("title"):
            head += f" — {f['title']}"
        return Result.data(kind="note_pin", payload={"fact": f},
                           text=f"Закреплено: {head}")

    def cmd_unpin(self, positional, flags):
        if not positional:
            raise InvalidArgs("Укажите id заметки.")
        f = self.repo.unpin(positional[0])
        if not f:
            raise NotFound(f"Заметка '{positional[0]}' не найдена.")
        return Result.data(kind="note_unpin", payload={"fact": f},
                           text=f"Откреплено: [{f['id']}]")

    def cmd_edit(self, positional, flags):
        if len(positional) < 2:
            raise InvalidArgs('Использование: note edit <id> "<новый текст>"')
        fid = positional[0]
        text = " ".join(positional[1:])
        title = flag_value(flags, "title")
        tags = self._parse_tags(flags)
        f = self.repo.update(fid, text=text, title=title, tags=tags)
        if not f:
            raise NotFound(f"Заметка '{fid}' не найдена.")
        return Result.data(kind="note_edit", payload={"fact": f},
                           text=f"Изменено: [{f['id']}]")

    def cmd_remove(self, positional, flags):
        if not positional:
            raise InvalidArgs("Укажите id заметки.")
        ok = self.repo.remove(positional[0])
        if not ok:
            raise NotFound(f"Заметка '{positional[0]}' не найдена.")
        return Result.text_only(f"Удалено: {positional[0]}")

    def cmd_find(self, positional, flags):
        if not positional:
            raise InvalidArgs('Укажите запрос: note find "<query>"')
        q = " ".join(positional)
        facts = self.repo.find(q)
        if not facts:
            return Result.text_only(f"По запросу '{q}' ничего не найдено.")
        return Result.data(
            kind="note_find",
            payload={"facts": facts, "query": q},
            text=self._format_list(facts),
        )

    def cmd_pins(self, positional, flags):
        subject = flag_value(flags, "subject")
        flat = flag_truthy(flags, "flat")
        facts = self.repo.list(subject=subject, pinned_only=True)
        if not facts:
            return Result.text_only("Закреплённых заметок нет.")
        return Result.data(
            kind="note_pins",
            payload={"facts": facts},
            text=self._format_pins(facts, flat=flat),
        )
