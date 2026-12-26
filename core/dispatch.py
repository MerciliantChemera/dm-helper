"""Dispatcher — command router.

Core commands (hardcoded):
    help / ?         — help (module, action, subaction)
    version          — core + modules versions
    test             — run tests (delegated to tests.runner)
    seed <N>         — set session RNG seed

Module commands: <module> <action> [args...]
Aliases come from settings.aliases().

Alias resolution:
    - if the alias has a continuation (next token is not a flag) → use tokens
    - otherwise (end of line or next token is a flag) → use default_action
      and append the remaining tokens to it

Examples:
    "bestiary add goblin"         → creature --bestiary add goblin
    "bestiary"                     → creature list --bestiary
    "bestiary --limit 5"           → creature list --bestiary --limit 5

Errors are converted to Result.fail().
"""

import shlex

from .errors import DmError, UnknownModule, InvalidArgs
from .result import Result
from .module import Module
from .help import render_module_spec, render_action_spec, render_subaction_spec


class Dispatcher:
    def __init__(self, ctx, settings, modules: dict[str, Module]):
        self.ctx = ctx
        self.settings = settings
        self.modules = dict(modules)
        self.aliases = settings.aliases()

    # ---------- public ----------

    def run(self, line_or_tokens) -> Result:
        if isinstance(line_or_tokens, str):
            try:
                tokens = shlex.split(line_or_tokens)
            except ValueError as e:
                return Result.fail(
                    "parse_error",
                    self.ctx.translation.t("dispatch.parse_error", error=e),
                )
        else:
            tokens = list(line_or_tokens)
        if not tokens:
            return Result.text_only("")
        try:
            return self._run_tokens(tokens)
        except DmError as e:
            return Result.from_error(e)
        except Exception as e:
            return Result.fail(
                "internal_error",
                self.ctx.translation.t("dispatch.internal_error", error=repr(e)),
            )

    # ---------- routing ----------

    def _run_tokens(self, tokens: list[str]) -> Result:
        head = tokens[0]

        if head in ("help", "?"):
            return self._handle_help(tokens[1:])
        if head == "version":
            return self._cmd_version()
        if head == "test":
            return self._cmd_test(tokens[1:])
        if head == "seed":
            return self._cmd_seed(tokens[1:])

        # alias substitution
        if head in self.aliases:
            tokens = self._expand_alias(head, tokens[1:])
            head = tokens[0]

        module = self.modules.get(head)
        if module is None:
            raise UnknownModule(
                self.ctx.translation.t("dispatch.unknown_module", name=head)
            )
        return module.dispatch(tokens[1:])

    def _expand_alias(self, name: str, rest: list[str]) -> list[str]:
        """Expand alias. Uses tokens if there's a continuation (non-flag next token),
        otherwise uses default_action with the rest appended."""
        alias = self.aliases[name]
        tokens = alias["tokens"]
        default_action = alias["default_action"]

        has_continuation = bool(rest) and not rest[0].startswith("-")

        if has_continuation or default_action is None:
            return list(tokens) + rest
        return list(default_action) + rest

    # ---------- help ----------

    def _handle_help(self, path: list[str]) -> Result:
        t = self.ctx.translation.t
        if not path:
            return self._global_help()

        module_name = path[0]
        module = self.modules.get(module_name)
        if module is None:
            return Result.fail(
                "unknown_module",
                t("dispatch.help_unknown_module", name=module_name),
            )
        spec = module.get_spec()

        if len(path) == 1:
            return Result.data(
                kind="help_module",
                payload={"module": module_name},
                text=render_module_spec(spec, t),
            )

        action_name = path[1]
        action_spec = next((a for a in spec.actions if a.name == action_name), None)
        if action_spec is None:
            return Result.fail(
                "unknown_action",
                t("dispatch.help_unknown_action",
                  module=module_name, action=action_name),
            )

        if len(path) >= 3 and action_spec.subactions:
            sub_name = path[2]
            sub_spec = next((s for s in action_spec.subactions if s.name == sub_name), None)
            if sub_spec is None:
                return Result.fail(
                    "unknown_action",
                    t("dispatch.unknown_subaction",
                      module=module_name, action=action_name, subaction=sub_name),
                )
            return Result.data(
                kind="help_subaction",
                payload={"module": module_name, "action": action_name,
                         "subaction": sub_name},
                text=render_subaction_spec(sub_spec, module_name, action_name, t),
            )

        return Result.data(
            kind="help_action",
            payload={"module": module_name, "action": action_name},
            text=render_action_spec(action_spec, module_name, t),
        )

    def _global_help(self) -> Result:
        t = self.ctx.translation.t
        lines = [t("help.global.core_commands")]
        lines.append(f"    {'help':<12} {t('help.global.help.summary')}")
        lines.append(f"    {'version':<12} {t('help.global.version.summary')}")
        lines.append(f"    {'test':<12} {t('help.global.test.summary')}")
        lines.append(f"    {'seed':<12} {t('help.global.seed.summary')}")
        lines.append("")
        lines.append(t("help.global.modules"))
        for name, mod in sorted(self.modules.items()):
            spec = mod.get_spec()
            lines.append(f"    {name:<12} {spec.summary}")
        if self.aliases:
            lines.append("")
            lines.append(t("help.global.aliases"))
            for name, alias in sorted(self.aliases.items()):
                tokens_str = " ".join(alias["tokens"])
                extra = ""
                if alias.get("default_action"):
                    da = " ".join(alias["default_action"])
                    extra = f"  {t('help.global.alias_default', default=da)}"
                lines.append(f"    {name:<12} → {tokens_str}{extra}")
        lines.append("")
        lines.append(t("help.global.more"))
        return Result.data(
            kind="help_global",
            payload={
                "core_commands": ["help", "version", "test", "seed"],
                "modules": [{"name": n, "summary": m.get_spec().summary}
                            for n, m in sorted(self.modules.items())],
                "aliases": {n: a for n, a in self.aliases.items()},
            },
            text="\n".join(lines),
        )

    # ---------- core commands ----------

    def _cmd_version(self) -> Result:
        from . import __version__ as core_version
        lines = [f"core         {core_version}"]
        for name, mod in sorted(self.modules.items()):
            ver = getattr(mod, "__version__", "unknown") or "unknown"
            lines.append(f"{name:<12} {ver}")
        return Result.data(
            kind="version",
            payload={
                "core": core_version,
                "modules": {n: getattr(m, "__version__", "unknown")
                            for n, m in sorted(self.modules.items())},
            },
            text="\n".join(lines),
        )

    def _cmd_seed(self, args: list[str]) -> Result:
        t = self.ctx.translation.t
        if not args:
            raise InvalidArgs(t("seed.usage"))
        try:
            seed = int(args[0])
        except ValueError:
            raise InvalidArgs(t("seed.not_int", value=args[0]))
        self.ctx.reseed(seed)
        return Result.text_only(t("seed.set", seed=seed))

    def _cmd_test(self, args: list[str]) -> Result:
        t = self.ctx.translation.t
        try:
            from tests.runner import run_all
        except ImportError:
            return Result.text_only(t("test.no_tests"))
        summary = run_all()
        return Result.data(kind="test", payload=summary, text=summary["text"])
