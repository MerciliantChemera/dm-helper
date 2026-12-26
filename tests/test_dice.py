"""Tests for the dice module."""

from tests.helpers import make_app


def test_roll_simple():
    app, _ = make_app()
    r = app.execute("dice roll 4d8")
    assert r.ok, r.error
    assert 4 <= r.payload["total"] <= 32
    assert r.payload["expression"] == "4d8"


def test_roll_with_mod():
    app, _ = make_app()
    r = app.execute("dice roll 4d6 --mod 3")
    assert r.ok
    assert 7 <= r.payload["total"] <= 27


def test_roll_seed_deterministic():
    app, _ = make_app()
    r1 = app.execute("dice roll d20 --seed 42")
    r2 = app.execute("dice roll d20 --seed 42")
    assert r1.ok and r2.ok
    assert r1.payload["total"] == r2.payload["total"]


def test_roll_advantage():
    app, _ = make_app()
    r = app.execute("dice roll d20 --adv --seed 1")
    assert r.ok
    assert len(r.payload["parts"][0]["rolls"]) == 2
    assert r.payload["parts"][0]["mode"] == "adv"


def test_roll_disadvantage():
    app, _ = make_app()
    r = app.execute("dice roll d20 --dis --seed 1")
    assert r.ok
    assert r.payload["parts"][0]["mode"] == "dis"


def test_roll_adv_on_non_d20_error():
    app, _ = make_app()
    r = app.execute("dice roll 4d6 --adv")
    assert not r.ok
    assert r.error["code"] == "invalid_args"


def test_roll_empty_error():
    app, _ = make_app()
    r = app.execute("dice roll")
    assert not r.ok


def test_roll_bad_notation():
    app, _ = make_app()
    r = app.execute("dice roll 4x8")
    assert not r.ok


def test_check_success():
    app, _ = make_app()
    r = app.execute("dice check 1 --seed 1")
    assert r.ok
    assert r.payload["success"] is True


def test_check_fail():
    app, _ = make_app()
    r = app.execute("dice check 30 --seed 1")
    assert r.ok
    assert r.payload["success"] is False


def test_save():
    app, _ = make_app()
    r = app.execute("dice save 10 --mod 5 --seed 1")
    assert r.ok
    assert "dc" in r.payload


def test_check_dc_invalid():
    app, _ = make_app()
    r = app.execute("dice check abc")
    assert not r.ok


def test_roll_seed_does_not_affect_session():
    app, _ = make_app()
    app.execute("seed 100")
    r1 = app.execute("dice roll d20")
    app.execute("seed 100")
    app.execute("dice roll d20 --seed 999")  # does not affect ctx.rng
    r2 = app.execute("dice roll d20")
    assert r1.payload["total"] == r2.payload["total"]


def test_dice_services_provided():
    app, _ = make_app()
    services = app.ctx.services
    assert services.has("dice.roll")
    assert services.has("dice.roll-d20")
    roll_d20 = services.require("dice.roll-d20")
    res = roll_d20(advantage=True, modifier=5)
    assert "total" in res and "kept" in res


def test_dice_service_roll():
    app, _ = make_app()
    services = app.ctx.services
    roll = services.require("dice.roll")
    r = roll("4d8")
    assert 4 <= r.total <= 32


def test_table_list_empty():
    app, _ = make_app()
    r = app.execute("dice table")
    assert r.ok


def test_table_roll(tmp_path=None):
    app, root = make_app()
    tables_dir = root / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    (tables_dir / "colors.json").write_text(
        '{"entries": [{"text": "Красный", "weight": 1}, '
        '{"text": "Синий", "weight": 1}]}',
        encoding="utf-8",
    )
    r = app.execute("dice table colors --seed 1")
    assert r.ok, r.error
    assert r.payload["result"]["text"] in ("Красный", "Синий")


def test_table_missing():
    app, _ = make_app()
    r = app.execute("dice table nonexistent")
    assert not r.ok
    assert r.error["code"] == "not_found"
