"""Help system: spec classes, loader, renderers.

Data split:
    modules/<name>/help.json    — structure: action names, arg types, subactions
    modules/<name>/lang/*.json  — human text by keys

Key convention (per module):
    help.summary                            — module summary
    help.<action>.summary                   — action summary
    help.<action>.details                   — long text (optional)
    help.<action>.examples                  — list of examples (optional)
    help.<action>.arg.<name>                — arg doc
    help.<action>.<subaction>.summary       — subaction summary
    help.<action>.<subaction>.details       — subaction long text
    help.<action>.<subaction>.examples      — subaction examples (list)
    help.<action>.<subaction>.arg.<name>    — subaction arg doc

The loader resolves keys against the module's translation and returns a
fully-resolved ModuleSpec (all text already filled in).

Renderers use core translation for labels ("Параметры:", "Примеры:", ...).
"""

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ArgSpec:
    name: str
    flag: str = ""
    type: str = "str"
    required: bool = False
    default: object = None
    doc: str = ""


@dataclass
class SubActionSpec:
    name: str
    summary: str = ""
    args: list = field(default_factory=list)
    examples: list = field(default_factory=list)
    details: str = ""


@dataclass
class ActionSpec:
    name: str
    summary: str = ""
    args: list = field(default_factory=list)
    examples: list = field(default_factory=list)
    details: str = ""
    subactions: list = field(default_factory=list)


@dataclass
class ModuleSpec:
    name: str
    summary: str = ""
    actions: list = field(default_factory=list)


# ---------- loading ----------

def _resolve_text(trans, key: str, default: str = "") -> str:
    if trans is None:
        return default
    value = trans.raw(key)
    if value is None:
        return default
    return str(value)


def _resolve_list(trans, key: str) -> list:
    if trans is None:
        return []
    value = trans.raw(key)
    if value is None:
        return []
    if isinstance(value, list):
        return list(value)
    return [value]


def _build_args(args_data: list, action_name: str, trans,
                subaction_name: str = "") -> list:
    args = []
    prefix = f"help.{action_name}"
    if subaction_name:
        prefix += f".{subaction_name}"
    for a in args_data:
        name = a.get("name", "")
        doc = _resolve_text(trans, f"{prefix}.arg.{name}")
        args.append(ArgSpec(
            name=name,
            flag=a.get("flag", ""),
            type=a.get("type", "str"),
            required=bool(a.get("required", False)),
            default=a.get("default"),
            doc=doc,
        ))
    return args


def _build_subactions(subs_data: list, action_name: str, trans) -> list:
    subs = []
    for s in subs_data:
        sub_name = s.get("name", "")
        prefix = f"help.{action_name}.{sub_name}"
        subs.append(SubActionSpec(
            name=sub_name,
            summary=_resolve_text(trans, f"{prefix}.summary"),
            args=_build_args(s.get("args", []), action_name, trans, sub_name),
            examples=_resolve_list(trans, f"{prefix}.examples"),
            details=_resolve_text(trans, f"{prefix}.details"),
        ))
    return subs


def _build_actions(actions_data: list, trans) -> list:
    actions = []
    for a in actions_data:
        name = a.get("name", "")
        prefix = f"help.{name}"
        actions.append(ActionSpec(
            name=name,
            summary=_resolve_text(trans, f"{prefix}.summary"),
            args=_build_args(a.get("args", []), name, trans),
            examples=_resolve_list(trans, f"{prefix}.examples"),
            details=_resolve_text(trans, f"{prefix}.details"),
            subactions=_build_subactions(a.get("subactions", []), name, trans),
        ))
    return actions


def build_spec_from_dict(module_name: str, help_data: dict, translation) -> ModuleSpec:
    summary = _resolve_text(translation, "help.summary")
    actions = _build_actions(help_data.get("actions", []), translation)
    return ModuleSpec(name=module_name, summary=summary, actions=actions)


def load_spec(help_path, module_name: str, translation) -> ModuleSpec | None:
    """Load help.json structure and resolve all text via translation.

    Returns None if help.json is missing or invalid.
    """
    p = Path(help_path)
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    if not isinstance(data, dict):
        return None
    return build_spec_from_dict(module_name, data, translation)


# ---------- rendering ----------

def _format_arg_line(a: ArgSpec, t) -> str:
    if a.flag:
        label = a.flag
        if a.type != "bool":
            label += f" <{a.type}>"
    else:
        label = f"<{a.name}>"

    suffix_parts = []
    if a.required:
        suffix_parts.append(t("help.render.arg_required"))
    if a.default is not None:
        suffix_parts.append(t("help.render.arg_default", value=a.default))
    suffix = ("  [" + ", ".join(suffix_parts) + "]") if suffix_parts else ""

    label_col = label.ljust(28)
    return f"    {label_col} {a.doc}{suffix}"


def render_module_spec(spec: ModuleSpec, t) -> str:
    lines = [
        t("help.render.module_header", name=spec.name, summary=spec.summary),
        "",
        t("help.render.actions_title"),
    ]
    if not spec.actions:
        lines.append("    " + t("help.render.no_description"))
        return "\n".join(lines)
    for a in spec.actions:
        first_line = (a.summary or "").split("\n")[0].strip() or t("help.render.action_no_summary")
        lines.append(f"    {a.name:<12} {first_line}")
        if a.subactions:
            subs = ", ".join(s.name for s in a.subactions)
            lines.append(f"    {'':<12} {t('help.render.subactions_line', names=subs)}")
    example_action = spec.actions[0].name if spec.actions else "add"
    lines += [
        "",
        t("help.render.more_action", module=spec.name),
        t("help.render.example_action", module=spec.name, action=example_action),
    ]
    return "\n".join(lines)


def render_action_spec(spec: ActionSpec, module: str, t) -> str:
    head = f"{module} {spec.name}"
    lines = [head, "─" * len(head), ""]
    if spec.summary:
        lines.append(spec.summary.strip())
        lines.append("")
    if spec.details:
        lines.append(spec.details.strip())
        lines.append("")
    if spec.subactions:
        lines.append(t("help.render.subactions_title"))
        for s in spec.subactions:
            first = (s.summary or "").split("\n")[0].strip() or t("help.render.action_no_summary")
            lines.append(f"    {s.name:<12} {first}")
        lines.append("")
        lines.append(t("help.render.more_subaction", module=module, action=spec.name))
        lines.append("")
    if spec.args:
        lines.append(t("help.render.params_title"))
        for a in spec.args:
            lines.append(_format_arg_line(a, t))
        lines.append("")
    elif not spec.subactions:
        lines.append(t("help.render.no_params"))
        lines.append("")
    if spec.examples:
        lines.append(t("help.render.examples_title"))
        for ex in spec.examples:
            lines.append(f"    {ex}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_subaction_spec(sub: SubActionSpec, module: str, action: str, t) -> str:
    head = f"{module} {action} {sub.name}"
    lines = [head, "─" * len(head), ""]
    if sub.summary:
        lines.append(sub.summary.strip())
        lines.append("")
    if sub.details:
        lines.append(sub.details.strip())
        lines.append("")
    if sub.args:
        lines.append(t("help.render.params_title"))
        for a in sub.args:
            lines.append(_format_arg_line(a, t))
        lines.append("")
    else:
        lines.append(t("help.render.no_params"))
        lines.append("")
    if sub.examples:
        lines.append(t("help.render.examples_title"))
        for ex in sub.examples:
            lines.append(f"    {ex}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
