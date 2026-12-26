"""Tests for character inheritance from bestiary."""

from tests.helpers import make_app


def _setup_goblin(app):
    """Goblin in bestiary with tags and skills."""
    app.execute(
        "creature add goblin --bestiary --name Гоблин --hp 2d6 --ac 15 "
        "--cr 1/4 --creature-type humanoid --size small "
        "--terrain forest --terrain hills --tag goblinoid"
    )
    app.execute('creature skill add goblin "name=Удар;a=action;atk=5;d=2d4+2" --bestiary')


def test_inheritance_inherits_tags():
    app, _ = make_app()
    _setup_goblin(app)
    app.execute("creature add goblin_2 --from-bestiary goblin")
    r = app.execute("creature show goblin_2")
    assert "goblinoid" in r.payload["creature"]["tags"]


def test_inheritance_inherits_skills():
    app, _ = make_app()
    _setup_goblin(app)
    app.execute("creature add goblin_2 --from-bestiary goblin")
    r = app.execute("creature skill list goblin_2")
    assert any(s["name"] == "Удар" for s in r.payload["skills"])


def test_inheritance_override_tags():
    app, _ = make_app()
    _setup_goblin(app)
    app.execute("creature add goblin_2 --from-bestiary goblin")
    app.execute("creature edit goblin_2 --tags own_tag")
    r = app.execute("creature show goblin_2")
    assert r.payload["creature"]["tags"] == ["own_tag"]
    assert "goblinoid" not in r.payload["creature"]["tags"]


def test_inheritance_override_skills():
    app, _ = make_app()
    _setup_goblin(app)
    app.execute("creature add goblin_2 --from-bestiary goblin")
    app.execute('creature skill add goblin_2 "name=Крик;a=legendary;d=20d4"')
    r = app.execute("creature skill list goblin_2")
    assert len(r.payload["skills"]) == 2  # inherited Удар + own Крик


def test_inheritance_reset_restores():
    app, _ = make_app()
    _setup_goblin(app)
    app.execute("creature add goblin_2 --from-bestiary goblin")
    app.execute('creature skill add goblin_2 "name=Крик;d=20d4"')
    app.execute("creature skill reset goblin_2")
    r = app.execute("creature skill list goblin_2")
    assert [s["name"] for s in r.payload["skills"]] == ["Удар"]


def test_inheritance_no_ref():
    app, _ = make_app()
    app.execute("creature add wolf --hp 26 --ac 13")
    r = app.execute("creature show wolf")
    assert r.payload["creature"]["tags"] == []
    assert r.payload["creature"].get("skills", []) == []


def test_link_missing_bestiary_error():
    app, _ = make_app()
    app.execute("creature add wolf --hp 26 --ac 13")
    r = app.execute("creature link wolf nonexistent_bestiary")
    assert not r.ok
    assert r.error["code"] == "not_found"


def test_inheritance_ref_to_missing_bestiary():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6 --ac 15")
    app.execute("creature add goblin_2 --from-bestiary goblin")
    app.execute("creature remove goblin --bestiary --confirm")
    # bestiary удалён, но character остался с bestiary_ref → наследование не работает, но show не падает
    r = app.execute("creature show goblin_2")
    assert r.ok
    assert r.payload["creature"]["bestiary_ref"] == "goblin"
    assert r.payload["creature"]["tags"] == []
    assert r.payload["creature"].get("skills", []) == []


def test_reroll_hp():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6 --ac 15")
    app.execute("creature add goblin_2 --from-bestiary goblin")
    r = app.execute("creature reroll-hp goblin_2")
    assert r.ok, r.error
    hp = r.payload["hp"]
    assert 2 <= hp <= 12


def test_reroll_hp_no_ref_error():
    app, _ = make_app()
    app.execute("creature add wolf --hp 26 --ac 13")
    r = app.execute("creature reroll-hp wolf")
    assert not r.ok
    assert r.error["code"] == "invalid_args"


def test_reroll_hp_keep_ratio():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 20 --ac 15")
    app.execute("creature add goblin_2 --from-bestiary goblin")
    # set hp to half
    app.execute("creature edit goblin_2 --hp 10")
    r = app.execute("creature reroll-hp goblin_2 --keep-ratio")
    assert r.ok, r.error
    # 20 is fixed formula → new max 20, ratio 0.5 → hp 10
    assert r.payload["max_hp"] == 20
    assert r.payload["hp"] == 10
