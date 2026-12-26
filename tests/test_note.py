"""Tests for the note module."""

from tests.helpers import make_app


def test_note_add_and_show():
    app, _ = make_app()
    r = app.execute('note add player1 "Ликанотропия крысы." --title "Ликантропия"')
    assert r.ok, r.error
    fid = r.payload["fact"]["id"]
    assert fid.startswith("f_")
    assert r.payload["fact"]["subject"] == "player1"
    assert r.payload["fact"]["title"] == "Ликантропия"
    assert r.payload["fact"]["pinned"] is False

    r2 = app.execute(f"note show {fid}")
    assert r2.ok
    assert r2.payload["fact"]["text"] == "Ликанотропия крысы."


def test_note_pin():
    app, _ = make_app()
    r = app.execute('note add player1 "test" --pin')
    assert r.ok
    assert r.payload["fact"]["pinned"] is True


def test_note_list():
    app, _ = make_app()
    app.execute('note add player1 "a"')
    app.execute('note add player2 "b"')
    app.execute('note add player1 "c" --pin')
    r = app.execute("note list")
    assert r.ok
    assert len(r.payload["facts"]) == 3
    r2 = app.execute("note list player1")
    assert len(r2.payload["facts"]) == 2
    r3 = app.execute("note list --pinned")
    assert len(r3.payload["facts"]) == 1


def test_note_unpin():
    app, _ = make_app()
    r = app.execute('note add player1 "test" --pin')
    fid = r.payload["fact"]["id"]
    r2 = app.execute(f"note unpin {fid}")
    assert r2.ok
    r3 = app.execute(f"note show {fid}")
    assert r3.payload["fact"]["pinned"] is False


def test_note_edit():
    app, _ = make_app()
    r = app.execute('note add player1 "old text" --title "old"')
    fid = r.payload["fact"]["id"]
    r2 = app.execute(f'note edit {fid} "new text" --title "new"')
    assert r2.ok
    r3 = app.execute(f"note show {fid}")
    assert r3.payload["fact"]["text"] == "new text"
    assert r3.payload["fact"]["title"] == "new"


def test_note_remove():
    app, _ = make_app()
    r = app.execute('note add player1 "test"')
    fid = r.payload["fact"]["id"]
    r2 = app.execute(f"note remove {fid}")
    assert r2.ok
    r3 = app.execute(f"note show {fid}")
    assert not r3.ok


def test_note_find():
    app, _ = make_app()
    app.execute('note add player1 "Ликанотропия крысы"')
    app.execute('note add npc_vasya "У Васи ключ от сундука"')
    r = app.execute('note find сундук')
    assert r.ok
    assert len(r.payload["facts"]) == 1
    assert r.payload["facts"][0]["subject"] == "npc_vasya"


def test_pins_board():
    app, _ = make_app()
    app.execute('note add player1 "a" --pin')
    app.execute('note add player2 "b" --pin')
    app.execute('note add player1 "c"')  # not pinned
    r = app.execute("note pins")
    assert r.ok
    assert len(r.payload["facts"]) == 2
    assert "player1" in r.text
    assert "player2" in r.text


def test_pins_subject_filter():
    app, _ = make_app()
    app.execute('note add player1 "a" --pin')
    app.execute('note add player2 "b" --pin')
    r = app.execute("note pins --subject player1")
    assert r.ok
    assert len(r.payload["facts"]) == 1


def test_pins_flat():
    app, _ = make_app()
    app.execute('note add player1 "a" --pin')
    r = app.execute("note pins --flat")
    assert r.ok
    assert "ID" in r.text


def test_pins_empty():
    app, _ = make_app()
    r = app.execute("note pins")
    assert r.ok
    assert "Закреплённых" in r.text


def test_note_tags():
    app, _ = make_app()
    r = app.execute('note add player1 "test" --tag "curse,secret"')
    assert r.ok
    assert set(r.payload["fact"]["tags"]) == {"curse", "secret"}


def test_note_missing_id():
    app, _ = make_app()
    r = app.execute("note show f_999")
    assert not r.ok
    assert r.error["code"] == "not_found"


def test_note_persists_between_calls():
    app, _ = make_app()
    r1 = app.execute('note add player1 "persistent"')
    fid = r1.payload["fact"]["id"]
    r2 = app.execute(f"note show {fid}")
    assert r2.ok
    assert r2.payload["fact"]["text"] == "persistent"
