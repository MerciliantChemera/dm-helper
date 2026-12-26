"""Base class for modules.

A module is a class with:
  - class attribute `name` (matches the folder name)
  - class attribute `__version__` (from __init__.py; if missing — "unknown")
  - methods init(), start(), dispatch(tokens)
  - methods cmd_<action>(positional, flags) — one per action

Module folder layout:
    modules/<name>/
        ├── __init__.py        (__version__ = "0.1.0")
        ├── module.py          (single Module subclass)
        ├── help.json          (structure — action names, arg types, subactions)
        └── lang/
            ├── ru.json        (translation strings)
            └── en.json

Lifecycle:
    __init__(ctx)     — store context, load help.json + lang/ translation
    init()            — register services (provide)
    start()           — request services (require/optional), subscribe to events
    dispatch(tokens)  — handle a user command

Dispatch:
    All tokens are parsed with parse_flags. The first positional token is the
    action name; the rest are positional args. Leading flags (before the
    action) work: e.g., 'creature --bestiary add goblin' is the same as
    'creature add goblin --bestiary'.

Flag keys are used as-is (dashes): module code calls flag_value(flags, "tag-rm"),
not "tag_rm". Snake_case is reserved for JSON data fields (initiative_mod,
creature_type), not for flag names.
"""

import sys
from pathlib import Path
from typing import TYPE_CHECKING

from .errors import UnknownAction
from .result import Result
from .flags import parse_flags
from .help import load_spec, ModuleSpec
from .translation import Translation

if TYPE_CHECKING:
    from .context import EngineContext


class Module:
    name: str = "base"
    __version__: str = "unknown"

    def __init__(self, ctx: "EngineContext"):
        self.ctx = ctx
        self._module_dir = self._resolve_module_dir()
        self._help_path = self._module_dir / "help.json"
        self._lang_dir = self._module_dir / "lang"

        lang = ctx.settings.lang()
        self._translation = Translation.from_dir(
            self._lang_dir,
            lang=lang,
            fallback_lang="en",
            parent=ctx.translation,
        )

        self._spec: ModuleSpec | None = load_spec(
            self._help_path, self.name, self._translation
        )
        self._schema_cache: dict | None = None

    def _resolve_module_dir(self) -> Path:
        mod = sys.modules.get(self.__class__.__module__)
        if mod is not None and getattr(mod, "__file__", None):
            return Path(mod.__file__).parent
        return Path.cwd()

    # ---------- lifecycle ----------

    def init(self) -> None:
        pass

    def start(self) -> None:
        pass

    # ---------- help ----------

    def get_spec(self) -> ModuleSpec:
        return self._spec or ModuleSpec(name=self.name)

    def get_schema(self) -> dict:
        if self._schema_cache is not None:
            return self._schema_cache
        schema: dict[str, str] = {}
        spec = self.get_spec()
        for action in spec.actions:
            for arg in action.args:
                if arg.flag:
                    schema[arg.flag.lstrip("-")] = arg.type
            for sub in action.subactions:
                for arg in sub.args:
                    if arg.flag:
                        schema[arg.flag.lstrip("-")] = arg.type
        self._schema_cache = schema
        return schema

    # ---------- translation ----------

    def t(self, key: str, **fmt) -> str:
        return self._translation.t(key, **fmt)

    # ---------- dispatch ----------

    def dispatch(self, tokens: list[str]) -> Result:
        if not tokens:
            raise UnknownAction(
                self.t("dispatch.unknown_action", module=self.name, action="")
            )

        schema = self.get_schema()
        positional, flags = parse_flags(tokens, schema)

        if not positional:
            raise UnknownAction(
                self.t("dispatch.unknown_action", module=self.name, action="")
            )

        action = positional[0]
        method_name = "cmd_" + action.replace("-", "_")
        method = getattr(self, method_name, None)
        if method is None:
            raise UnknownAction(
                self.t("dispatch.unknown_action", module=self.name, action=action)
            )

        return method(positional[1:], flags)
