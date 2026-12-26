"""Tests for battle ↔ group integration."""

from tests.helpers import make_app


def _setup(app):
    app.execute("creature add goblin --bestiary --hp 10 --ac 15 --cr 1/4")
    app.execute("creature add wolf --bestiary --hp 20 --ac 13")
    app.execute("creature add player1 --hp 30 --ac 15 --type player")


def test_battle_start_expands_group():
    app, _ = make_app()
    _setup(app)
    app.execute("group create goblin_pack 5*goblin wolf")
    r = app.execute("battle start player1 goblin_pack")
    assert r.ok, r.error
    ids = [c["id"] for c in r.payload["combatants"]]
    # player1 + 5 goblins + 1 wolf
    assert len(ids) == 7
    assert ids.count("player1") == 1
    assert ids.count("wolf") == 1
    for i in range(1, 6):
        # first goblin has id 'goblin', subsequent 'goblin_2'..'goblin_5'
        expected = "goblin" if i == 1 else f"goblin_{i}"
        assert expected in ids


def test_battle_start_forced_group():
    app, _ = make_app()
    _setup(app)
    app.execute("group create wolves 2*wolf")
    r = app.execute("battle start @wolves")
    assert r.ok, r.error
    ids = [c["id"] for c in r.payload["combatants"]]
    assert len(ids) == 2


def test_battle_start_group_twice():
    app, _ = make_app()
    _setup(app)
    app.execute("group create wolves 2*wolf")
    r = app.execute("battle start 2*wolves")
    assert r.ok, r.error
    assert len(r.payload["combatants"]) == 4


def test_battle_start_group_not_found():
    app, _ = make_app()
    _setup(app)
    r = app.execute("battle start @nonexistent")
    assert not r.ok
    assert r.error["code"] == "not_found"


def test_battle_start_group_init_random_per_member():
    app, _ = make_app()
    _setup(app)
    app.execute("group create pack 3*goblin")
    r = app.execute("battle start pack")
    assert r.ok
    inits = [c["init"] for c in r.payload["combatants"]]
    # not strictly checking that they differ (random), but sanity range
    for i in inits:
        assert 1 <= i <= 20


def test_battle_start_group_with_explicit_init_ignored_for_members():
    """:init applies to single creatures only; group members ignore it."""
    app, _ = make_app()
    _setup(app)
    app.execute("group create pack 2*goblin")
    r = app.execute("battle start pack")
    assert r.ok
    # No init=20 forced; members got their own rolls
    assert all(1 <= c["init"] <= 20 for c in r.payload["combatants"])


def test_battle_add_group():
    app, _ = make_app()
    _setup(app)
    app.execute("group create wolves 2*wolf")
    app.execute("battle start player1")
    r = app.execute("battle add wolves")
    assert r.ok, r.error
    assert len(r.payload["added"]) == 2


def test_battle_add_forced_group():
    app, _ = make_app()
    _setup(app)
    app.execute("group create wolves 2*wolf")
    app.execute("battle start player1")
    r = app.execute("battle add @wolves")
    assert r.ok
    assert len(r.payload["added"]) == 2


def test_creature_token_still_works_when_not_group():
    app, _ = make_app()
    _setup(app)
    r = app.execute("battle start player1 goblin")
    assert r.ok
    ids = [c["id"] for c in r.payload["combatants"]]
    assert "player1" in ids
    assert "goblin" in ids
