"""Primnox as a whole screen in the terminal (primnox2/tui): driven by its keys, with an engine that only answers what it is asked."""
from __future__ import annotations

import argparse
import asyncio
import queue
import time

import pytest

pytest.importorskip("textual")

from textual.widgets import OptionList, Static  # noqa: E402

from primnox2 import cli as C  # noqa: E402
from primnox2.said_safely import clean  # noqa: E402
from primnox2.tui import parts, words  # noqa: E402
from primnox2.tui.app import PrimnoxTerminal, _joined  # noqa: E402
from primnox2.tui.sheets import Changes, Pick, Say, Words  # noqa: E402

CID, CODE = "conv_a", "conv_code"


class Engine:
    """What the client asks for, kept, and answered."""

    url = "http://127.0.0.1:1"

    def __init__(self):
        self.asked: list[tuple] = []
        self.history: dict[str, list] = {CID: [], CODE: []}
        self.down = False
        self.n = 1                      # t1 is the one a test says itself
        self.q: queue.Queue = queue.Queue()
        self.conversations: list[str] = []
        self.fatal = None

    # the engine
    def call(self, method, path, body=None, params=None, timeout=None):
        if self.down:
            raise C.Unreachable("away")
        self.asked.append((method, path, body if body is not None else params))
        if path == "/health":
            return {"head": 0, "model": {"provider": "Test", "model": "m-1"}}
        if path == "/models":
            return {"active": "Groq", "profiles": [{"name": "Groq", "model": "llama", "kind": "cloud", "has_key": True}, {"name": "Ollama (local)", "model": "qwen", "kind": "ollama"}]}
        if path == "/conversations" and method == "GET":
            return {"conversations": [{"id": CID, "title": "Trains to Pune", "updated_at": 0}, {"id": "conv_b", "title": "Bread", "updated_at": 0}]}
        if path == "/conversations":
            return {"id": "conv_new", "title": body["title"], "incognito": body["incognito"]}
        if path == "/code/sessions":
            return {"sessions": [{"id": CODE, "title": "New Chat", "folder": "/x/shop", "mode": "ask", "updated_at": 0}]} if method == "GET" else {"id": CODE, "folder": body["folder"], "mode": "ask"}
        if path.endswith("/history"):
            return {"turns": self.history.get(path.split("/")[2], [])}
        if path.endswith("/turns"):
            self.n += 1
            return {"turn_id": f"t{self.n}"}
        if path.endswith("/git"):
            return {"repo": True, "branch": "main", "files": [{"path": "app.py", "status": "modified"}]}
        if path.endswith("/git/diff"):
            return {"diff": "--- a/app.py\n+++ b/app.py\n@@ -1 +1 @@\n-one\n+two\n"}
        if path.endswith("/commands"):
            return {"commands": [{"name": "ship", "description": "Ship it", "argument_hint": "where", "body": "Ship to $0."}]}
        if path.endswith("/files"):
            return {"files": [{"path": "app.py"}, {"path": "my notes.md"}]}
        if method == "PATCH" and path.startswith("/code/"):
            return {"mode": body["mode"]}
        return {}

    def get(self, path, **params):
        return self.call("GET", path, params=params)

    def post(self, path, body=None):
        return self.call("POST", path, body or {})

    def patch(self, path, body):
        return self.call("PATCH", path, body)

    def delete(self, path):
        return self.call("DELETE", path)

    def upload(self, path):
        self.asked.append(("UPLOAD", str(path), None))
        return {"id": "asset_1"}

    # its stream
    def subscribe(self, ids):
        self.conversations = list(ids)

    def wait_synced(self, _s):
        return True

    def say(self, kind, turn="t1", cid=CID, **payload):
        self.q.put({"kind": kind, "turn_id": turn, "conversation_id": cid, "payload": payload})

    def sent(self, method, path):
        return [b for m, p, b in self.asked if m == method and p == path]


@pytest.fixture
def engine(monkeypatch, tmp_path):
    monkeypatch.setenv("PRIMNOX2_HOME", str(tmp_path))
    monkeypatch.setattr(parts, "JUST_CAME_S", 0.0)
    e = Engine()
    monkeypatch.setattr(C, "Backend", lambda _url: e)
    return e


def screen(engine, *, cid=CID, code=None, incognito=False, first=""):
    c = C.Cli(argparse.Namespace(url=engine.url, json=False, yes=False, model=None, incognito=incognito, thinking=False, verbose=False, save_dir=None), C.Term(color=False, oneshot=False))
    c.stream, c.model_label = engine, "Groq"
    if code:
        cid = code["id"]
    if cid:
        c.open({"id": cid, "title": "Trains to Pune"})
    return PrimnoxTerminal(c, code=code, first=first)


def drive(app, steps, size=(120, 36)):
    async def go():
        async with app.run_test(size=size, notifications=True) as pilot:
            await until(pilot, lambda: app.chats)
            await steps(pilot)
    asyncio.run(go())


async def until(pilot, there, s=5.0):
    end = time.monotonic() + s
    while not there():
        assert time.monotonic() < end, "it never came. On the screen:\n" + seen(pilot.app)
        await pilot.pause(0.02)


def seen(app) -> str:
    """Everything that is on the screen, as words."""
    return "\n".join("".join(seg.text for seg in strip) for strip in app.screen._compositor.render_strips())


def asked(app) -> bool:
    """A question is there, and the keys go to it."""
    return any(a.has_focus_within for a in app.query(parts.Ask))


async def write(pilot, text):
    await pilot.press(*("space" if ch == " " else "slash" if ch == "/" else "at" if ch == "@" else ch for ch in text))


def test_a_message_goes_and_its_answer_comes_as_it_is_written(engine):
    app = screen(engine)

    async def steps(p):
        await write(p, "hello")
        await p.press("enter")
        await until(p, lambda: engine.sent("POST", f"/conversations/{CID}/turns"))
        assert engine.sent("POST", f"/conversations/{CID}/turns") == [{"text": "hello"}] and app.box.text == ""
        engine.say("turn.created", turn="t2", user_message={"text": "hello"})          # the engine says it too, at the same moment
        for piece in ("**Hi**", " there", ", you"):
            engine.say("token", turn="t2", text=piece)
        await until(p, lambda: "Hi there, you" in seen(app))
        await until(p, lambda: "Writing" in seen(app))                       # the line under it is drawn a beat later
        assert app.now and seen(app).count("hello") == 1
        engine.say("turn.completed", turn="t2", assistant_message={"text": "**Hi** there, you"}, usage={"input_tokens": 1200, "output_tokens": 5})
        await until(p, lambda: app.now is None)
        await p.pause(0.1)
        assert "1.2k in, 5 out" in seen(app) and seen(app).count("Hi there, you") == 1
    drive(app, steps)


def test_what_the_stream_missed_is_there_in_the_end(engine):
    app = screen(engine)

    async def steps(p):
        engine.say("turn.created", user_message={"text": "x"})
        engine.say("token", text="The first half")
        engine.say("turn.completed", assistant_message={"text": "The first half and the second"})
        await until(p, lambda: "and the second" in seen(app))
    drive(app, steps)


def test_steps_are_told_in_words_and_open(engine):
    app = screen(engine)

    async def steps(p):
        engine.say("turn.created", user_message={"text": "x"})
        engine.say("tool.call", name="code_edit", arguments={"path": "app.py", "old_text": "one"})
        await until(p, lambda: "Editing app.py" in seen(app))
        engine.say("tool.result", name="code_edit", status="success", summary="Edited app.py (+1 −1)", diff="--- a/app.py\n+++ b/app.py\n@@ -1 +1 @@\n-one\n+two\n")
        engine.say("tool.call", name="web_search", arguments={"query": "trains"})
        engine.say("tool.result", name="web_search", status="error", summary="No connection.")
        await until(p, lambda: "No connection." in seen(app))
        said = seen(app)
        assert "✓ Edited app.py (+1 −1)" in said and "+two" in said and "--- a/app.py" not in said and "✗ Searched the web for “trains”" in said
        step = app.query(parts.Step).last()
        step.focus()
        await p.press("enter")
        await until(p, lambda: "query: trains" in seen(app))
    drive(app, steps)


@pytest.mark.parametrize("key, choice, words_", [("y", "allow_once", "Allowed once"), ("n", "deny", "Not allowed")])
def test_a_permission_is_answered_with_a_key(engine, key, choice, words_):
    app = screen(engine)

    async def steps(p):
        engine.say("turn.created", user_message={"text": "x"})
        engine.say("permission.request", job_id="perm_1", action="code_run", detail="Run this command in the project folder", code="rm -r build", options=[{"id": "allow_once"}, {"id": "deny"}])
        await until(p, lambda: asked(app) and "Primnox wants to: run this command" in seen(app))
        assert "rm -r build" in seen(app)
        await p.press(key)
        await until(p, lambda: engine.sent("POST", "/permissions/perm_1"))
        assert engine.sent("POST", "/permissions/perm_1") == [{"choice": choice}]
        await until(p, lambda: words_ in seen(app))
        assert not app.query(parts.Ask) and app.focused is app.box
    drive(app, steps)


def test_a_permission_never_takes_a_key_that_was_meant_for_the_message(engine, monkeypatch):
    app = screen(engine)

    async def steps(p):
        engine.say("turn.created", user_message={"text": "x"})
        await write(p, "wh")
        engine.say("permission.request", job_id="perm_1", action="code_run", detail="Run it", options=[{"id": "allow_once"}, {"id": "deny"}])
        await until(p, lambda: app.query(parts.Ask))
        await write(p, "y ")
        assert app.box.text == "why " and app.query(parts.Ask)
        # With nothing written it is on the question at once, where a key pressed that very moment doesn't count either.
        monkeypatch.setattr(parts, "JUST_CAME_S", 60.0)
        app.box.put("")
        engine.say("permission.request", job_id="perm_2", action="code_run", detail="Run that", options=[{"id": "allow_once"}, {"id": "deny"}])
        await until(p, lambda: len(app.query(parts.Ask)) == 2 and asked(app))
        await p.press("y", "enter")
        await p.pause(0.1)
        assert not engine.sent("POST", "/permissions/perm_1") and not engine.sent("POST", "/permissions/perm_2")
    drive(app, steps)


def test_answered_on_the_phone_it_goes_away_here(engine):
    app = screen(engine)

    async def steps(p):
        engine.say("turn.created", user_message={"text": "x"})
        engine.say("permission.request", job_id="perm_1", action="code_run", detail="Run it", options=[{"id": "allow_once"}, {"id": "deny"}])
        await until(p, lambda: app.query(parts.Ask))
        engine.say("permission.resolved", job_id="perm_1", choice="allow_once")
        await until(p, lambda: not app.query(parts.Ask))
        assert "Answered elsewhere" in seen(app)
    drive(app, steps)


def test_a_question_is_answered_with_its_number_or_skipped(engine):
    app = screen(engine)

    async def steps(p):
        engine.say("turn.created", user_message={"text": "x"})
        for job in ("ask_1", "ask_2"):
            engine.say("question.asked", job_id=job, question="Which colour?", options=[{"id": "opt0", "label": "Blue"}, {"id": "opt1", "label": "Green"}])
            await until(p, lambda: asked(app))
            await p.press("2" if job == "ask_1" else "escape")
            await until(p, lambda: not app.query(parts.Ask))
        await until(p, lambda: engine.sent("POST", "/permissions/ask_2"))
        assert engine.sent("POST", "/permissions/ask_1") == [{"choice": "opt1"}] and engine.sent("POST", "/permissions/ask_2") == [{"choice": "none"}]
    drive(app, steps)


def test_what_is_written_meanwhile_goes_next_and_comes_back_when_it_is_stopped(engine):
    app = screen(engine)

    async def steps(p):
        engine.say("turn.created", user_message={"text": "x"})
        await until(p, lambda: app.now)
        await write(p, "then")
        await p.press("enter")
        assert app.waiting == ["then"] and not engine.sent("POST", f"/conversations/{CID}/turns")
        engine.say("turn.completed", assistant_message={"text": "ok"})
        await until(p, lambda: engine.sent("POST", f"/conversations/{CID}/turns") == [{"text": "then"}])
        await until(p, lambda: app.now and app.now.text == "then")
        await write(p, "later")
        await p.press("enter", "escape")
        await until(p, lambda: engine.sent("DELETE", "/turns/t2"))
        engine.say("turn.cancelled", turn="t2")
        await until(p, lambda: app.now is None and app.box.text == "later")
        assert "Stopped." in seen(app) and not app.waiting
    drive(app, steps)


def test_a_message_that_could_not_go_is_not_lost(engine):
    app = screen(engine)

    async def steps(p):
        engine.down = True
        await write(p, "hello")
        await p.press("enter")
        await until(p, lambda: app.box.text == "hello")
        await until(p, lambda: "Primnox isn’t running." in seen(app))
    drive(app, steps)


def test_nothing_a_reply_says_is_obeyed_by_the_terminal(engine):
    evil = "\x1b]0;owned\x07\x1b]52;c;ZXZpbA==\x07A\x1b[2Jfine\u202etxt [bold]x[/bold]"
    app = screen(engine)

    async def steps(p):
        engine.say("turn.created", user_message={"text": evil})
        engine.say("tool.call", name="read_file", arguments={"path": evil})
        engine.say("tool.result", name="read_file", status="success", summary=evil)
        engine.say("token", text=evil)
        engine.say("permission.request", job_id="perm_1", action=evil, detail=evil, code=evil, options=[{"id": "allow_once"}, {"id": "deny"}])
        await until(p, lambda: app.query(parts.Ask))
        await p.pause(0.1)
        said = seen(app)
        assert "\x1b" not in said and "\x07" not in said and "\u202e" not in said and "owned" not in said and "Afinetxt [bold]x[/bold]" in said
    drive(app, steps)


def test_a_streamed_code_split_in_two_does_not_get_through(engine):
    app = screen(engine)

    async def steps(p):
        engine.say("turn.created", user_message={"text": "x"})
        engine.say("token", text="one \x1b")
        await p.pause(0.4)
        engine.say("token", text="]0;owned\x07 two")
        await until(p, lambda: "two" in seen(app))
        assert "\x1b" not in seen(app) and "\x07" not in seen(app)
    drive(app, steps)


def test_only_web_pages_open_from_a_reply(engine, monkeypatch):
    opened = []
    app = screen(engine)
    monkeypatch.setattr(app, "open_url", lambda u, **_k: opened.append(u))

    async def steps(p):
        from textual.widgets import Markdown
        reply = parts.Reply("x")
        await app.talk.mount(reply)
        for href in ("https://example.com/a", "file:///C:/Windows/System32/calc.exe", "javascript:alert(1)", "ms-settings:", "\\\\evil\\share"):
            reply.post_message(Markdown.LinkClicked(reply, href))
        await p.pause(0.2)
        assert opened == ["https://example.com/a"]
    drive(app, steps)


def test_slash_offers_and_runs_commands(engine):
    app = screen(engine)

    async def steps(p):
        await write(p, "/mod")
        await until(p, lambda: [o[1] for o in app.offers] == ["/model", "/mode"])
        await p.press("enter")
        await until(p, lambda: isinstance(app.screen, Pick))
        await write(p, "oll")
        await p.press("enter")
        await until(p, lambda: app.cli.model_override == "Ollama (local)")
        await write(p, "go")
        await p.press("enter")
        await until(p, lambda: engine.sent("POST", f"/conversations/{CID}/turns") == [{"text": "go", "model_profile": "Ollama (local)"}])
        await until(p, lambda: app.now)
        await write(p, "/nothing")
        await p.press("enter")
        await until(p, lambda: "There is no /nothing" in seen(app))
        assert len(engine.sent("POST", f"/conversations/{CID}/turns")) == 1
    drive(app, steps)


def test_a_path_is_not_a_command(engine):
    app = screen(engine)

    async def steps(p):
        app.box.put("/etc/hosts is what?")
        await p.press("enter")
        await until(p, lambda: engine.sent("POST", f"/conversations/{CID}/turns") == [{"text": "/etc/hosts is what?"}])
    drive(app, steps)


def test_a_new_chat_is_made_with_the_first_message_and_an_unsaved_one_is_deleted(engine):
    app = screen(engine)

    async def steps(p):
        await write(p, "/incognito")
        await p.press("enter")
        await until(p, lambda: app.cli.cid is None and "never saved" in seen(app))
        assert not engine.sent("POST", "/conversations")
        await write(p, "secret")
        await p.press("enter")
        await until(p, lambda: engine.sent("POST", "/conversations") == [{"title": "Incognito", "incognito": True}])
        await until(p, lambda: app.now)
        assert "Not saved" in seen(app)
        engine.say("turn.completed", turn="t2", cid="conv_new", assistant_message={"text": "ok"})
        await until(p, lambda: app.now is None)
        await p.press("ctrl+n")
        await until(p, lambda: engine.sent("DELETE", "/conversations/conv_new"))
        assert app.cli.args.incognito is False
    drive(app, steps)


def test_another_chat_opens_with_what_was_said_in_it(engine):
    engine.history["conv_b"] = [{"turn_id": "t9", "status": "completed", "user_message": {"text": "How long?"}, "assistant_message": {"text": "Forty **minutes**.", "blocks": [
        {"type": "tool_call", "name": "web_search", "arguments": {"query": "bread"}, "status": "success", "summary": "3 results"}]}},
        {"turn_id": "t10", "status": "failed", "user_message": {"text": "And?"}, "assistant_message": None, "error": {"message": "No connection."}}]
    app = screen(engine)

    async def steps(p):
        await p.press("ctrl+k")
        await until(p, lambda: isinstance(app.screen, Pick))
        await write(p, "bread")
        await p.press("enter")
        await until(p, lambda: "Forty minutes." in seen(app))
        said = seen(app)
        assert "How long?" in said and "✓ Searched the web for “bread”  3 results" in said and "No connection." in said and app.cli.cid == "conv_b"
        await p.press("up")
        assert app.box.text == "And?"
        await p.press("up")
        assert app.box.text == "How long?"
        await p.press("down", "down")
        assert app.box.text == ""
    drive(app, steps)


def test_a_reply_that_is_still_coming_is_joined_with_its_question(engine):
    engine.history[CID] = [{"turn_id": "t1", "status": "awaiting_input", "user_message": {"text": "go"}, "assistant_message": None,
                            "permission": {"id": "perm_1", "action": "code_run", "detail": "Run it", "options": [{"id": "allow_once"}, {"id": "deny"}]}}]
    app = screen(engine)

    async def steps(p):
        await until(p, lambda: app.query(parts.Ask))
        assert app.now and app.now.turn_id == "t1"
        engine.say("permission.request", job_id="perm_1", action="code_run", detail="Run it", options=[])
        await p.pause(0.1)
        assert len(app.query(parts.Ask)) == 1
    drive(app, steps)


def test_a_project_has_its_mode_its_changes_its_commands_and_its_files(engine):
    app = screen(engine, code={"id": CODE, "folder": "/x/shop", "mode": "ask"})

    async def steps(p):
        await until(p, lambda: app.own_commands)
        assert "Asks first" in seen(app) and "shop" in seen(app)
        await p.press("shift+tab")
        await until(p, lambda: "Edits by itself" in seen(app))
        assert engine.sent("PATCH", f"/code/sessions/{CODE}") == [{"mode": "edits"}]
        await p.press("ctrl+g")
        await until(p, lambda: isinstance(app.screen, Changes))
        await until(p, lambda: "+two" in seen(app))
        await p.press("escape")
        await write(p, "see @no")
        await until(p, lambda: len(app.offers) == 2)
        await p.press("down", "tab")
        assert app.box.text == 'see @"my notes.md" '
        app.box.put("")
        await write(p, "/ship")
        await p.press("tab")
        await write(p, "home")
        await p.press("enter")
        await until(p, lambda: engine.sent("POST", f"/conversations/{CODE}/turns") == [{"text": "Ship to home."}])
    drive(app, steps)


def test_a_file_goes_along_and_one_in_the_project_is_only_named(engine, tmp_path):
    inside, outside = tmp_path / "shop", tmp_path / "else"
    for d in (inside, outside):
        d.mkdir()
        (d / "a.txt").write_text("x")
    app = screen(engine, code={"id": CODE, "folder": str(inside), "mode": "ask"})

    async def steps(p):
        await until(p, lambda: app.own_commands)
        app.box.put(f"compare @a.txt with @{outside / 'a.txt'} for sam@example.com")
        await p.press("enter")
        await until(p, lambda: engine.sent("POST", f"/conversations/{CODE}/turns"))
        assert engine.sent("POST", f"/conversations/{CODE}/turns") == [{"text": "compare @a.txt with a.txt for sam@example.com", "asset_ids": ["asset_1"]}]
        assert [p_ for m, p_, _ in engine.asked if m == "UPLOAD"] == [str(outside / "a.txt")]
    drive(app, steps)


def test_a_file_dropped_on_the_window_is_attached_and_other_words_are_words(engine, tmp_path):
    from textual import events
    (tmp_path / "my plan.pdf").write_text("x")
    app = screen(engine)

    async def steps(p):
        app.post_message(events.Paste(f'"{tmp_path / "my plan.pdf"}"'))
        await until(p, lambda: app.box.text == f'@"{tmp_path / "my plan.pdf"}" ')
        app.box.put("")
        app.post_message(events.Paste("two\nlines"))
        await until(p, lambda: app.box.text == "two\nlines")
    drive(app, steps)


def test_lines_of_your_own_are_asked_about_once(engine):
    app = screen(engine)

    async def steps(p):
        for want in ("n", "y", None):
            app.box.put("!echo out-" + str(want))
            await p.press("enter")
            if want:
                await until(p, lambda: isinstance(app.screen, Say))
                await p.press(want)
            if want != "n":
                await until(p, lambda: f"out-{want}" in "\n".join(ln for s in app.query(parts.Step) for ln in s.lines))
        assert len(app.query(parts.Step)) == 2
    drive(app, steps)


def test_ctrl_c_clears_then_stops_then_leaves(engine):
    app = screen(engine)

    async def steps(p):
        engine.say("turn.created", user_message={"text": "x"})
        await until(p, lambda: app.now)
        await write(p, "ab")
        await p.press("ctrl+c")
        assert app.box.text == "" and not engine.sent("DELETE", "/turns/t1")
        await p.press("ctrl+c")
        await until(p, lambda: engine.sent("DELETE", "/turns/t1"))
        engine.say("turn.cancelled")
        await until(p, lambda: app.now is None)
        await p.press("ctrl+c")
        assert app._exit is False
        await p.press("ctrl+c")
        assert app._exit is True
    drive(app, steps)


def test_sheets_read_and_close(engine):
    app = screen(engine)

    async def steps(p):
        for key in ("f1",):
            await p.press(key)
            await until(p, lambda: isinstance(app.screen, Words))
            assert "Ctrl+K" in seen(app)
            await p.press("escape")
        for line in ("usage", "memory", "status"):
            app.command(line)
            await until(p, lambda: isinstance(app.screen, Words))
            await p.press("escape")
            await until(p, lambda: len(app.screen_stack) == 1)
    drive(app, steps)


def test_a_narrow_window_keeps_the_conversation(engine):
    app = screen(engine)

    async def steps(p):
        assert app.query_one("#side").display is False
        await p.press("ctrl+b")
        assert app.query_one("#side").display is True
        assert "Trains to Pune" in seen(app)
    drive(app, steps, size=(80, 24))


def test_a_look_is_kept(engine, tmp_path):
    app = screen(engine)

    async def steps(p):
        app.command("theme dusk")
        await until(p, lambda: app.theme == "dusk")
    drive(app, steps)
    again = screen(engine)

    async def steps2(_p):
        assert again.theme == "dusk"
    drive(again, steps2)


def test_primnox_closing_is_said_and_so_is_its_return(engine):
    app = screen(engine)

    async def steps(p):
        engine.q.put({"kind": "_disconnected"})
        await until(p, lambda: "Primnox has closed" in seen(app))
        engine.q.put({"kind": "_connected"})
        await until(p, lambda: "Primnox has closed" not in seen(app))
    drive(app, steps)


def test_every_command_that_is_offered_is_there():
    for name, _args, about in words.COMMANDS:
        assert callable(getattr(PrimnoxTerminal, "c_" + name)) and about
    assert set(words.ALIASES.values()) <= {n for n, _a, _d in words.COMMANDS}


def test_pieces_that_came_together_are_drawn_together():
    e = lambda k, t, x: {"kind": k, "turn_id": t, "payload": {"text": x}}                        # noqa: E731
    got = _joined([e("token", "a", "1"), e("token", "a", "2"), e("thinking", "a", "3"), e("token", "a", "4"), e("token", "b", "5")])
    assert [(g["kind"], g["turn_id"], g["payload"]["text"]) for g in got] == [("token", "a", "12"), ("thinking", "a", "3"), ("token", "a", "4"), ("token", "b", "5")]


@pytest.mark.parametrize("said, left", [
    ("a\x1b]0;evil\x07b", "ab"), ("\x1b[31mred\x1b[0m", "red"), ("x\x9b31my", "xy"), ("a\r\nb\rc\td", "a\nb\nc\td"), ("\x1b]52;c;ZXZpbA==\x1b\\ok", "ok"), ("fine “é” 日本 👋", "fine “é” 日本 👋"),
    ("exe\u202etxt", "exetxt"), ("\x1b", ""), (None, ""), (7, "7")])
def test_only_words_are_left(said, left):
    assert clean(said) == left


def test_the_line_client_shows_words_only_and_starts_an_unsaved_chat(engine, monkeypatch, capsys):
    t = C.Term(color=False, oneshot=False)
    t.text("one\x1b]0;owned\x07 two")
    t.line(C.escape("\x1b[2Jthree [red]"))
    c = C.Cli(argparse.Namespace(url=engine.url, yes=False, model=None, incognito=True, thinking=False, verbose=False, save_dir=None), t)
    c.new(True)                                 # it ended in an error here: the line about what is counted was sent nowhere
    out = capsys.readouterr().out
    assert "one two" in out and "three [red]" in out and "\x1b" not in out and "Nothing here is saved" in " ".join(out.split())


def test_where_primnox_listens(monkeypatch, tmp_path):
    monkeypatch.setenv("PRIMNOX2_HOME", str(tmp_path))
    monkeypatch.delenv("PRIMNOX_URL", raising=False)
    assert C._default_url() == "http://127.0.0.1:4109"
    (tmp_path / "local-key.json").write_text('{"port": 5001, "key": "k"}')
    assert C._default_url() == "http://127.0.0.1:5001"
    monkeypatch.setenv("PRIMNOX_URL", "http://127.0.0.1:9")
    assert C._default_url() == "http://127.0.0.1:9"


def test_the_whole_screen_is_only_for_a_screen(monkeypatch):
    a = argparse.Namespace(plain=False, json=False, list=False)
    t = argparse.Namespace(tty_in=True, line=print)
    monkeypatch.setattr(C.sys, "stdout", argparse.Namespace(isatty=lambda: True))
    for k in ("PRIMNOX_PLAIN", "TERM"):
        monkeypatch.delenv(k, raising=False)
    assert C._whole_screen(a, t) is not None
    assert C._whole_screen(argparse.Namespace(plain=True, json=False, list=False), t) is None
    assert C._whole_screen(a, argparse.Namespace(tty_in=False)) is None
    monkeypatch.setenv("TERM", "dumb")
    assert C._whole_screen(a, t) is None


def test_an_engine_that_closes_or_hangs_is_a_sentence_and_not_a_crash(monkeypatch):
    import httpx
    b = C.Backend("http://127.0.0.1:9")
    for raised, said in ((httpx.ReadError("gone"), C.Unreachable), (httpx.RemoteProtocolError("cut off"), C.Unreachable), (httpx.ReadTimeout("slow"), C.BackendError), (httpx.ConnectError("no"), C.Unreachable)):
        def fail(_request, raised=raised):
            raise raised
        b.http = httpx.Client(base_url=b.url, transport=httpx.MockTransport(fail))
        with pytest.raises(said):
            b.get("/health")
