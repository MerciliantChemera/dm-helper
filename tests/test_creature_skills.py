"""Tests for creature skill management."""

from tests.helpers import make_app


def test_skill_add():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6 --ac 15")
    r = app.execute('creature skill add goblin "name=Крик;a=legendary;u=3;dc=13;d=20d4;t=psychic;tg=aoe" --bestiary')
    assert r.ok, r.error
    assert r.payload["skill"]["name"] == "Крик"
    assert r.payload["skill"]["action"] == "legendary"
    assert r.payload["skill"]["uses"] == 3
    assert r.payload["skill"]["save_dc"] == 13
    assert r.payload["skill"]["damage"] == "20d4"


def test_skill_add_duplicate_error():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6")
    app.execute('creature skill add goblin "name=Удар;a=action;atk=5;d=2d4+2" --bestiary')
    r = app.execute('creature skill add goblin "name=Удар;a=action;atk=5;d=2d4+2" --bestiary')
    assert not r.ok
    assert r.error["code"] == "invalid_args"


def test_skill_list():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6")
    app.execute('creature skill add goblin "name=Удар;a=action;atk=5;d=2d4+2" --bestiary')
    r = app.execute("creature skill list goblin --bestiary")
    assert r.ok
    assert len(r.payload["skills"]) == 1
    assert r.payload["skills"][0]["name"] == "Удар"


def test_skill_edit():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6")
    app.execute('creature skill add goblin "name=Удар;a=action;atk=5;d=2d4+2" --bestiary')
    r = app.execute('creature skill edit goblin "Удар" "d=3d4+3;atk=6" --bestiary')
    assert r.ok, r.error
    r2 = app.execute("creature skill list goblin --bestiary")
    skill = r2.payload["skills"][0]
    assert skill["damage"] == "3d4+3"
    assert skill["attack_bonus"] == 6


def test_skill_remove():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6")
    app.execute('creature skill add goblin "name=Удар;a=action;atk=5;d=2d4+2" --bestiary')
    app.execute('creature skill add goblin "name=Крик;a=legendary;u=3;d=20d4" --bestiary')
    r = app.execute('creature skill remove goblin "Удар" --bestiary')
    assert r.ok
    r2 = app.execute("creature skill list goblin --bestiary")
    assert len(r2.payload["skills"]) == 1
    assert r2.payload["skills"][0]["name"] == "Крик"


def test_skill_remove_missing():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6")
    r = app.execute('creature skill remove goblin "Несуществующий" --bestiary')
    assert not r.ok
    assert r.error["code"] == "not_found"


def test_skill_reset_character():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6 --ac 15")
    app.execute('creature skill add goblin "name=Удар;a=action;atk=5;d=2d4+2" --bestiary')
    app.execute("creature add goblin_2 --from-bestiary goblin")
    # override skills on character
    app.execute('creature skill add goblin_2 "name=Свой;d=1d4"')
    r = app.execute("creature skill list goblin_2")
    assert len(r.payload["skills"]) == 2  # inherited Удар + own Свой
    # reset
    app.execute("creature skill reset goblin_2")
    r2 = app.execute("creature skill list goblin_2")
    assert len(r2.payload["skills"]) == 1
    assert r2.payload["skills"][0]["name"] == "Удар"


def test_skill_reset_bestiary_error():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6")
    r = app.execute("creature skill reset goblin --bestiary")
    assert not r.ok


def test_skill_bad_action():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6")
    r = app.execute('creature skill add goblin "name=Крик;a=bogus;d=20d4" --bestiary')
    assert not r.ok


def test_skill_via_edit():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6")
    r = app.execute('creature edit goblin --bestiary --skill "name=Крик;a=legendary;u=3;dc=13;d=20d4"')
    assert r.ok, r.error
    r2 = app.execute("creature skill list goblin --bestiary")
    assert len(r2.payload["skills"]) == 1
