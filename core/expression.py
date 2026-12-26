"""Dice expression parser and evaluator.

Grammar (recursive descent):

    expression := term (('+' | '-') term)*
    term       := factor (('*' | '/') factor)*
    factor     := unary
    unary      := '-' unary | primary
    primary    := dice | number | '(' expression ')'
    dice       := count? 'd' sides modifier*
    modifier   := 'adv' | 'dis' | 'kh' <int> | 'kl' <int> | 'reroll' <int>

Examples:
    "4d8"             → 4d8
    "d20"             → 1d20
    "4d8+d12adv-3"    → 4d8 + (d12 with advantage) − 3
    "2d20kh1+5"       → advantage on d20, +5
    "4d6kh3"          → 4d6, keep highest 3
    "4d6reroll1"      → 4d6, reroll 1s once (no cascading reroll)
    "(2d6+3)*2"       → parentheses, multiplication
    "-3+4d6"          → unary minus

Result — RollResult dataclass with:
    total      — final number
    expression — original expression string
    breakdown  — human-readable breakdown
    parts      — structured breakdown for UI (list of dicts)
    seed       — the RNG seed used (for reproducibility, if RNG had one)

Errors → ExpressionError with position info.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from .errors import ExpressionError
from .rng import RNG


# ---------- result ----------

@dataclass
class RollResult:
    total: int
    expression: str
    breakdown: str = ""
    parts: list[dict] = field(default_factory=list)
    seed: int | None = None


# ---------- tokens ----------

_TOKEN_RE = re.compile(
    r"""
    \s*(?:
        (?P<number>\d+)
      | (?P<dice>d\d+)
      | (?P<op>[+\-*/()])
      | (?P<mod>kh|kl|adv|dis|reroll)
      | (?P<end>$)
    )
    """,
    re.VERBOSE | re.IGNORECASE,
)


class _Token:
    __slots__ = ("kind", "value", "pos")

    def __init__(self, kind, value, pos):
        self.kind = kind
        self.value = value
        self.pos = pos

    def __repr__(self):
        return f"Token({self.kind}, {self.value!r}@{self.pos})"


def _tokenize(text: str) -> list[_Token]:
    tokens = []
    pos = 0
    while pos < len(text):
        m = _TOKEN_RE.match(text, pos)
        if not m:
            raise ExpressionError(f"Unexpected character at position {pos}: {text[pos]!r}")
        kind = m.lastgroup
        value = m.group(kind)
        tokens.append(_Token(kind, value, m.start()))
        pos = m.end()
    tokens.append(_Token("end", "", len(text)))
    return tokens


# ---------- evaluator ----------

class _Evaluator:
    def __init__(self, tokens: list[_Token], rng: RNG, expression: str):
        self.tokens = tokens
        self.i = 0
        self.rng = rng
        self.expression = expression
        self.parts: list[dict] = []

    def _peek(self) -> _Token:
        return self.tokens[self.i]

    def _next(self) -> _Token:
        tok = self.tokens[self.i]
        self.i += 1
        return tok

    def _expect(self, kind: str, value: str | None = None) -> _Token:
        tok = self._peek()
        if tok.kind != kind or (value is not None and tok.value != value):
            exp = f"{kind} {value!r}" if value else kind
            raise ExpressionError(
                f"Expected {exp} at position {tok.pos}, got {tok.kind} {tok.value!r}"
            )
        return self._next()

    def _accept(self, kind: str, value: str | None = None) -> _Token | None:
        tok = self._peek()
        if tok.kind == kind and (value is None or tok.value == value):
            return self._next()
        return None

    # --- grammar ---

    def parse(self) -> int:
        total = self._expression()
        if self._peek().kind != "end":
            tok = self._peek()
            raise ExpressionError(
                f"Unexpected token at position {tok.pos}: {tok.value!r}"
            )
        return total

    def _expression(self) -> int:
        left = self._term()
        while True:
            tok = self._peek()
            if tok.kind == "op" and tok.value in ("+", "-"):
                self._next()
                right = self._term()
                if tok.value == "+":
                    left = left + right
                else:
                    left = left - right
            else:
                break
        return left

    def _term(self) -> int:
        left = self._factor()
        while True:
            tok = self._peek()
            if tok.kind == "op" and tok.value in ("*", "/"):
                self._next()
                right = self._factor()
                if tok.value == "*":
                    left = left * right
                else:
                    if right == 0:
                        raise ExpressionError("Division by zero")
                    left = left // right
            else:
                break
        return left

    def _factor(self) -> int:
        tok = self._peek()
        if tok.kind == "op" and tok.value == "-":
            self._next()
            return -self._factor()
        if tok.kind == "op" and tok.value == "+":
            self._next()
            return self._factor()
        if tok.kind == "op" and tok.value == "(":
            self._next()
            val = self._expression()
            self._expect("op", ")")
            return val
        if tok.kind == "number":
            # Look ahead: is it a dice (number followed by dN)?
            self._next()
            if self._peek().kind == "dice":
                dice_tok = self._next()
                sides = int(dice_tok.value[1:])
                return self._roll_dice(int(tok.value), sides)
            return int(tok.value)
        if tok.kind == "dice":
            self._next()
            sides = int(tok.value[1:])
            return self._roll_dice(1, sides)
        raise ExpressionError(
            f"Unexpected token at position {tok.pos}: {tok.kind} {tok.value!r}"
        )

    # --- dice ---

    def _roll_dice(self, count: int, sides: int) -> int:
        if count <= 0:
            raise ExpressionError(f"Invalid dice count: {count}")
        if sides <= 0:
            raise ExpressionError(f"Invalid dice sides: {sides}")

        mode = "normal"   # normal | adv | dis
        keep_kind = None  # kh | kl
        keep_n = 0
        reroll_max = 0

        # collect modifiers
        while True:
            tok = self._peek()
            if tok.kind == "mod":
                self._next()
                mod = tok.value.lower()
                if mod in ("adv", "dis"):
                    mode = mod
                elif mod in ("kh", "kl"):
                    keep_kind = mod
                    num_tok = self._expect("number")
                    keep_n = int(num_tok.value)
                elif mod == "reroll":
                    num_tok = self._expect("number")
                    reroll_max = int(num_tok.value)
            else:
                break

        # roll
        rolls = [self.rng.randint(1, sides) for _ in range(count)]

        # adv / dis — roll extra dice, keep the best / worst
        extra_rolls: list[int] = []
        if mode == "adv":
            extra_rolls = [self.rng.randint(1, sides) for _ in range(count)]
            pairs = list(zip(rolls, extra_rolls))
            kept = [max(a, b) for a, b in pairs]
            all_rolls = rolls + extra_rolls
        elif mode == "dis":
            extra_rolls = [self.rng.randint(1, sides) for _ in range(count)]
            pairs = list(zip(rolls, extra_rolls))
            kept = [min(a, b) for a, b in pairs]
            all_rolls = rolls + extra_rolls
        else:
            kept = list(rolls)
            all_rolls = list(rolls)

        # reroll — one-shot: reroll dice ≤ reroll_max, no cascading
        if reroll_max > 0:
            rerolled = []
            for v in kept:
                if v <= reroll_max:
                    rerolled.append(self.rng.randint(1, sides))
                else:
                    rerolled.append(v)
            kept = rerolled

        # kh / kl
        if keep_kind == "kh":
            kept = sorted(kept, reverse=True)[:keep_n]
        elif keep_kind == "kl":
            kept = sorted(kept)[:keep_n]

        total = sum(kept)

        # record part for breakdown
        part = {
            "type": "dice",
            "count": count,
            "sides": sides,
            "rolls": all_rolls,
            "kept": kept,
            "total": total,
        }
        if mode != "normal":
            part["mode"] = mode
        if keep_kind:
            part["keep"] = f"{keep_kind}{keep_n}"
        if reroll_max > 0:
            part["reroll_max"] = reroll_max

        self.parts.append(part)
        return total


def _format_breakdown(parts: list[dict]) -> str:
    """Human-readable breakdown from parts."""
    if not parts:
        return ""
    chunks = []
    for p in parts:
        if p["type"] == "dice":
            rolls_s = ", ".join(str(r) for r in p["rolls"])
            kept_s = ", ".join(str(k) for k in p["kept"])
            label = f"{p['count']}d{p['sides']}"
            if p.get("mode") == "adv":
                label += " adv"
            elif p.get("mode") == "dis":
                label += " dis"
            if p.get("keep"):
                label += f" {p['keep']}"
            if p.get("reroll_max"):
                label += f" reroll{p['reroll_max']}"
            if p.get("mode") in ("adv", "dis"):
                # advantage: show pairs, then kept
                chunks.append(f"{label} [{rolls_s} → {kept_s}]")
            elif len(p["kept"]) != len(p["rolls"]):
                chunks.append(f"{label} [{rolls_s} → {kept_s}]")
            else:
                chunks.append(f"{label} [{rolls_s}]")
    return " + ".join(chunks)


# ---------- public API ----------

def evaluate(expression: str, rng: RNG) -> RollResult:
    """Parse and evaluate a dice expression.

    Returns RollResult. Raises ExpressionError on invalid input.
    """
    if not expression or not expression.strip():
        raise ExpressionError("Empty expression")
    tokens = _tokenize(expression)
    ev = _Evaluator(tokens, rng, expression)
    total = ev.parse()
    breakdown_dice = _format_breakdown(ev.parts)
    if breakdown_dice:
        breakdown = f"{breakdown_dice} = {total}"
    else:
        breakdown = f"{total}"
    return RollResult(
        total=total,
        expression=expression,
        breakdown=breakdown,
        parts=ev.parts,
        seed=rng.seed,
    )
