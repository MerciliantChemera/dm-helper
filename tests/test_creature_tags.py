"""Tests for creature tags (add / remove / replace)."""

from tests.helpers import make_app


def test_tag_add_flag():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6 --tag goblinoid --tag ambush")
    r = app.execute("creature show goblin --bestiary")
    assert set(r.payload["creature"]["tags"]) == {"goblinoid", "ambush"}


def test_tag_add_comma():
    app, _ = make_app()
    app.execute('creature add goblin --bestiary --hp 2d6 --tag "goblinoid, ambush"')
    r = app.execute("creature show goblin --bestiary")
    assert set(r.payload["creature"]["tags"]) == {"goblinoid", "ambush"}


def test_tag_rm():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6 --tag goblinoid --tag ambush")
    r = app.execute("creature edit goblin --bestiary --tag-rm ambush")
    assert r.ok
    r2 = app.execute("creature show goblin --bestiary")
    assert r2.payload["creature"]["tags"] == ["goblinoid"]


def test_tags_replace():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6 --tag old")
    r = app.execute('creature edit goblin --bestiary --tags "new1,new2"')
    assert r.ok
    r2 = app.execute("creature show goblin --bestiary")
    assert set(r2.payload["creature"]["tags"]) == {"new1", "new2"}


def test_tags_clear():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6 --tag old")
    app.execute('creature edit goblin --bestiary --tags ""')
    r = app.execute("creature show goblin --bestiary")
    assert r.payload["creature"]["tags"] == []


def test_tag_command():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6")
    r = app.execute('creature tag goblin "золотая орда" --bestiary')
    assert r.ok
    r2 = app.execute("creature show goblin --bestiary")
    assert "золотая орда" in r2.payload["creature"]["tags"]


def test_untag_command():
    app, _ = make_app()
    app.execute('creature add goblin --bestiary --hp 2d6 --tag "золотая орда"')
    r = app.execute('creature untag goblin "золотая орда" --bestiary')
    assert r.ok
    r2 = app.execute("creature show goblin --bestiary")
    assert r2.payload["creature"]["tags"] == []


def test_tag_add_duplicate_no_error():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6 --tag a")
    r = app.execute("creature edit goblin --bestiary --tag a")
    assert r.ok  # no error, just no change


def test_terrain_add_rm_replace():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6 --terrain forest")
    app.execute("creature edit goblin --bestiary --terrain hills")
    r = app.execute("creature show goblin --bestiary")
    assert set(r.payload["creature"]["terrain"]) == {"forest", "hills"}
    app.execute("creature edit goblin --bestiary --terrain-rm forest")
    r = app.execute("creature show goblin --bestiary")
    assert r.payload["creature"]["terrain"] == ["hills"]
    app.execute('creature edit goblin --bestiary --terrains "swamp,desert"')
    r = app.execute("creature show goblin --bestiary")
    assert set(r.payload["creature"]["terrain"]) == {"swamp", "desert"}
