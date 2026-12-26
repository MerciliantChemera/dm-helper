"""Tests for the group module."""

from tests.helpers import make_app


def test_create_empty():
    app, _ = make_app()
    r = app.execute("group create goblin_pack")
    assert r.ok, r.error
    assert r.payload["group"]["id"] == "goblin_pack"
    assert r.payload["group"]["members"] == []


def test_create_with_members():
    app, _ = make_app()
    r = app.execute("group create goblin_pack 5*goblin wolf")
    assert r.ok, r.error
    members = r.payload["group"]["members"]
    by_ref = {m["ref"]: m["count"] for m in members}
    assert by_ref == {"goblin": 5, "wolf": 1}


def test_create_ref_forms():
    app, _ = make_app()
    r = app.execute("group create g 3*goblin goblin*2 player1")
    assert r.ok, r.error
    by_ref = {m["ref"]: m["count"] for m in r.payload["group"]["members"]}
    assert by_ref == {"goblin": 5, "player1": 1}


def test_create_duplicate_error():
    app, _ = make_app()
    app.execute("group create g goblin")
    r = app.execute("group create g wolf")
    assert not r.ok
    assert r.error["code"] == "invalid_args"


def test_create_force_overwrite():
    app, _ = make_app()
    app.execute("group create g goblin")
    r = app.execute("group create g wolf --force")
    assert r.ok
    r2 = app.execute("group show g")
    by_ref = {m["ref"]: m["count"] for m in r2.payload["group"]["members"]}
    assert by_ref == {"wolf": 1}


def test_add_member():
    app, _ = make_app()
    app.execute("group create g goblin")
    r = app.execute("group add g wolf --count 2")
    assert r.ok, r.error
    r2 = app.execute("group show g")
    by_ref = {m["ref"]: m["count"] for m in r2.payload["group"]["members"]}
    assert by_ref == {"goblin": 1, "wolf": 2}


def test_add_member_merges():
    app, _ = make_app()
    app.execute("group create g 5*goblin")
    app.execute("group add g 2*goblin")
    r = app.execute("group show g")
    by_ref = {m["ref"]: m["count"] for m in r.payload["group"]["members"]}
    assert by_ref == {"goblin": 7}


def test_remove_member_partial():
    app, _ = make_app()
    app.execute("group create g 5*goblin")
    r = app.execute("group remove g goblin --count 2")
    assert r.ok
    r2 = app.execute("group show g")
    by_ref = {m["ref"]: m["count"] for m in r2.payload["group"]["members"]}
    assert by_ref == {"goblin": 3}


def test_remove_member_all_default():
    app, _ = make_app()
    app.execute("group create g 3*goblin wolf")
    r = app.execute("group remove g goblin")
    assert r.ok
    r2 = app.execute("group show g")
    refs = [m["ref"] for m in r2.payload["group"]["members"]]
    assert refs == ["wolf"]


def test_remove_missing_member():
    app, _ = make_app()
    app.execute("group create g goblin")
    r = app.execute("group remove g wolf")
    assert not r.ok
    assert r.error["code"] == "not_found"


def test_remove_entire_last_copy():
    app, _ = make_app()
    app.execute("group create g 2*goblin")
    app.execute("group remove g goblin --count 2")
    r = app.execute("group show g")
    assert r.payload["group"]["members"] == []


def test_delete_requires_confirm():
    app, _ = make_app()
    app.execute("group create g goblin")
    r = app.execute("group delete g")
    assert not r.ok
    assert r.error["code"] == "invalid_args"
    r2 = app.execute("group delete g --confirm")
    assert r2.ok


def test_delete_missing():
    app, _ = make_app()
    r = app.execute("group delete g --confirm")
    assert not r.ok
    assert r.error["code"] == "not_found"


def test_duplicate():
    app, _ = make_app()
    app.execute("group create g1 3*goblin --name First")
    r = app.execute("group duplicate g1 g2")
    assert r.ok
    r2 = app.execute("group show g2")
    assert r2.ok
    assert r2.payload["group"]["name"] == "First"
    assert r2.payload["group"]["members"] == [{"ref": "goblin", "count": 3}]


def test_duplicate_with_new_name():
    app, _ = make_app()
    app.execute("group create g1 3*goblin --name First")
    app.execute('group duplicate g1 g2 --name "С призывом"')
    r = app.execute("group show g2")
    assert r.payload["group"]["name"] == "С призывом"


def test_list():
    app, _ = make_app()
    app.execute("group create g1 3*goblin --name Pack1")
    app.execute("group create g2 player1 --name Pack2")
    r = app.execute("group list")
    assert r.ok
    assert "g1" in r.text and "g2" in r.text
    assert "Pack1" in r.text


def test_list_empty():
    app, _ = make_app()
    r = app.execute("group list")
    assert r.ok
    assert "нет" in r.text.lower()


def test_show_missing():
    app, _ = make_app()
    r = app.execute("group show nonexistent")
    assert not r.ok
    assert r.error["code"] == "not_found"


def test_catalog_service_provided():
    app, _ = make_app()
    services = app.ctx.services
    assert services.has("catalog.groups")
    groups = services.require("catalog.groups")
    app.execute("group create g1 2*goblin")
    g = groups.get("g1")
    assert g is not None
    assert g["members"] == [{"ref": "goblin", "count": 2}]
