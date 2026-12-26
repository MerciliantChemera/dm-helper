"""Tests for core.expression."""

from core.expression import evaluate
from core.errors import ExpressionError
from core.rng import RNG


def test_dice_simple():
    r = evaluate("4d8", RNG(42))
    assert 4 <= r.total <= 32, f"4d8 out of range: {r.total}"
    assert len(r.parts) == 1
    assert r.parts[0]["count"] == 4
    assert r.parts[0]["sides"] == 8
    assert len(r.parts[0]["rolls"]) == 4


def test_dice_deterministic():
    r1 = evaluate("4d8", RNG(42))
    r2 = evaluate("4d8", RNG(42))
    assert r1.total == r2.total
    assert r1.parts[0]["rolls"] == r2.parts[0]["rolls"]


def test_single_die():
    r = evaluate("d20", RNG(1))
    assert 1 <= r.total <= 20


def test_modifier_plus():
    r = evaluate("4d6+3", RNG(1))
    assert r.total >= 7  # 4d6 min=4 + 3


def test_modifier_minus():
    r = evaluate("4d6-3", RNG(1))
    assert r.total >= 1  # 4d6 min=4 - 3


def test_keep_highest():
    r = evaluate("4d6kh3", RNG(42))
    assert 3 <= r.total <= 18
    assert len(r.parts[0]["kept"]) == 3


def test_keep_lowest():
    r = evaluate("2d20kl1", RNG(42))
    assert 1 <= r.total <= 20
    assert len(r.parts[0]["kept"]) == 1


def test_advantage():
    r = evaluate("d20adv", RNG(42))
    assert 1 <= r.total <= 20
    assert r.parts[0]["mode"] == "adv"
    # 2 dice rolled, 1 kept
    assert len(r.parts[0]["rolls"]) == 2
    assert len(r.parts[0]["kept"]) == 1
    # kept must be >= both rolls (kept is max)
    assert r.parts[0]["kept"][0] == max(r.parts[0]["rolls"])


def test_disadvantage():
    r = evaluate("d20dis", RNG(42))
    assert r.parts[0]["mode"] == "dis"
    assert r.parts[0]["kept"][0] == min(r.parts[0]["rolls"])


def test_expression_with_multiple_terms():
    r = evaluate("4d8 + d12adv - 3", RNG(42))
    assert len(r.parts) == 2
    assert r.parts[0]["count"] == 4
    assert r.parts[0]["sides"] == 8
    assert r.parts[1]["mode"] == "adv"


def test_parentheses():
    r = evaluate("(2d6+3)*2", RNG(42))
    # (2d6 + 3) * 2 → range [10, 30]
    assert 10 <= r.total <= 30


def test_unary_minus():
    r = evaluate("-3 + 4d6", RNG(42))
    assert r.total >= 1  # 4d6 min=4 - 3


def test_reroll_ones_once():
    # roll 4d6reroll1 many times with different seeds — 1s should not appear
    # in kept (unless rerolled to 1)
    for seed in range(1, 20):
        r = evaluate("4d6reroll1", RNG(seed))
        # at least verify total is reasonable and no error
        assert 4 <= r.total <= 24
    # structural check: 1d2reroll1 — 1 can only appear if rerolled to 1
    r = evaluate("1d2reroll1", RNG(1))
    assert 1 <= r.total <= 2


def test_empty_expression():
    try:
        evaluate("", RNG(1))
        assert False, "should have raised"
    except ExpressionError:
        pass


def test_bad_expression():
    for bad in ("4x8", "4d", "(4d8", "4d8)", "d"):
        try:
            evaluate(bad, RNG(1))
            assert False, f"should have raised for {bad!r}"
        except ExpressionError:
            pass


def test_division_by_zero():
    try:
        evaluate("1/0", RNG(1))
        assert False, "should have raised"
    except ExpressionError:
        pass
