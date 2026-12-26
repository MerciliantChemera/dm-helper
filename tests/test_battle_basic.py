"""Tests for battle module basic scenarios."""

from tests.helpers import make_app


def _setup(app):
    """Add a bestiary goblin and a player, then start a battle."""
    app.execute("creature add goblin --bestiary --hp 10 --ac 15 --cr 1/4")
    app.execute("creature add player1 --hp 30 --ac 15 --name Торин --type player")


def test_battle_start_and_status():
    app, _ = make_app()
    _setup(app)
    r = app.execute("battle start player1 goblin")
    assert r.ok, r.error
    assert r.payload["battle_id"] == "battle"
    assert len(r.payload["combatants"]) == 2
    ids = {c["id"] for c in r.payload["combatants"]}
    assert ids == {"player1", "goblin"}
    assert r.payload["current_turn"] is not None


def test_battle_start_existing_error():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1 goblin")
    r = app.execute("battle start player1 goblin")
    assert not r.ok
    assert r.error["code"] == "invalid_args"


def test_battle_start_force_overwrites():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1 goblin")
    r = app.execute("battle start player1 goblin --force")
    assert r.ok, r.error


def test_battle_start_with_explicit_init():
    app, _ = make_app()
    _setup(app)
    r = app.execute("battle start player1:20 goblin:5")
    assert r.ok, r.error
    by_id = {c["id"]: c for c in r.payload["combatants"]}
    assert by_id["player1"]["init"] == 20
    assert by_id["goblin"]["init"] == 5


def test_battle_multiple_ids():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1 goblin --id fight_1")
    app.execute("battle start player1 goblin --id fight_2")
    r1 = app.execute("battle status --id fight_1")
    r2 = app.execute("battle status --id fight_2")
    assert r1.ok and r2.ok
    assert r1.payload["battle_id"] == "fight_1"
    assert r2.payload["battle_id"] == "fight_2"


def test_battle_add_after_start():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1")
    r = app.execute("battle add goblin")
    assert r.ok, r.error
    r2 = app.execute("battle status")
    assert len(r2.payload["combatants"]) == 2


def test_battle_add_with_flags():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1")
    r = app.execute('battle add wolf --hp 26 --ac 13 --name "Серый Волк" --init 10')
    assert r.ok, r.error
    c = r.payload["combatant"]
    assert c["name"] == "Серый Волк"
    assert c["hp"] == 26
    assert c["ac"] == 13
    assert c["init"] == 10


def test_battle_damage_and_hp():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1 goblin:10")
    r = app.execute("battle damage goblin 4")
    assert r.ok, r.error
    assert r.payload["hp"] == 6
    r2 = app.execute("battle hp goblin")
    assert r2.payload["hp"] == 6


def test_battle_damage_with_temp_hp():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1 goblin:10")
    app.execute("battle temp goblin 5")
    r = app.execute("battle damage goblin 8")
    assert r.ok
    assert r.payload["absorbed_by_temp"] == 5
    assert r.payload["hp"] == 7  # 10 - 3 = 7


def test_battle_damage_defeats():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1 goblin:10")
    r = app.execute("battle damage goblin 100")
    assert r.ok
    assert r.payload["defeated"] is True
    assert r.payload["hp"] == 0


def test_battle_heal():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1 goblin:10")
    app.execute("battle damage goblin 5")
    r = app.execute("battle heal goblin 3")
    assert r.ok
    assert r.payload["hp"] == 8


def test_battle_heal_cap():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1 goblin:10")
    r = app.execute("battle heal goblin 100")
    assert r.ok
    assert r.payload["hp"] == 10  # capped at max_hp


def test_battle_next():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1:20 goblin:10")
    # current turn = player1
    r0 = app.execute("battle turn")
    assert r0.payload["turn"]["id"] == "player1"
    r1 = app.execute("battle next")
    assert r1.payload["turn"]["id"] == "goblin"
    r2 = app.execute("battle next")
    assert r2.payload["round"] == 2  # wrapped around
    assert r2.payload["turn"]["id"] == "player1"


def test_battle_next_skips_defeated():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1:20 goblin:10")
    app.execute("battle defeat goblin")
    r = app.execute("battle next")
    # goblin is defeated, so next after player1 skips goblin and wraps to player1 (new round)
    assert r.payload["turn"]["id"] == "player1"
    assert r.payload["round"] == 2


def test_battle_condition_add_remove():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1 goblin:10")
    r = app.execute("battle condition add goblin poisoned --duration 3")
    assert r.ok
    assert r.payload["condition"]["name"] == "poisoned"
    assert r.payload["condition"]["duration"] == 3
    r2 = app.execute("battle condition remove goblin poisoned")
    assert r2.ok
    r3 = app.execute("battle status")
    goblin = next(c for c in r3.payload["combatants"] if c["id"] == "goblin")
    assert goblin["conditions"] == []


def test_battle_init_value():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1:5 goblin:10")
    r = app.execute("battle init player1 --value 20")
    assert r.ok
    assert r.payload["init"] == 20


def test_battle_init_roll():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1 goblin")
    r = app.execute("battle init player1 --mod 2")
    assert r.ok
    assert 3 <= r.payload["init"] <= 22


def test_battle_end_deletes_file():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1 goblin")
    r = app.execute("battle end")
    assert r.ok
    # subsequent status should fail
    r2 = app.execute("battle status")
    assert not r2.ok
    assert r2.error["code"] == "not_found"


def test_battle_status_no_battle():
    app, _ = make_app()
    r = app.execute("battle status")
    assert not r.ok
    assert r.error["code"] == "not_found"


def test_battle_remove():
    app, _ = make_app()
    _setup(app)
    app.execute("battle start player1 goblin:10")
    r = app.execute("battle remove goblin")
    assert r.ok
    r2 = app.execute("battle status")
    assert len(r2.payload["combatants"]) == 1

def test_battle_start_rejects_dead_player():
    app, _ = make_app()
    app.execute("creature add player1 --hp 0 --ac 15 --type player")
    r = app.execute("battle start player1")
    assert not r.ok
    assert r.error["code"] == "invalid_args"


def test_battle_start_rejects_dead_character():
    app, _ = make_app()
    app.execute("creature add wolf --hp 0 --ac 13")
    r = app.execute("battle start wolf")
    assert not r.ok
    assert r.error["code"] == "invalid_args"


def test_battle_add_rejects_dead_character():
    app, _ = make_app()
    app.execute("creature add player1 --hp 30 --ac 15 --type player")
    app.execute("battle start player1")
    app.execute("creature add wolf --hp 0 --ac 13")
    r = app.execute("battle add wolf")
    assert not r.ok
    assert r.error["code"] == "invalid_args"


def test_battle_bestiary_not_checked():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 10 --ac 15")
    # goblin from bestiary — no hp check even if template says hp 0
    r = app.execute("battle start goblin")
    assert r.ok, r.error


def test_battle_end_syncs_defeated():
    app, _ = make_app()
    app.execute("creature add player1 --hp 30 --ac 15 --type player")
    app.execute("battle start player1")
    app.execute("battle damage player1 100")  # hp -> 0
    r = app.execute("battle end")
    assert r.ok
    assert "player1" in r.payload["synced"]
    # player1 hp in file = 0
    r2 = app.execute("creature show player1")
    assert r2.payload["creature"]["hp"] == 0


def test_battle_end_syncs_both_survivors_and_defeated():
    app, _ = make_app()
    app.execute("creature add player1 --hp 30 --ac 15 --type player")
    app.execute("creature add wolf --hp 20 --ac 13")
    app.execute("battle start player1 wolf")
    app.execute("battle damage wolf 100")
    r = app.execute("battle end")
    assert r.ok
    assert "player1" in r.payload["synced"]
    assert "wolf" in r.payload["synced"]


def test_battle_end_no_sync():
    app, _ = make_app()
    app.execute("creature add player1 --hp 30 --ac 15 --type player")
    app.execute("battle start player1")
    app.execute("battle damage player1 5")
    r = app.execute("battle end --no-sync")
    assert r.ok
    assert r.payload["synced"] == []
    r2 = app.execute("creature show player1")
    assert r2.payload["creature"]["hp"] == 30  # не изменился


def test_battle_end_bestiary_not_synced():
    app, _ = make_app()
    app.execute("creature add player1 --hp 30 --ac 15 --type player")
    app.execute("creature add goblin --bestiary --hp 10 --ac 15")
    app.execute("battle start player1 goblin:5")
    r = app.execute("battle end")
    assert r.ok
    assert "goblin" not in r.payload["synced"]
    assert "player1" in r.payload["synced"]


def test_battle_add_duplicate_concrete_error():
    app, _ = make_app()
    app.execute("creature add player1 --hp 30 --ac 15 --type player")
    app.execute("battle start player1")
    r = app.execute("battle add player1")
    assert not r.ok
    assert r.error["code"] == "invalid_args"


def test_battle_start_duplicate_concrete_error():
    app, _ = make_app()
    app.execute("creature add player1 --hp 30 --ac 15 --type player")
    r = app.execute("battle start player1 player1")
    assert not r.ok
    assert r.error["code"] == "invalid_args"


def test_battle_start_multiple_concrete_error():
    app, _ = make_app()
    app.execute("creature add player1 --hp 30 --ac 15 --type player")
    r = app.execute("battle start 2*player1")
    assert not r.ok
    assert r.error["code"] == "invalid_args"


def test_battle_start_multiple_bestiary_ok():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 10 --ac 15")
    r = app.execute("battle start 3*goblin")
    assert r.ok, r.error
    assert len(r.payload["combatants"]) == 3


def test_battle_start_flags():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d4+4 --ac 10")
    r = app.execute("battle start goblin --hp 40+2d12")
    assert r.ok, r.error
    c = r.payload["combatants"][0]
    assert c["hp"] == c["max_hp"], f"hp={c['hp']} max_hp={c['max_hp']}"
    assert c["hp"] >= 41, f"hp={c['hp']} (40 + 2d12 min = 42)"


def test_battle_edit_multi():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 10 --ac 10")
    app.execute("battle start 3*goblin")
    r = app.execute("battle edit goblin* --hp 1 --ac 8")
    assert r.ok
    for c in r.payload["combatants"]:
        assert c["hp"] == 1 and c["ac"] == 8


def test_battle_edit_selector_enemy():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 10 --ac 10")
    app.execute("creature add player1 --hp 20 --ac 12 --type player")
    app.execute("battle start player1 goblin")
    r = app.execute("battle edit enemy --temp-hp 3")
    assert r.ok
    assert len(r.payload["combatants"]) == 1
    assert r.payload["combatants"][0]["type"] == "enemy"


def test_group_source_and_skip():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 10 --ac 10")
    app.execute("creature add player1 --hp 20 --ac 12 --type player")
    app.execute("group create party player1")
    app.execute("group create pack 2*goblin")
    app.execute("battle start player1")
    r = app.execute("battle add @party")
    assert r.ok
    assert r.payload["combatants"] == []
    assert r.payload["skipped"]
    r2 = app.execute("battle add @pack")
    assert r2.ok and len(r2.payload["added"]) == 2
