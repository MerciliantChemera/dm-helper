"""Roster — resolves specs to combatants and adds them to a battle."""

from core.errors import InvalidArgs, NotFound

from .combatant import (
    parse_battle_spec, check_alive, resolve_stats, make_combatant,
)


class Roster:
    def __init__(self, characters, bestiary, players, groups, defaults=None):
        self._characters = characters
        self._bestiary = bestiary
        self._players = players
        self._groups = groups
        self._defaults = defaults or {}

    def _cat_for_source(self, source):
        return {
            "player": self._players,
            "character": self._characters,
            "bestiary": self._bestiary,
        }.get(source)

    def _concrete_source(self, cid: str):
        if self._players is not None and self._players.exists(cid):
            return "player"
        if self._characters is not None and self._characters.exists(cid):
            return "character"
        return None

    def _effective_concrete(self, cid: str, source: str | None):
        if source in ("player", "character"):
            return source
        if source == "bestiary":
            return None
        return self._concrete_source(cid)

    def _check_alive(self, cid: str, source: str | None = None) -> None:
        if source in ("player", "character"):
            cat = self._cat_for_source(source)
            entry = cat.get(cid) if cat is not None else None
            if entry:
                check_alive(source, entry, cid)
            return
        if source == "bestiary":
            return
        for kind, cat in (("player", self._players), ("character", self._characters)):
            if cat is None:
                continue
            entry = cat.get(cid)
            if entry:
                check_alive(kind, entry, cid)
                return

    def _check_multiple(self, cid: str, count: int, source: str | None = None) -> None:
        if count <= 1:
            return
        if source == "bestiary":
            return
        if source in ("player", "character"):
            raise InvalidArgs(
                f"'{cid}' — конкретный {source}, его нельзя добавить {count} раз. "
                f"Допустимо только 1 (для шаблонов из bestiary — можно N*name)."
            )
        src = self._concrete_source(cid)
        if src is not None:
            raise InvalidArgs(
                f"'{cid}' — конкретный {src}, его нельзя добавить {count} раз. "
                f"Допустимо только 1 (для шаблонов из bestiary — можно N*name)."
            )

    def _in_battle(self, battle: dict, cid: str, source: str | None = None) -> bool:
        src = self._effective_concrete(cid, source)
        if src is None:
            return False
        for c in battle.get("combatants", []):
            if c.get("id") == cid and c.get("source") == src:
                return True
        return False

    def _check_not_in_battle(self, battle: dict, cid: str,
                             source: str | None = None) -> None:
        if self._in_battle(battle, cid, source):
            src = self._effective_concrete(cid, source)
            raise InvalidArgs(
                f"'{cid}' уже в бою. Конкретный {src} не может быть в сражении дважды."
            )

    def _is_group(self, name: str, forced: bool) -> bool:
        if forced:
            return True
        return self._groups is not None and self._groups.exists(name)

    def _expand_one(self, spec: str):
        """Returns (entries, is_group, group_name).
        entries: list of (cid, init_override, source)
        """
        name, init, count, forced_group = parse_battle_spec(spec)

        if self._is_group(name, forced_group):
            if self._groups is None or not self._groups.exists(name):
                raise NotFound(f"Группа '{name}' не найдена.")
            group_data = self._groups.get(name)
            members = group_data.get("members", [])
            sources = group_data.get("sources") or {}
            entries = []
            for _ in range(count):
                for m in members:
                    ref = m.get("ref")
                    mcount = int(m.get("count", 1))
                    msource = sources.get(ref)
                    for _ in range(mcount):
                        self._check_alive(ref, msource)
                        entries.append((ref, None, msource))
            return entries, True, name

        self._check_alive(name)
        self._check_multiple(name, count)
        return [(name, init, None) for _ in range(count)], False, None

    def _tag_group(self, c: dict, group_name: str | None) -> None:
        if not group_name:
            return
        groups = c.setdefault("groups", [])
        if group_name not in groups:
            groups.append(group_name)

    def add_spec(self, battle: dict, spec: str, flags: dict, rng, *,
                 explicit_init: int | None = None):
        """Add everything spec refers to into battle.

        Returns (added_pairs, group_name, skipped):
          added_pairs — list of (combatant, meta)
          group_name  — group id if spec was a group, else None
          skipped     — list of (cid, source) for concrete already in battle (group only)
        """
        entries, is_group, group_name = self._expand_one(spec)

        added = []
        skipped = []

        for cid, init_override, source in entries:
            if is_group:
                # group: skip concrete already in battle; add bestiary always
                if self._effective_concrete(cid, source) and self._in_battle(battle, cid, source):
                    skipped.append((cid, source or self._effective_concrete(cid, source)))
                    continue
                stats = resolve_stats(
                    self._characters, self._bestiary, self._players, cid,
                    flags, defaults=self._defaults, source_override=source,
                )
                init_mod = stats["data"].get("initiative_mod", 0) or 0
                c, meta = make_combatant(battle, cid, stats, None, init_mod, rng)
                self._tag_group(c, group_name)
                added.append((c, meta))
                continue

            # direct token: concrete already in battle is an error
            self._check_not_in_battle(battle, cid, source)
            init_use = init_override if init_override is not None else explicit_init
            stats = resolve_stats(
                self._characters, self._bestiary, self._players, cid,
                flags, defaults=self._defaults, source_override=source,
            )
            init_mod = stats["data"].get("initiative_mod", 0) or 0
            c, meta = make_combatant(battle, cid, stats, init_use, init_mod, rng)
            added.append((c, meta))

        return added, group_name, skipped
