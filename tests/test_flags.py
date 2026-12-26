"""Tests for core.flags."""

from core.flags import parse_flags, flag_value, flag_truthy, flag_list


def test_positional_only():
    p, f = parse_flags(["a", "b", "c"], {})
    assert p == ["a", "b", "c"]
    assert f == {}


def test_bool_flag():
    p, f = parse_flags(["--adv", "add", "goblin"], {"adv": "bool"})
    assert p == ["add", "goblin"]
    assert f == {"adv": True}


def test_bool_flag_does_not_consume_next():
    p, f = parse_flags(["--bestiary", "add", "goblin"], {"bestiary": "bool"})
    assert p == ["add", "goblin"]
    assert f["bestiary"] is True


def test_str_flag_consumes_next():
    p, f = parse_flags(["--hp", "2d6", "goblin"], {"hp": "str"})
    assert p == ["goblin"]
    assert f == {"hp": "2d6"}


def test_int_flag():
    p, f = parse_flags(["--ac", "15"], {"ac": "int"})
    assert f == {"ac": 15}


def test_int_flag_invalid():
    try:
        parse_flags(["--ac", "abc"], {"ac": "int"})
        assert False, "should have raised"
    except Exception:
        pass


def test_equals_syntax():
    p, f = parse_flags(["--hp=2d6"], {"hp": "str"})
    assert f == {"hp": "2d6"}


def test_list_flag_accumulates():
    p, f = parse_flags(["--tag", "a", "--tag", "b", "--tag", "c"], {"tag": "list"})
    assert f == {"tag": ["a", "b", "c"]}


def test_list_flag_single():
    p, f = parse_flags(["--tag", "a"], {"tag": "list"})
    assert f == {"tag": "a"}


def test_end_of_flags():
    p, f = parse_flags(["--adv", "--", "--not-a-flag", "x"], {"adv": "bool"})
    assert f == {"adv": True}
    assert p == ["--not-a-flag", "x"]


def test_negative_number_positional():
    p, f = parse_flags(["-3"], {})
    assert p == ["-3"]
    assert f == {}


def test_unknown_flag_needs_value():
    # unknown flag not in schema, not in BASE_BOOL_FLAGS → needs value
    try:
        parse_flags(["--unknown"], {})
        assert False, "should have raised"
    except Exception:
        pass


def test_flag_truthy():
    assert flag_truthy({"a": True}, "a") is True
    assert flag_truthy({"a": False}, "a") is False
    assert flag_truthy({"a": "false"}, "a") is False
    assert flag_truthy({"a": "yes"}, "a") is True
    assert flag_truthy({}, "missing") is False
    assert flag_truthy({}, "missing", default=True) is True


def test_flag_list():
    assert flag_list({"a": ["x", "y"]}, "a") == ["x", "y"]
    assert flag_list({"a": "x"}, "a") == ["x"]
    assert flag_list({}, "a") == []


def test_flag_value():
    assert flag_value({"a": "x"}, "a") == "x"
    assert flag_value({"a": ["x", "y"]}, "a") == "y"
    assert flag_value({}, "a", default="z") == "z"
