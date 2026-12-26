"""Tests for help system."""

from tests.helpers import make_app


def test_help_global():
    app, _ = make_app()
    r = app.execute("help")
    assert r.ok
    assert "creature" in r.text
    assert "help" in r.text


def test_help_module():
    app, _ = make_app()
    r = app.execute("help creature")
    assert r.ok
    assert r.kind == "help_module"
    assert "CRUD" in r.text  # summary from lang/ru.json
    assert "add" in r.text


def test_help_action():
    app, _ = make_app()
    r = app.execute("help creature add")
    assert r.ok
    assert r.kind == "help_action"
    assert "id существа" in r.text or "id" in r.text.lower()


def test_help_subaction():
    app, _ = make_app()
    r = app.execute("help creature skill")
    assert r.ok
    assert r.kind == "help_action"
    # should list subactions
    assert "add" in r.text
    assert "edit" in r.text
    assert "remove" in r.text
    assert "list" in r.text
    assert "reset" in r.text


def test_help_subaction_detail():
    app, _ = make_app()
    r = app.execute("help creature skill add")
    assert r.ok
    assert r.kind == "help_subaction"
    assert "skill_kv" in r.text or "Поля навыка" in r.text


def test_help_unknown_module():
    app, _ = make_app()
    r = app.execute("help nonexistent")
    assert not r.ok
    assert r.error["code"] == "unknown_module"


def test_help_unknown_action():
    app, _ = make_app()
    r = app.execute("help creature nonexistent_action")
    assert not r.ok
    assert r.error["code"] == "unknown_action"


def test_help_unknown_subaction():
    app, _ = make_app()
    r = app.execute("help creature skill nonexistent")
    assert not r.ok
    assert r.error["code"] == "unknown_action"


def test_question_mark_alias():
    app, _ = make_app()
    r = app.execute("?")
    assert r.ok
    assert r.kind == "help_global"
