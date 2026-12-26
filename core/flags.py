"""Typed flag parser.

parse_flags(tokens, schema) → (positional, flags)

Flag names use dashes everywhere (CLI, help.json, module code):
    --from-bestiary, --init-mod, --tag-rm, --keep-ratio.
`flags` keys keep the exact flag name without leading `--`:
    "from-bestiary", "init-mod", "tag-rm", "keep-ratio".
No normalization between dashes and underscores — snake_case is reserved
for JSON data fields (initiative_mod, creature_type, ...), not for flags.

Types: bool, int, str, expr, list, range.
    bool   — does not consume the next token
    int    — int conversion
    str    — as-is
    expr   — stored as string (validated by module/expression later)
    list   — repeated values accumulate into a list
    range  — as-is (module validates)

Rules:
    --key value / --key=value — value consumed (unless bool)
    --key                     — True (bool) or error (non-bool)
    --                        — everything after is positional
    negative numbers          — positional (not flags)
    unknown flag              — error
"""

from .errors import InvalidArgs

BASE_BOOL_FLAGS = {"adv", "dis", "force", "save", "confirm", "dry", "yes", "no"}


def _is_number(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False


def _is_flag_token(tok: str, schema: dict) -> bool:
    if tok == "--":
        return True
    if tok.startswith("--"):
        return True
    if tok.startswith("-") and len(tok) > 1 and _is_number(tok[1:]):
        return False
    return False


def _add_to_flags(flags: dict, key: str, value, ftype: str):
    if ftype == "list":
        if key in flags:
            existing = flags[key]
            if isinstance(existing, list):
                existing.append(value)
            else:
                flags[key] = [existing, value]
        else:
            flags[key] = value
    else:
        flags[key] = value


def _cast(value: str, ftype: str, key: str):
    if ftype == "int":
        try:
            return int(value)
        except ValueError:
            raise InvalidArgs(f"Флаг --{key}: ожидается число, получено {value!r}")
    if ftype == "bool":
        return str(value).lower() not in ("false", "0", "no", "off")
    if ftype == "expr":
        return value
    return value


def parse_flags(tokens: list[str], schema: dict | None = None):
    schema = schema or {}

    positional: list[str] = []
    flags: dict = {}
    i = 0
    n = len(tokens)

    while i < n:
        tok = tokens[i]

        if tok == "--":
            positional.extend(tokens[i + 1:])
            break

        if tok.startswith("--") and len(tok) > 2:
            body = tok[2:]
            if "=" in body:
                key, raw = body.split("=", 1)
                ftype = schema.get(key, "str")
                _add_to_flags(flags, key, _cast(raw, ftype, key), ftype)
                i += 1
                continue
            key = body
            ftype = schema.get(key)
            if ftype is None:
                ftype = "bool" if key in BASE_BOOL_FLAGS else "str"
            if ftype == "bool":
                _add_to_flags(flags, key, True, "bool")
                i += 1
                continue
            if i + 1 >= n or _is_flag_token(tokens[i + 1], schema):
                raise InvalidArgs(f"Флаг --{key}: ожидается значение")
            raw = tokens[i + 1]
            _add_to_flags(flags, key, _cast(raw, ftype, key), ftype)
            i += 2
            continue

        positional.append(tok)
        i += 1

    return positional, flags


# ---------- accessors ----------

def flag_value(flags: dict, key: str, default=None):
    if key not in flags:
        return default
    v = flags[key]
    if isinstance(v, list):
        return v[-1]
    return v


def flag_truthy(flags: dict, key: str, default: bool = False) -> bool:
    if key not in flags:
        return default
    v = flags[key]
    if isinstance(v, list):
        v = v[-1]
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        return v.lower() not in ("false", "0", "no", "off")
    return bool(v)


def flag_list(flags: dict, key: str) -> list:
    if key not in flags:
        return []
    v = flags[key]
    return v if isinstance(v, list) else [v]
