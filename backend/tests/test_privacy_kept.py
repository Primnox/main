"""What the Privacy Mirror knows of a chat outlives a restart: 41 s before the first word, for 16 turns, was reading
the model's own replies again (2026-12-23)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from conftest import run_turn, wait_for_turn, wait_until
from primnox2.chat import turns
from primnox2.models import gateway
from primnox2.privacy import kept, mirror
from primnox2.settings import service as settings
from primnox2.storage import db


class Names:
    """The model that finds names: knows "Asha" and "Bela", and what it was given to read."""

    tokenizer = None

    def __init__(self):
        self.read: list[str] = []

    def __call__(self, text, batch_size=None):
        if isinstance(text, list):
            return [self(t) for t in text]
        self.read.append(text)
        return [{"entity_group": "FIRSTNAME", "start": at, "end": at + 4, "score": 0.99}
                for name in ("Asha", "Bela") if (at := text.find(name)) >= 0]


class Hosted:
    name, base_url, api_key, is_local = "hosted", "https://models.example.test/v1", "k", False

    def __init__(self):
        self.sent: list[list[dict]] = []
        self.says = "Noted, {name}. The weather is fine."

    def stream(self, messages, model=None, usage=None, **_kw):
        self.sent.append(messages)
        stand_ins = [w.strip(".,") for m in messages if m["role"] == "user" for w in m["content"].split() if w.startswith("§")]
        yield self.says.format(name=stand_ins[0] if stand_ins else "you")


@pytest.fixture
def chat(monkeypatch, mirror_on):
    names, hosted = Names(), Hosted()
    monkeypatch.setattr(mirror, "_pipeline", names)
    monkeypatch.setattr(gateway, "active_provider", lambda: (hosted, "m"))
    settings.set_many({"privacy.mirror_enabled": "on"})
    restart()
    return turns.create_conversation("chat")["id"], names, hosted


def restart():
    for remembered in (mirror._found, mirror._read, mirror._written_by_host, mirror._from_before):
        remembered.clear()


def say(cid: str, text: str) -> str:
    tid = run_turn(cid, text)
    assert wait_for_turn(tid) == "completed"
    # What was read is kept after the reply is done, and before its job is. A slow Windows machine looks in between.
    wait_until(lambda: db.connect().execute("SELECT 1 FROM jobs WHERE turn_id = ? AND status IN ('queued', 'running')", (tid,)).fetchone() is None,
               what="the reply's job to end")
    return tid


def reads(cid: str) -> dict[str, tuple[str, list]]:
    return {r["text"]: (r["by"], json.loads(r["finds"])) for r in db.connect().execute(
        "SELECT m.text, r.by, r.finds FROM message_reads r JOIN messages m ON m.id = r.message_id"
        " JOIN turns t ON t.id = m.turn_id WHERE t.conversation_id = ?", (cid,)).fetchall()}


def test_after_a_restart_only_what_is_new_is_read(chat):
    cid, names, hosted = chat
    say(cid, "I am Asha and I like rice.")
    say(cid, "What did I say?")
    known = reads(cid)
    assert known["Noted, Asha. The weather is fine."] == ("host", [[7, 11, "FIRSTNAME"]])
    assert known["I am Asha and I like rice."] == (mirror.RULES, [[5, 9, "FIRSTNAME"]])
    restart()
    names.read.clear()
    say(cid, "And now something new.")
    assert not [t for t in names.read if "rice" in t or "weather" in t], "neither old message is read again"
    assert any("something new" in t for t in names.read)
    sent = [m["content"] for m in hosted.sent[-1] if m["role"] in ("user", "assistant")]
    assert "Asha" not in " ".join(sent) and sent[0].startswith("I am §FIRSTNAME_1§") and sent[1].startswith("Noted, §FIRSTNAME_1§")


def test_a_name_stays_hidden_in_a_reply_when_the_message_it_came_from_is_gone(chat):
    cid, _names, _hosted = chat
    say(cid, "I am Asha and I like rice.")
    restart()
    reply = "Noted, Asha. The weather is fine."
    row = db.connect().execute("SELECT m.id FROM messages m JOIN turns t ON t.id = m.turn_id"
                               " WHERE t.conversation_id = ? AND m.role = 'assistant'", (cid,)).fetchone()
    kept.put_back([(row["id"], reply)])
    # The reply alone, as when older turns no longer fit: nothing else says "Asha" is somebody.
    session = mirror.ScrubSession()
    assert session.scrub_reply(reply) == "Noted, §FIRSTNAME_1§. The weather is fine."


def test_a_message_that_changed_is_read_like_a_new_one(chat):
    cid, names, _hosted = chat
    say(cid, "I am Asha and I like rice.")
    say(cid, "Go on.")
    with db.tx() as c:
        c.execute("UPDATE messages SET text = 'I am Bela and I like rice.' WHERE text = 'I am Asha and I like rice.'")
        c.execute("UPDATE messages SET text = 'Noted, Bela. Fine.' WHERE text LIKE 'Noted, Asha%'")
    restart()
    names.read.clear()
    say(cid, "And again.")
    assert "I am Bela and I like rice." in names.read and "Noted, Bela. Fine." in names.read


def test_nor_is_what_other_rules_found_believed(chat, monkeypatch):
    cid, names, _hosted = chat
    say(cid, "I am Asha and I like rice.")
    say(cid, "Go on.")
    restart()
    names.read.clear()
    monkeypatch.setattr(mirror, "RULES", "later")
    say(cid, "And again.")
    assert "I am Asha and I like rice." in names.read
    assert reads(cid)["I am Asha and I like rice."][0] == "later"


def test_a_local_models_reply_or_one_made_with_the_mirror_off_is_not_taken_for_known(chat, monkeypatch):
    cid, _names, hosted = chat
    monkeypatch.setattr(Hosted, "is_local", True)
    say(cid, "One.")
    monkeypatch.setattr(Hosted, "is_local", False)
    settings.set_many({"privacy.mirror_enabled": "off"})
    say(cid, "Two.")
    settings.set_many({"privacy.mirror_enabled": "on"})
    assert not [by for by, _ in reads(cid).values() if by == "host"]


def test_incognito_keeps_nothing_and_a_deleted_chat_takes_it_along(chat):
    _cid, _names, _hosted = chat
    before = db.connect().execute("SELECT COUNT(*) FROM message_reads").fetchone()[0]
    secret = turns.create_conversation("x", incognito=True)["id"]
    say(secret, "I am Asha.")
    say(secret, "Go on.")
    assert db.connect().execute("SELECT COUNT(*) FROM message_reads").fetchone()[0] == before
    cid = turns.create_conversation("y")["id"]
    say(cid, "I am Asha.")
    assert reads(cid)
    turns.delete_conversation(cid)
    assert db.connect().execute("SELECT COUNT(*) FROM message_reads").fetchone()[0] == before


def test_what_is_kept_holds_no_words(chat):
    cid, _names, _hosted = chat
    say(cid, "I am Asha and I like rice.")
    say(cid, "Go on.")
    assert "Asha" not in json.dumps([tuple(r) for r in db.connect().execute("SELECT * FROM message_reads").fetchall()])


def _long(monkeypatch, stop_after: int | None = None):
    """A request of forty long lines to a hosted model: what was said of it, and what reached the model."""
    names, hosted, said = Names(), Hosted(), []
    monkeypatch.setattr(mirror, "_pipeline", names)
    monkeypatch.setattr(gateway, "active_provider", lambda: (hosted, "m"))
    monkeypatch.setattr(gateway, "CHECKING_SAID_AFTER_S", 0)
    settings.set_many({"privacy.mirror_enabled": "on"})
    restart()
    text = "\n".join(f"line {i}: Asha wrote " + "something about the harbour " * 8 for i in range(300))
    stream = gateway.stream_completion([{"role": "system", "content": "rules"}, {"role": "user", "content": text}])
    words = gateway.stoppable(stream, lambda: stop_after is not None and len(names.read) >= stop_after, checking=said.append)
    return names, hosted, said, words


def test_a_long_reading_says_how_far_it_is(monkeypatch):
    _names, hosted, said, words = _long(monkeypatch)
    assert "".join(words) and len(hosted.sent) == 1
    assert said[0] == 0 and said[-1] is None and len(said) > 5
    assert said[:-1] == sorted(set(said[:-1])) and max(said[:-1]) <= 95


def test_stop_ends_it_and_nothing_is_sent(monkeypatch):
    # What goes wrong in a reading is passed over, and the text then goes as it is. A stop must not be taken for that.
    names, hosted, said, words = _long(monkeypatch, stop_after=5)
    with pytest.raises(gateway.local_slots.Abandoned):
        "".join(words)
    assert hosted.sent == [] and len(names.read) < 80 and said[-1] is None


def test_a_short_message_says_nothing(monkeypatch):
    said = []
    monkeypatch.setattr(mirror, "_pipeline", Names())
    monkeypatch.setattr(gateway, "active_provider", lambda: (Hosted(), "m"))
    stream = gateway.stream_completion([{"role": "user", "content": "I am Asha."}])
    assert "".join(gateway.stoppable(stream, lambda: False, checking=said.append)) and said == []


def test_the_model_loads_while_the_first_message_is_written(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from primnox2.app import app
    from primnox2.coding import sessions
    loads, hosted = [], Hosted()
    monkeypatch.setattr(mirror, "_pipeline", None)
    monkeypatch.setattr(mirror, "model_status", lambda: "ready" if loads else "not_started")
    monkeypatch.setattr(mirror, "start_model_loading", lambda: loads.append(1))
    monkeypatch.setattr(gateway, "active_provider", lambda: (hosted, "m"))
    settings.set_many({"privacy.mirror_enabled": "on"})
    client = TestClient(app)
    begin = lambda cid: client.post(f"/conversations/{cid}/writing").json() == {"ok": True}     # noqa: E731
    chat_id = turns.create_conversation("x")["id"]
    # Not for one who doesn't need it: a local model, a Code session, the Mirror switched off.
    monkeypatch.setattr(Hosted, "is_local", True)
    assert begin(chat_id) and not loads
    monkeypatch.setattr(Hosted, "is_local", False)
    assert begin(sessions.create(str(tmp_path), mode="ask")["id"]) and not loads
    settings.set_many({"privacy.mirror_enabled": "off"})
    assert begin(chat_id) and not loads
    settings.set_many({"privacy.mirror_enabled": "on"})
    assert begin(chat_id) and begin(chat_id) and loads == [1]
    assert begin("conv_gone")


def _rules_now() -> str:
    here, code = Path(mirror.__file__).parent, []
    for f in ("address_text.py", "code_words.py", "id_text.py", "indian_names.json", "indian_names.py", "mirror.py", "name_lists.py", "plain_text.py", "secret_text.py"):
        lines = (line.strip() for line in (here / f).read_text(encoding="utf-8").splitlines())
        code += [line for line in lines if line and not line.startswith("#")]
    return hashlib.sha256("\n".join(code).encode()).hexdigest()[:12]


def test_the_rules_have_a_new_name_when_they_change():
    """How details are found changed. If that can change WHAT is found, give mirror.RULES a new name, so that what was
    kept is read again. Either way put the number this test shows below. Comment lines don't count."""
    assert (mirror.RULES, _rules_now()) == ("2026-12-23g", "cb355bf2244d")
