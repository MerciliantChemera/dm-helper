# DM Helper — README

Console/web assistant for running D&D sessions. Python 3.12+ (PEP 701 f-strings), stdlib core; web UI uses Flask. All commands go through `App.execute(text) -> Result`.

---

## Entry points

### `main.py`
CLI/REPL entry point. No CLI flags of its own — everything is a command.
- `run_cli() -> int` — load `settings.json`, `bootstrap`, run REPL or one-shot from `sys.argv`.
- `_is_android() -> bool` — platform check.
- `main() -> int` — dispatch to Kivy (`android_ui.run_app`) on Android, else `run_cli()`.
- REPL: prints `res.text` for `ok` results; for failures prints `Ошибка: <message>` and optional `Подсказка: <hint>`.

### `web_server.py` (Flask)
LAN web UI over the same `App`.
- `ServerState(app, token, data_root)` — holds `App`, optional access token, `data/` path, threading lock.
- `create_app(state) -> Flask` — routes:
  - `GET /` — single-page HTML (inline, no external assets).
  - `GET /api/health` — `{ok, modules: [...]}`.
  - `POST /api/exec` — body `{command, token?}` → serialized `Result`.
  - `GET /api/download` — zip of `data/`.
  - `POST /api/upload` — import zip into `data/`.
- `_local_ip() -> str` — best-effort LAN IPv4.
- `build_dm_app(settings_path) -> (App, Settings)`.
- `main()` — argparse: `--host`, `--port` (8080), `--settings`, `--token`, `--debug`. Prints Local/LAN URLs.

**Serialization of `Result` for `/api/exec` (B2).**
`Dispatcher.run()` → `Result` dataclass. In `exec_command()` the handler builds
a plain dict and calls Flask's `jsonify(...)`:

```python
return jsonify({
    "ok": result.ok,
    "kind": result.kind,
    "text": result.text,
    "payload": result.payload,
    "error": result.error,
})
```

`jsonify` uses `app.json` (Flask's default `JSONEncoder`), which serializes
`dict`, `list`, `str`, `int`, `float`, `bool`, `None` natively. `payload` is
passed through as-is: dicts and lists of dicts/scalars survive; any
**`dataclass` object in `payload` would raise `TypeError`** unless a custom
encoder is registered. In practice all current modules put plain dicts in
`payload` (never `RollResult`/`ArgSpec`/etc.), so this works. If a module
ever puts a dataclass in `payload`, either convert with
`dataclasses.asdict(...)` in the module or register a custom JSON encoder
on the Flask app (`app.json_provider_class`) in `create_app`.

**Concurrency rule (E14).** CLI (`main.py`) and `web_server.py` are not
designed to run against the same `data/` at the same time. `ServerState`
guards only in-process threads (`state.lock` around `app.execute`); there is
no cross-process lock. **Run either CLI or web server, not both.** If needed
later, a minimal cross-process lock is `fcntl.flock` on a file such as
`data/.lock` acquired around every mutating command in `App.execute` (or
around `state.lock` in `web_server` and around each REPL command in `main`).

---

## `core/`

### `core/__init__.py`
`__version__ = "0.1.0"`.

### `core/errors.py`
- `DmError(Exception)` — base; `message`, `hint`, `code`; `(message, *, hint=None, code=None)`.
- Subclasses with fixed `code`: `UnknownModule`, `UnknownAction`, `InvalidArgs`, `NotFound`, `StorageError`, `ExpressionError`, `SettingsError`.
- `MissingService(Exception)` — bootstrap wiring bug (not user error; does not inherit `DmError`).

### `core/result.py`
- `Result(ok, kind, text, payload, error)` — dataclass, module↔UI contract.
  - `text_only(text, kind="text") -> Result`.
  - `data(kind, payload, text="") -> Result`.
  - `fail(code, message, hint=None, kind="error", text="") -> Result`.
  - `from_error(e, kind="error") -> Result`.

**`Result.kind` values (A1).** Values produced by the current code (per
creation sites across `core/` and `modules/`):

| `kind` | Source | `payload` | Web render |
|---|---|---|---|
| `text` | `Result.text_only` | `{}` | plain text line |
| `error` | `Result.fail` / `from_error` | `{}`; `error={code,message,hint}` | `Ошибка: …` + optional `Подсказка: …` |
| `help_module` | dispatcher `_handle_help` | `{module}` | plain text (`text`) |
| `help_action` | dispatcher `_handle_help` | `{module, action}` | plain text |
| `help_subaction` | dispatcher `_handle_help` | `{module, action, subaction}` | plain text |
| `help_global` | dispatcher `_global_help` | `{core_commands, modules, aliases}` | plain text |
| `version` | dispatcher `_cmd_version` | `{core, modules}` | plain text |
| `test` | dispatcher `_cmd_test` | runner summary dict | plain text |
| `json` | `creature.cmd_list --json` | arbitrary JSON payload as dict | plain text (pretty JSON) |
| `battle_status` | `battle.cmd_status` / `cmd_start` | status payload | plain text |
| `battle_add` | `battle.cmd_add` (non-group) | `{battle_id, combatants, added, combatant?, source?, skipped}` | plain text |
| `battle_add_group` | `battle.cmd_add` (group) | `{battle_id, combatants, added, skipped, group}` | plain text |
| `battle_edit` | `battle.cmd_edit` | `{battle_id, combatants, count, updated, combatant?, rolls?}` | plain text |
| `battle_remove` | `battle.cmd_remove` | `{id, name}` | plain text |
| `battle_defeat` | `battle.cmd_defeat` | `{id, name}` | plain text |
| `battle_damage` | `battle.cmd_damage` | `{id, name, damage, type, absorbed_by_temp, hp, max_hp, defeated}` | plain text |
| `battle_heal` | `battle.cmd_heal` | `{id, name, heal, hp, max_hp}` | plain text |
| `battle_temp` | `battle.cmd_temp` (deprecated) | `{id, name, temp_hp}` | plain text |
| `battle_hp` | `battle.cmd_hp` (deprecated) | `{id, name, hp, max_hp, temp_hp}` | plain text |
| `battle_next` | `battle.cmd_next` | `{round, turn:{id,name,hp,max_hp}}` | plain text |
| `battle_turn` | `battle.cmd_turn` | `{round, turn:{id,name}}` | plain text |
| `battle_init` | `battle.cmd_init` (deprecated) | `{id, name, init, roll?}` | plain text |
| `battle_condition` | `battle.cmd_condition` | `{id, op, condition}` | plain text |
| `battle_end` | `battle.cmd_end` | `{battle_id, survivors, defeated, synced}` | plain text |
| `creature_add` | `creature.cmd_add` | `{creature, catalog, id}` | plain text |
| `creature_show` | `creature.cmd_show` | `{creature, catalog, id}` | plain text |
| `creature_edit` | `creature.cmd_edit` | `{id, catalog, fields}` | plain text |
| `creature_list` | `creature.cmd_list` | `{catalog, items, ids, total, offset, shown, has_more}` | plain text (console table) |
| `creature_list_count` | `creature.cmd_list --count` | `{catalog, total}` | plain text |
| `creature_skill_add` | `creature.cmd_skill add` | `{id, skill}` | plain text |
| `creature_skill_list` | `creature.cmd_skill list` | `{id, skills}` | plain text |
| `creature_skill_edit` | `creature.cmd_skill edit` | `{id, skill_name, changes}` | plain text |
| `creature_skill_remove` | `creature.cmd_skill remove` | `{id, skill_name, count}` | plain text |
| `creature_tag` | `creature.cmd_tag` | `{id, tag, tags}` | plain text |
| `creature_untag` | `creature.cmd_untag` | `{id, tag, tags}` | plain text |
| `creature_reroll_hp` | `creature.cmd_reroll_hp` | `{id, bestiary_ref, formula, old_hp, old_max_hp, hp, max_hp}` | plain text |
| `dice_roll` | `dice.cmd_roll` | `{expression, total, breakdown, parts, modifier, seed}` | plain text |
| `dice_check` | `dice.cmd_check` | `{dc, roll, success, critical_success, critical_fail, seed}` | plain text |
| `dice_save` | `dice.cmd_save` | same as check | plain text |
| `dice_table_list` | `dice.cmd_table` (no args) | `{tables}` | plain text |
| `dice_table` | `dice.cmd_table <name>` | `{table, result, pick, seed}` | plain text |
| `group_create` | `group.cmd_create` | `{group}` | plain text |
| `group_add` | `group.cmd_add` | `{group, ref, count}` | plain text |
| `group_remove` | `group.cmd_remove` | `{group, ref, removed}` | plain text |
| `group_list` | `group.cmd_list` | `{groups}` | plain text (console table) |
| `group_show` | `group.cmd_show` | `{group}` | plain text |
| `note_add` | `note.cmd_add` | `{fact}` | plain text |
| `note_list` | `note.cmd_list` | `{facts}` | plain text (console table) |
| `note_show` | `note.cmd_show` | `{fact}` | plain text |
| `note_pin` | `note.cmd_pin` | `{fact}` | plain text |
| `note_unpin` | `note.cmd_unpin` | `{fact}` | plain text |
| `note_edit` | `note.cmd_edit` | `{fact}` | plain text |
| `note_find` | `note.cmd_find` | `{facts, query}` | plain text |
| `note_pins` | `note.cmd_pins` | `{facts}` | plain text |

**Web rendering (A1).** The current `web_server.py` HTML does **not** have
per-`kind` renderers — it always appends `res.text` (and, for failures,
`Ошибка: …` / `Подсказка: …`). A table-aware renderer (per-`kind` map using
`payload.items`, `payload.groups`, `payload.facts`, `payload.combatants`,
etc.) was proposed earlier but **is not in the current code**. To add it:
extend the inline JS with a `TABLE_RENDERERS` map keyed by `kind`
(`creature_list`, `group_list`, `note_list`, `note_pins`, `note_find`,
`battle_status`) that draws an HTML table from the payload; fall back to
`res.text` otherwise. No server-side changes are required — `payload` is
already sent.

### `core/util.py`
- `slugify(s: str) -> str` — safe file/id slug (lowercase, spaces→`_`, Cyrillic preserved).

### `core/rng.py`
- `RNG(seed=None)` — `randint(a, b)`, `choice(seq)`, `reseed(seed=None)`. Raw primitives only.

### `core/expression.py`
Dice expression parser/evaluator (recursive descent): `NdM`, `khN`/`klN`, `adv`/`dis` (any die), `rerollN` (one-shot), `+ - * /`, parentheses, unary minus.
- `RollResult(total, expression, breakdown, parts, seed)` — dataclass.
- `evaluate(expression: str, rng: RNG) -> RollResult` — raises `ExpressionError` on invalid input.

### `core/storage.py`
- `Storage` ABC — `read`, `write`, `exists`, `list`, `delete`, `ensure_dir`, `catalog`.
- `FsStorage(root, settings=None)` — filesystem implementation. `catalog(name)` resolves via `Settings`.
- `ScopedStorage(base, prefix)` — view rooted at a catalog path. `read(stem)`, `write(stem, text)`, `exists(stem)`, `delete(stem)`, `list(pattern="*.json") -> [stem...]`, `read_json(stem)`, `write_json(stem, data)`, `ensure_dir()`.

### `core/settings.py`
- `Settings(data, base_dir)` — fields `root`, `base_dir`.
  - `load(path) -> Settings` — parse `settings.json`; raises `SettingsError` if missing/invalid.
  - `catalog(name) -> str` — logical name → relative path (fallback to name).
  - `aliases() -> dict[str, {tokens, default_action}]` — normalized alias map (string/list/dict; strings parsed with `shlex`).
  - `engine(key, default=None)`.
  - `lang() -> str` (default `"ru"`).
  - `file(name) -> str`.

### `core/services.py`
- `ServiceRegistry` — `provide(name, impl)` (raises `RuntimeError` on duplicate), `require(name)` (raises `MissingService`), `optional(name, default=None)`, `has(name)`, `names() -> list[str]`.

### `core/events.py`
- `EventBus(on_error=None)` — `subscribe(event, handler)`, `emit(event, payload)` (exceptions → `on_error`), `subscribers(event) -> list`.

**EventBus usage (B4).** Across the whole project there are **no
`subscribe(...)` calls and no `emit(...)` calls** — the bus is constructed in
`bootstrap()` (with `on_error=_log_event_error`), passed to `EngineContext`,
and never used. Options: (a) remove `EventBus`/`EngineContext.events` until
needed (minimal cleanup — delete `core/events.py`, drop the `events` field
from `EngineContext`, `bootstrap`, and `_log_event_error`), or (b) keep it as
a placeholder and document intended events (e.g. `battle.ended` emitted by
`BattleModule.cmd_end`, `creature.saved` by `CreatureModule.cmd_add`; future
subscribers: note/log hooks). Currently the placeholder is undocumented —
fix by describing here.

### `core/translation.py`
- `Translation(strings_by_lang, lang="ru", fallback_lang="en", parent=None)`.
  - `empty(lang, fallback_lang)`.
  - `from_dir(lang_dir, lang, fallback_lang, parent)` — loads `lang/*.json`.
  - `t(key, **fmt) -> str` — lookup: `lang` → `fallback_lang` → `parent` → key.
  - `raw(key)` — original value or `None`.
  - `has(key) -> bool`.

### `core/render.py`
- `table(headers, rows, aligns=None, truncate_width=None) -> str`.
- `kv_block(pairs, key_width=None) -> str`.
- `section(title, body) -> str`.
- `hp_bar(current, maximum, width=12) -> str`.

### `core/help.py`
- Dataclasses: `ArgSpec`, `SubActionSpec`, `ActionSpec`, `ModuleSpec`.
- `build_spec_from_dict(module_name, data, translation) -> ModuleSpec`.
- `load_spec(help_path, module_name, translation) -> ModuleSpec | None`.
- `render_module_spec(spec, t) -> str`.
- `render_action_spec(spec, module, t) -> str`.
- `render_subaction_spec(sub, module, action, t) -> str`.

### `core/flags.py`
Typed flag parser; types come from `help.json` schema (`bool`, `int`, `str`, `expr`, `list`). Dashes kept as-is. Supports `--key value`, `--key=value`, `--key` (bool), `--` (end of flags); negative numbers are positional; unknown flags error.
- `parse_flags(tokens: list[str], schema: dict | None = None) -> (positional, flags)`.
- `flag_value(flags, key, default=None)`.
- `flag_truthy(flags, key, default=False) -> bool`.
- `flag_list(flags, key) -> list`.

### `core/module.py`
- `Module(ctx)` — base class. Attributes: `name`, `__version__`.
  - `init()` — register services.
  - `start()` — request services, subscribe to events.
  - `get_spec() -> ModuleSpec` — from own `help.json` + `lang/`.
  - `get_schema() -> dict` — flag name → type (cached).
  - `t(key, **fmt) -> str` — module translation with core fallback.
  - `dispatch(tokens) -> Result` — parse flags via schema; first positional = action → `cmd_<action>` (dashes → underscores).

### `core/dispatch.py`
- `Dispatcher(ctx, settings, modules)`.
  - `run(line_or_tokens) -> Result` — string parsed with `shlex.split`; `DmError` → `Result.from_error`.
  - `_run_tokens(tokens)` — routing: `help`/`?`, core commands (`version`, `test`, `seed`), alias expansion, module dispatch.
  - `_expand_alias(name, rest)` — alias with continuation → `tokens + rest`; else `default_action + rest`.
  - `_handle_help(path)` — `help`, `<module>`, `<module> <action>`, `<module> <action> <subaction>`.
  - `_global_help()`, `_cmd_version()`, `_cmd_seed(args)`, `_cmd_test(args)`.

### `core/context.py`
- `EngineContext(rng, storage, settings, services, events, translation)`.
  - `reseed(seed)`.

---

## `app/`

### `app/facade.py`
- `App(dispatcher, ctx, modules)` — `execute(line_or_tokens) -> Result`, `execute_tokens(tokens)`, `help(module=None)`, `list_modules() -> [{name, summary, version}]`.
- `bootstrap(settings, modules_root=None) -> App` — auto-discover modules (folders with `module.py`), instantiate, `init()` → `start()`, build `Dispatcher`, register aliases.
- Helpers: `_find_modules_root`, `_discover_modules(modules_root) -> [(name, folder)]`, `_load_module_class(name, folder)` (validates single subclass, `name == folder`, `help.json` exists), `_load_version(name)`, `_log_event_error(event, handler, exc)`.

**Bootstrap order (B3).** `_discover_modules` returns folders sorted
alphabetically (`sorted(modules_root.iterdir())`). Modules are instantiated
in that order (`battle` → `creature` → `dice` → `group` → `note`). Then
**all** modules get `init()` (phase 1 — register services), then **all**
modules get `start()` (phase 2 — request services). Therefore:
`BattleModule.start()` is called after `CreatureModule.init()` and
`DiceModule.init()`, so `catalog.characters`/`catalog.bestiary`/
`catalog.players` (provided by `creature.init`) and `dice.roll-d20` (provided
by `dice.init`) already exist, regardless of the alphabetical order. The
two-phase invariant is what guarantees this: **`init()` of every module
runs before `start()` of any module.** `catalog.groups` and
`creature.defaults` are taken via `optional(...)`, so those modules are not
required for `battle` to start. If a module ever needs a service from
another module during `init()` (not `start()`), the current mechanism would
not guarantee availability — do not do that.

---

## `modules/battle/`

### `modules/battle/module.py` — `BattleModule`
Services required: `catalog.characters`, `catalog.bestiary`, `catalog.players`; optional: `catalog.groups`, `dice.roll-d20`, `creature.defaults`.
- `cmd_start(positional, flags)` — create battle (`--id`, `--force`, `--hp`, `--ac`, `--init`, `--name`, `--type`); tokens: `id`, `id:init`, `N*id`, `@group`, `N*group`.
- `cmd_add(positional, flags)` — add token into active battle (same forms; flags override stats).
- `cmd_edit(positional, flags)` — targets: `id`, `name`, `goblin*`, `enemy|ally|player`, `all`, `@group`; flags: `--hp`, `--max-hp`, `--temp-hp`, `--ac`, `--init`, `--init-roll` (`--adv`/`--dis`/`--mod`), `--name`, `--type`. Without flags — show stats.
- `cmd_remove(positional, flags)`, `cmd_defeat(positional, flags)`.
- `cmd_damage(positional, flags)` — `<target> <N> [--type ...]`.
- `cmd_heal(positional, flags)`.
- `cmd_temp`*, `cmd_hp`*, `cmd_init`* — deprecated aliases (use `battle edit`).
- `cmd_next`, `cmd_turn`.
- `cmd_condition(positional, flags)` — `add|remove <target> <cond> [--duration N]`.
- `cmd_status(positional, flags)`.
- `cmd_end(positional, flags)` — syncs `hp/max_hp/temp_hp` back to `players/` and `characters/` for all combatants with `source ∈ {player, character}` (survivors and defeated); `--no-sync` skips; deletes battle file.
- Private: `_load(flags)`, `_save(bid, battle)`, `_target(battle, target)`, `_roll_d20(adv, dis, modifier)`, `_sync_hp(battle) -> [id...]`.

**Token semantics (D7/D8/D9).**
- `--type` in `battle start`/`battle add` accepts any string; the only
  normalisation is in `battle edit` (rejects values other than
  `enemy|ally|player`). In `start`/`add`, `type` passed via `resolve_stats`
  to `make_combatant` verbatim; default from creature is `enemy` (or
  `player` for players). There is no validation that `type` is one of the
  three; `battle edit enemy` selector only matches the lowercase values.
  Note the name clash with `creature --type` (same flag, same meaning) — it
  is the **same** field (`type`) on the creature, so no rename is required;
  the two "types" are the same concept (enemy/ally/player). Keep as is.
  `creature-type` (taxonomy, `humanoid` etc.) is a distinct flag and does
  not conflict.
- `N*group` expands every member `count` times for each of `N` iterations of
  the group, and members are appended until `N*sum(members.count)` entries
  are produced — except concrete `player`/`character` members that are
  already in battle (skipped, see below). The multiplier applies to the
  whole group, including members not yet in battle; `skipped` is computed per
  encounter with the battle's current `combatants` and does not reduce `N`.
- Inserted combatants (mid-battle via `battle add`) are appended to
  `battle["combatants"]`; `advance_turn` sorts by `init` desc, ties keep
  insertion order (`sorted(enumerate(...))` key `(-init, index)`). A
  combatant added mid-round takes part in the **current** round's order as
  soon as `battle next` recomputes `sorted_combatants`; `turn_id` is kept
  until the next `advance_turn`. Equal initiative: later-added goes after
  earlier-added (insertion order).

**Deprecated aliases (E13).** `cmd_temp`, `cmd_hp`, `cmd_init` are defined
in `BattleModule` only (not in help.json except as part of legacy). They
keep old tests green (`battle temp`, `battle hp`, `battle init`). Plan to
remove: delete the three `cmd_*` methods, update `tests/test_battle_basic.py`
(`test_battle_damage_*`, `test_battle_init_*`, `test_battle_hp` etc. to use
`battle edit --temp-hp`, `battle edit --init`/`--init-roll`, `battle edit
<target>`), and drop `--value` from `help.json` `init` (already only for the
alias). No external users exist, so deletion is safe.

### `modules/battle/combatant.py`
- `parse_battle_spec(spec) -> (name, init_override, count, forced_group)`.
- `check_alive(cat_kind, entry, cid)` — raises `InvalidArgs` if `player`/`character` has `hp <= 0`.
- `resolve_stats(characters, bestiary, players, cid, flags, defaults=None, source_override=None) -> {id, data, source}` — precedence: explicit flags → catalog entry (`source_override` or `player → character → bestiary`) → defaults → hardcoded.
- `make_combatant(battle, cid, stats, init_override, init_mod, rng) -> (combatant, meta)` — appends to `battle["combatants"]`, unique `id` with `_N` suffix.
- `deal_damage(c, amount) -> (absorbed, hp_after, defeated)`.
- `heal(c, amount) -> new_hp`; `set_temp(c, amount) -> new_temp`.

**HP formula evaluation (C5).** `make_combatant` evaluates the HP expression
(`evaluate(str(hp_expr), rng)`) exactly once, when the combatant is added
(`battle start` or `battle add`). The rolled number becomes `hp` and
`max_hp` in the battle file; it is not re-evaluated on damage/heal. A
subsequent `battle add goblin` (or `battle start`) rolls the formula again
for a new instance. `creature reroll-hp --keep-ratio` computes
`ratio = old_hp / old_max_hp`, rolls the bestiary formula again,
`new_hp = round(new_max * ratio)`, `new_max = rolled` — the ratio is from
the character's stored `hp`/`max_hp` (not from battle values).

### `modules/battle/battle_file.py`
- `resolve_battle_id(flags) -> str` — `--id` or `"battle"`, slugified.
- `load_battle(scoped_storage, battle_id) -> dict | None`.
- `save_battle(scoped_storage, battle_id, data)`.
- `clear_battle(scoped_storage, battle_id) -> bool`.
- `new_battle(battle_id) -> dict`.

### `modules/battle/turn.py`
- `sorted_combatants(battle) -> list[dict]` — by `init` desc, ties keep insertion order.
- `current_combatant(battle) -> dict | None`.
- `find_combatant(battle, target) -> dict | None` — by `id` or `name` (case-insensitive).
- `advance_turn(battle) -> dict | None` — next alive; wraps → `round += 1`.

### `modules/battle/roster.py`
- `Roster(characters, bestiary, players, groups, defaults=None)`.
  - `add_spec(battle, spec, flags, rng, explicit_init=None) -> (added_pairs, group_name, skipped)` — expand token, checks, stats resolve, combatant creation.
  - Concrete `player`/`character` cannot be duplicated; for group members already in battle — skipped (not error); bestiary templates can be duplicated.
  - Group members get tag `groups: [group_name]`.
  - `_expand_one(spec) -> (entries[(cid, init, source)], is_group, group_name)` — uses `group["sources"]` if present.

### `modules/battle/targets.py`
- `resolve_targets(battle, tokens) -> list[dict]` — selectors: exact id, exact name, `all`/`*`, `enemy|ally|player`, `@group`, wildcard `id*`. Union, deduplicated. Raises `NotFound` if a token matches nothing.

### `modules/battle/formatting.py`
- `format_status_table(battle, header=None) -> str`.
- `build_status_payload(battle) -> dict`.
- `format_start_note(c, meta) -> str`.
- `format_added_block(c, meta) -> str`; `format_added_text(added_pairs, group_name=None) -> str`.
- `format_skipped_note(skipped) -> str`.
- `format_damage(c, amount, dmg_type, absorbed, defeated) -> str`; `format_heal`, `format_temp`, `format_hp`.
- `format_next_turn(battle, c)`, `format_turn(battle, c)`, `format_init(c, roll, manual)`, `format_condition_add/remove`.
- `format_edit_line(c) -> str`.
- `format_end_summary(bid, survivors, defeated, synced, sync) -> str`.

### `modules/battle/help.json`, `lang/ru.json`, `lang/en.json`
Structure + text. Keys: `help.<action>.summary`, `help.<action>.arg.<name>`, `help.<action>.<subaction>.summary`, etc. `hp` is `expr` in `start`/`add`; `int` in `edit`.

---

## `modules/creature/`

### `modules/creature/module.py` — `CreatureModule`
Services provided: `catalog.bestiary`, `catalog.characters`, `catalog.players`, `creature.defaults`.
- `cmd_add(positional, flags)` — `add <id> [--bestiary] [--from-bestiary <bid>] [--hp ...] [--ac N] [--temp-hp N] [--init-mod N] [--type ...] [--name ...] [--creature-type ...] [--cr ...] [--size ...] [--terrain ...] [--terrains ...] [--terrain-rm ...] [--source ...] [--description ...] [--notes ...] [--tag ...] [--tags ...] [--tag-rm ...] [--skill ...] [--skills ...] [--skill-rm ...] [--force]`.
- `cmd_show(positional, flags)`.
- `cmd_edit(positional, flags)` — same fields + `--temp-hp`.
- `cmd_remove(positional, flags)` — requires `--confirm`.
- `cmd_list(positional, flags)` — `--bestiary`, `--limit` (default 100), `--offset`, `--all`, `--count`, `--json`. Payload: `items`, `ids`, `total`, `offset`, `shown`, `has_more`.
- `cmd_skill(positional, flags)` — `skill add|edit|remove|list|reset <id> ...`.
- `cmd_tag`, `cmd_untag`.
- `cmd_link`, `cmd_unlink` — manage `bestiary_ref`.
- `cmd_reroll_hp(positional, flags)` — `--keep-ratio`.

### `modules/creature/catalog.py`
- `BestiaryCatalog(scoped_storage)` — `get`, `exists`, `list_ids`, `save`, `delete`.
- `CharactersCatalog(scoped_storage, bestiary_catalog)` — `get` (with inheritance), `get_raw`, `exists`, `list_ids`, `save`, `delete`.
- `PlayersCatalog(scoped_storage)` — `get`, `exists`, `list_ids`, `save`, `delete`.

### `modules/creature/schema.py`
- `BESTIARY_SCHEMA`, `CHARACTER_SCHEMA`, `PLAYER_SCHEMA` — field → `{default, comment, inherit?}`.
- `SCHEMAS`.
- `defaults(schema_name) -> dict`.
- `apply_defaults(data, schema_name) -> dict`.
- `inherited_fields(schema_name) -> list[str]`, `inheritable_default(schema_name, field)`.

### `modules/creature/inheritance.py`
- `apply_inheritance(character: dict, bestiary_getter) -> dict`.

### `modules/creature/skills.py`
- `parse_kv(s: str) -> dict` — aliases `n`, `a`, `d`, `t`/`type`, `atk`, `dc`, `sv`, `tg`, `r`, `u`, `restore`, `note`.
- `normalize(raw: dict) -> dict`.
- `parse_skill(s: str) -> dict`.

### `modules/creature/creature.py`
- `Creature(data=None, kind="character")`.
  - `Creature.defaults(kind) -> dict`.
  - `to_dict() -> dict`.

---

## `modules/dice/`

### `modules/dice/module.py` — `DiceModule`
Services provided: `dice.roll(expression, rng=None) -> RollResult`, `dice.roll-d20(rng=None, advantage=False, disadvantage=False, modifier=0) -> dict`.
- `cmd_roll(positional, flags)` — `<expr> [--adv|--dis] [--mod N] [--seed N]`.
- `cmd_check(positional, flags)` — `<dc> [--mod] [--adv|--dis] [--seed]`.
- `cmd_save(positional, flags)`.
- `cmd_table(positional, flags)` — `[<name>] [--seed]`; tables in `data/tables/<name>.json`.

**Tables (E12).** There are **no commands to create/edit tables**; they are
maintained by hand in `data/tables/<name>.json` (list of strings or
`{entries: [{text, weight}]}`). This is the current scope: `dice table` is
read-only. If creation is desired, add `dice table add/remove/edit` writing
through `ctx.storage.catalog("tables")`; not implemented now.

---

## `modules/group/`

### `modules/group/module.py` — `GroupModule`
Service provided: `catalog.groups`.
- `cmd_create(positional, flags)` — `<id> [N*ref ...] [--name] [--desc] [--force]`; auto-detects `sources[ref]` (`bestiary|character|player`, bestiary preferred; explicit `source:ref`).
- `cmd_add(positional, flags)` — `<id> <ref> [--count N]`.
- `cmd_remove(positional, flags)` — `<id> <ref> [--count N]`.
- `cmd_delete(positional, flags)` — requires `--confirm`.
- `cmd_duplicate(positional, flags)` — `<id> <new_id> [--name] [--force]`.
- `cmd_list(positional, flags)` — payload `groups`.
- `cmd_show(positional, flags)`.

### `modules/group/catalog.py`
- `GroupsCatalog(scoped_storage)` — `get`, `exists`, `list_ids`, `save`, `delete`. Shape: `{id, name, description, members: [{ref, count}], sources: {ref: source}}`.

---

## `modules/note/`

### `modules/note/module.py` — `NoteModule`
- `cmd_add(positional, flags)` — `<subject> "<text>" [--title] [--pin] [--tag "a,b"]`.
- `cmd_list(positional, flags)` — `[<subject>] [--pinned]`.
- `cmd_show(positional, flags)`.
- `cmd_pin`, `cmd_unpin`.
- `cmd_edit(positional, flags)` — `<id> "<new text>" [--title] [--tag]`.
- `cmd_remove(positional, flags)`.
- `cmd_find(positional, flags)`.
- `cmd_pins(positional, flags)` — `[--subject] [--flat]`.

### `modules/note/facts.py`
- `FactsRepository(storage, path="facts.json")` — CRUD over `{schema_version, next_id, facts: [...]}`.
  - `add(subject, text, title="", pinned=False, tags=None) -> dict`.
  - `list_facts(subject=None, pinned_only=False) -> list[dict]` (alias `list`).
  - `get(fid)`, `pin(fid)`, `unpin(fid)`, `update(fid, text=None, title=None, tags=None)`, `remove(fid) -> bool`, `find(query) -> list[dict]`.

---

## `tests/`

Custom runner, invoked by `test` core command or `main.py test`.
- `tests/runner.py` — `run_all(verbose=True) -> {total, passed, failed, failures, text}`.
- `tests/helpers.py` — `fresh_data_root() -> Path`, `make_app(data_root=None, lang="ru") -> (App, Path)`.
- `tests/test_*.py` — test functions for expression, flags, creature (basic/skills/tags/inheritance), help, battle (basic/group/dice integration), group, note, dice.

---

## Data layout (`data/`, path from `settings.json:root`)

```
data/
├── bestiary/<id>.json      # templates (hp may be a formula)
├── characters/<id>.json    # DM creatures (hp is a number; bestiary_ref optional)
├── players/<id>.json       # players and pets (type=player)
├── groups/<id>.json        # named groups + sources map
├── battles/<id>.json       # active battle (default id "battle")
├── facts.json              # notes (module note)
├── tables/<name>.json      # user random tables (dice table)
└── notes/…                 # markdown notes (planned/Obsidian)
```

**Logs (E10).** `settings.json` has a `"logs"` catalog, but **no code writes
to it** — `State.append_log` exists in `core/state.py` (legacy/planned) and
is not called; `BattleModule.cmd_end` does not log. Either remove the
catalog entry, or implement logging: e.g. append a one-line summary per
command to `logs/<date>.log` in `App.execute` (or per battle end). Not
implemented now.

**`schema_version` (E11).** `facts.json` stores `schema_version` (checked
loosely: `FactsRepository._read` uses `setdefault`, no version checks).
No other data files carry a version (creatures/players/battles/tables). If
we decide to add: put `"schema_version": 1` in every file at save time, and
in `State`/catalog `_read` perform a migration check on load (currently
absent — no migration code exists). This README recommends adding the field
at save (cheap) and doing version checks only when a second version
appears; today only `facts.json` has it.

### `settings.json`
```jsonc
{
  "root": "data",
  "lang": "ru",
  "catalogs": { "bestiary": "...", "characters": "...", "players": "...",
                "groups": "...", "battles": "...", "logs": "...",
                "tables": "...", "notes": "..." },
  "files": { "facts": "facts.json" },
  "aliases": {
    "pins": { "tokens": "note pins" },
    "roll": { "tokens": "dice roll" },
    "bestiary": { "tokens": "creature --bestiary",
                  "default_action": "creature list --bestiary" }
  },
  "engine": { "default_seed": null }
}
```
Aliases accept string (shlex-parsed), list, or `{tokens, default_action}`. `default_action` used when the alias has no continuation; extra tokens are appended.

---

## Services (contract names)

| Name | Provider | Consumer |
|---|---|---|
| `catalog.bestiary` | creature | battle, group |
| `catalog.characters` | creature | battle, group |
| `catalog.players` | creature | battle, group |
| `creature.defaults` | creature | battle |
| `catalog.groups` | group | battle |
| `dice.roll` | dice | (future) |
| `dice.roll-d20` | dice | battle (optional) |

`catalog.*` surface: `get(id)`, `exists(id)`, `list_ids()`, `save(id, data)`, `delete(id)` (`characters` also `get_raw(id)`).

## Commands overview

Core: `help` (`?`), `version`, `test`, `seed <N>`.
Module syntax: `<module> <action> [positional...] [--flags...]`; leading flags before action are accepted; `--` ends flags.

## Versioning

Each module has `__version__` in `modules/<name>/__init__.py`; `version` command prints core + all modules. Bump module version on substantial changes.
`core.__version__` in `core/__init__.py`.

---

## Death / between-battle HP (C6)

`battle end` syncs `hp/max_hp/temp_hp` for every combatant with
`source ∈ {player, character}` back to `players/<id>.json` /
`characters/<id>.json` — **including defeated ones (`hp == 0`)**. At the
next `battle start`/`battle add`, `check_alive` raises `InvalidArgs` for a
`player`/`character` with `hp <= 0` (message: "с HP 0 не может участвовать
в бою; сначала вылечите"). **There is no dedicated heal/revive/rest
command in `creature` or anywhere else** — the only way to make the
creature fightable again is `creature edit <id> --hp <N>` (also via
`--bestiary` if the file is a bestiary template, but those are not checked).
`battle heal` only works while a battle is active. This is a hole in the
mechanics: propose adding `creature heal <id> <N>` / `creature rest <id>`
(or `hp` module) — currently not implemented.
