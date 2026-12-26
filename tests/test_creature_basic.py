"""Tests for creature basic CRUD."""

from tests.helpers import make_app


def test_add_bestiary():
    app, _ = make_app()
    r = app.execute("creature add goblin --bestiary --name Гоблин --hp 2d6 --ac 15 --cr 1/4 --creature-type humanoid --size small")
    assert r.ok, r.error
    assert r.payload["catalog"] == "bestiary"
    assert r.payload["creature"]["name"] == "Гоблин"
    assert r.payload["creature"]["hp"] == "2d6"  # formula preserved in bestiary
    assert r.payload["creature"]["cr"] == "1/4"
    assert r.payload["creature"]["creature_type"] == "humanoid"
    assert r.payload["creature"]["size"] == "small"


def test_add_character_from_bestiary():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --name Гоблин --hp 2d6 --ac 15 --cr 1/4")
    r = app.execute("creature add goblin_2 --from-bestiary goblin --name Разведчик")
    assert r.ok, r.error
    assert r.payload["catalog"] == "character"
    assert r.payload["creature"]["bestiary_ref"] == "goblin"
    assert r.payload["creature"]["name"] == "Разведчик"
    # hp rolled from formula — number
    hp = r.payload["creature"]["hp"]
    assert isinstance(hp, int)
    assert 2 <= hp <= 12  # 2d6


def test_add_character_directly():
    app, _ = make_app()
    r = app.execute("creature add wolf --hp 26 --ac 13 --name Волк --type enemy")
    assert r.ok, r.error
    assert r.payload["catalog"] == "character"
    assert r.payload["creature"]["hp"] == 26
    assert r.payload["creature"]["max_hp"] == 26
    assert r.payload["creature"]["bestiary_ref"] is None


def test_add_duplicate_error():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --hp 2d6")
    r = app.execute("creature add goblin --bestiary --hp 2d6")
    assert not r.ok
    assert r.error["code"] == "invalid_args"


def test_add_force_overwrites():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --name Первый --hp 2d6")
    r = app.execute("creature add goblin --bestiary --name Второй --hp 2d6 --force")
    assert r.ok, r.error
    assert r.payload["creature"]["name"] == "Второй"


def test_show_bestiary():
    app, _ = make_app()
    app.execute("creature add goblin --bestiary --name Гоблин --hp 2d6 --ac 15 --cr 1/4")
    r = app.execute("creature show goblin --bestiary")
    assert r.ok, r.error
    assert r.payload["catalog"] == "bestiary"
    assert r.payload["creature"]["name"] == "Гоблин"
    assert "Гоблин" in r.text


def test_show_missing():
    app, _ = make_app()
    r = app.execute("creature show nonexistent")
    assert not r.ok
    assert r.error["code"] == "not_found"


def test_edit_field():
    app, _ = make_app()
    app.execute("creature add wolf --hp 26 --ac 13 --name Волк")
    r = app.execute('creature edit wolf --ac 14 --name "Большой Волк"')
    assert r.ok, r.error
    r2 = app.execute("creature show wolf")
    assert r2.payload["creature"]["ac"] == 14
    assert r2.payload["creature"]["name"] == "Большой Волк"


def test_edit_missing():
    app, _ = make_app()
    r = app.execute("creature edit ghost --name Призрак")
    assert not r.ok
    assert r.error["code"] == "not_found"


def test_remove_requires_confirm():
    app, _ = make_app()
    app.execute("creature add wolf --hp 26 --ac 13")
    r = app.execute("creature remove wolf")
    assert not r.ok
    assert r.error["code"] == "invalid_args"


def test_remove_with_confirm():
    app, _ = make_app()
    app.execute("creature add wolf --hp 26 --ac 13")
    r = app.execute("creature remove wolf --confirm")
    assert r.ok
    r2 = app.execute("creature show wolf")
    assert not r2.ok


def test_list_empty():
    app, _ = make_app()
    r = app.execute("creature list")
    assert r.ok
    assert "пусто" in r.text.lower()


def test_list_with_entries():
    app, _ = make_app()
    app.execute("creature add wolf --hp 26 --ac 13 --name Волк")
    app.execute("creature add bear --hp 34 --ac 12 --name Медведь")
    r = app.execute("creature list")
    assert r.ok
    assert "wolf" in r.text
    assert "bear" in r.text


def test_from_bestiary_missing():
    app, _ = make_app()
    r = app.execute("creature add x --from-bestiary nonexistent")
    assert not r.ok
    assert r.error["code"] == "not_found"

def test_creature_list_limit():
    app, _ = make_app()
    for i in range(5):
        app.execute(f"creature add cr{i} --hp 10 --ac 10 --name Cr{i}")
    r = app.execute("creature list --limit 2")
    assert r.ok
    assert r.payload["shown"] == 2
    assert r.payload["total"] == 5
    assert r.payload["has_more"] is True
    assert len(r.payload["items"]) == 2


def test_creature_list_offset():
    app, _ = make_app()
    for i in range(5):
        app.execute(f"creature add cr{i} --hp 10 --ac 10 --name Cr{i}")
    r = app.execute("creature list --offset 3 --limit 10")
    assert r.ok
    assert r.payload["offset"] == 3
    assert len(r.payload["items"]) == 2
    assert r.payload["has_more"] is False


def test_creature_list_all():
    app, _ = make_app()
    for i in range(5):
        app.execute(f"creature add cr{i} --hp 10 --ac 10 --name Cr{i}")
    r = app.execute("creature list --all")
    assert r.ok
    assert len(r.payload["items"]) == 5
    assert r.payload["has_more"] is False


def test_creature_list_count():
    app, _ = make_app()
    for i in range(3):
        app.execute(f"creature add cr{i} --hp 10 --ac 10 --name Cr{i}")
    r = app.execute("creature list --count")
    assert r.ok
    assert r.payload["total"] == 3
    assert r.kind == "creature_list_count"


def test_creature_list_json():
    app, _ = make_app()
    app.execute("creature add cr --hp 10 --ac 10 --name Cr")
    r = app.execute("creature list --json")
    assert r.ok
    assert r.kind == "json"
    assert '"items"' in r.text
