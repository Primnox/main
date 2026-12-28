"""More than one terminal in a Code session (tracker 9.5).

The real terminal needs pywinpty (Windows), so a stand-in with the same
surface is used: what is tested is which terminal a tab reaches, that tabs
are separate, that closing one leaves the others, and that deleting the
session stops them all.
"""
from __future__ import annotations

import pytest

from primnox2.coding import pty


class FakeTerm:
    made: list["FakeTerm"] = []

    def __init__(self, folder, cols, rows, program=None):
        self.program = program
        self.folder, self.exited, self.scrollback, self.written = folder, False, "", []
        self._qs = []
        FakeTerm.made.append(self)

    def attach(self, loop, queue):
        self._qs.append((loop, queue))
        return self.scrollback

    def detach(self, queue):
        self._qs = [x for x in self._qs if x[1] is not queue]

    def write(self, data):
        self.written.append(data)
        self.scrollback += data
        for loop, q in self._qs:
            loop.call_soon_threadsafe(q.put_nowait, ("output", data))

    def resize(self, cols, rows):
        pass

    def kill(self):
        self.exited = True


@pytest.fixture(autouse=True)
def fake(monkeypatch, tmp_path):
    FakeTerm.made = []
    monkeypatch.setattr(pty, "Terminal", FakeTerm)
    yield
    for cid in {k[0] for k in list(pty._terms)}:
        pty.close(cid)


def test_tabs_are_separate_terminals(tmp_path):
    one = pty.get("s", tmp_path, tab=1)
    two = pty.get("s", tmp_path, tab=2)
    assert one is not two
    assert pty.get("s", tmp_path, tab=2) is two, "the same tab reaches the same terminal"
    assert pty.get("s", tmp_path) is one, "no tab means the first"
    assert [t["tab"] for t in pty.tabs("s")] == [1, 2]


def test_sessions_do_not_share_tabs(tmp_path):
    assert pty.get("a", tmp_path, tab=1) is not pty.get("b", tmp_path, tab=1)
    assert [t["tab"] for t in pty.tabs("a")] == [1]


def test_closing_one_tab_leaves_the_others(tmp_path):
    one, two, three = (pty.get("s", tmp_path, tab=n) for n in (1, 2, 3))
    assert pty.close("s", 2) == 1
    assert two.exited and not one.exited and not three.exited
    assert [t["tab"] for t in pty.tabs("s")] == [1, 3]
    assert pty.close("s", 2) == 0, "closing it again is harmless"


def test_closing_the_session_stops_every_tab(tmp_path):
    terms = [pty.get("s", tmp_path, tab=n) for n in (1, 2)]
    other = pty.get("t", tmp_path)
    assert pty.close("s") == 2
    assert all(t.exited for t in terms) and not other.exited
    assert pty.tabs("s") == []


def test_restart_replaces_only_that_tab(tmp_path):
    one, two = pty.get("s", tmp_path, tab=1), pty.get("s", tmp_path, tab=2)
    new = pty.get("s", tmp_path, tab=2, restart=True)
    assert new is not two and two.exited and not one.exited


def test_an_exited_tab_is_listed_as_exited_and_starts_again(tmp_path):
    t = pty.get("s", tmp_path, tab=4)
    t.exited = True
    assert pty.tabs("s") == [{"tab": 4, "exited": True}]
    assert pty.get("s", tmp_path, tab=4) is not t


@pytest.mark.parametrize("bad", [0, -1, pty.MAX_TABS + 1, "x", None, True, 1.5])
def test_tab_numbers_out_of_range_are_refused(bad, tmp_path):
    with pytest.raises(pty.TabError):
        pty.check_tab(bad)
    assert pty.tabs("s") == []


def test_tab_numbers_from_a_url(tmp_path):
    assert pty.check_tab("3") == 3
    with pytest.raises(pty.TabError):
        pty.check_tab("3.0")


def test_a_tab_with_claude_code_opens_it_again_and_a_shell_stays_a_shell(tmp_path):
    shell, claude = pty.get("s", tmp_path), pty.get("s", tmp_path, tab=2, program="claude")
    assert (shell.program, claude.program) == (None, "claude")
    assert pty.tabs("s") == [{"tab": 1, "exited": False}, {"tab": 2, "exited": False, "program": "claude"}]
    assert pty.get("s", tmp_path, tab=1, program="claude") is shell, "a shell that runs is not taken over"
    claude.exited = True
    assert pty.get("s", tmp_path, tab=2).program == "claude"
    assert pty.get("s", tmp_path, tab=2, restart=True).program == "claude"


@pytest.mark.parametrize("name", ["cmd", "claude; calc", "../claude", "CLAUDE"])
def test_only_a_program_it_knows_can_be_named(name, tmp_path):
    with pytest.raises(pty.TabError):
        pty.get("s", tmp_path, program=name)
    assert pty.tabs("s") == []


def test_claude_code_is_started_as_it_is(monkeypatch):
    """Its maker lets a product run it unmodified (code.claude.com/docs/en/legal-and-compliance): no flag, no setting."""
    monkeypatch.setitem(pty.PROGRAMS, "claude", lambda: r"C:\Users\Sean O'Neil\.local\bin\claude.exe")
    assert pty._opening("claude") == ["-Command", r"& 'C:\Users\Sean O''Neil\.local\bin\claude.exe'"]
    monkeypatch.setitem(pty.PROGRAMS, "claude", lambda: None)
    with pytest.raises(pty.Unavailable, match="isn't installed"):
        pty._opening("claude")


# ── Through the app ──────────────────────────────────────────────────────────

@pytest.fixture
def client(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from primnox2.app import app
    from primnox2.coding import sessions

    monkeypatch.setattr(sessions, "folder_for", lambda cid: tmp_path if cid != "gone" else None)
    return TestClient(app)


def _ws(client, path):
    from primnox2.app import _CLI_ORIGINS, ALLOWED_ORIGINS
    # Not the terminal client's own, which this route refuses: a set has no order, so it was picked now and then.
    origin = sorted(o for o in ALLOWED_ORIGINS - _CLI_ORIGINS if "localhost" in o)[0]
    return client.websocket_connect(path, headers={"origin": origin})


def test_each_websocket_tab_types_into_its_own_terminal(client):
    with _ws(client, "/code/sessions/s/pty?tab=2") as ws:
        ws.send_json({"type": "input", "data": "two"})
        assert ws.receive_json() == {"type": "output", "data": "two"}
    with _ws(client, "/code/sessions/s/pty") as ws:
        ws.send_json({"type": "input", "data": "one"})
        assert ws.receive_json() == {"type": "output", "data": "one"}
    with _ws(client, "/code/sessions/s/pty?tab=2") as ws:
        assert ws.receive_json() == {"type": "output", "data": "two"}, "reopening replays that tab only"
    assert client.get("/code/sessions/s/terminals").json() == {
        "tabs": [{"tab": 1, "exited": False}, {"tab": 2, "exited": False}], "max": pty.MAX_TABS}


def test_a_bad_tab_on_the_websocket_says_why(client):
    with _ws(client, "/code/sessions/s/pty?tab=9") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "error" and "1 to" in msg["message"]
    assert pty.tabs("s") == []


def test_a_page_can_open_claude_code_and_nothing_else(client):
    with _ws(client, "/code/sessions/s/pty?tab=2&program=claude") as ws:
        ws.send_json({"type": "input", "data": "hi"})
        assert ws.receive_json()["data"] == "hi"
    assert client.get("/code/sessions/s/terminals").json()["tabs"] == [{"tab": 2, "exited": False, "program": "claude"}]
    with _ws(client, "/code/sessions/s/pty?tab=3&program=calc.exe") as ws:
        assert ws.receive_json()["type"] == "error"
    assert [t["tab"] for t in pty.tabs("s")] == [2]


def test_closing_a_tab_over_http(client):
    with _ws(client, "/code/sessions/s/pty?tab=3"):
        pass
    assert client.delete("/code/sessions/s/terminals/3").json() == {"closed": 1}
    assert client.delete("/code/sessions/s/terminals/3").json() == {"closed": 0}
    assert client.delete("/code/sessions/s/terminals/abc").status_code == 400
    assert client.get("/code/sessions/gone/terminals").status_code == 404


def test_deleting_the_session_stops_its_terminals():
    from fastapi.testclient import TestClient
    from primnox2.app import app
    from primnox2.chat import turns

    cid = turns.create_conversation("Has terminals")["id"]
    t = pty.get(cid, __import__("pathlib").Path("."), tab=2)
    assert TestClient(app).delete(f"/conversations/{cid}").status_code == 200
    assert t.exited and pty.tabs(cid) == []
