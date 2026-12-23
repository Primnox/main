"""Privacy Mirror reads each message once, however many steps a reply takes (2026-12-17)."""
from __future__ import annotations

import json

import pytest

from primnox2.privacy import mirror


class Model:
    """Finds "Asha"; counts how often it is asked."""

    def __init__(self, fail=0):
        self.asked, self.fail = 0, fail

    def __call__(self, text, batch_size=None):
        if isinstance(text, list):
            return [self._one(t) for t in text]
        self.asked += 1
        if self.fail:
            self.fail -= 1
            raise RuntimeError("out of memory")
        return self._one(text)

    @staticmethod
    def _one(text):
        at = text.find("Asha")
        return [] if at < 0 else [{"entity_group": "FIRSTNAME", "start": at, "end": at + 4, "score": 0.99}]


@pytest.fixture
def use(monkeypatch):
    def go(model):
        monkeypatch.setattr(mirror, "_pipeline", model)
        return model
    return go


def test_a_message_seen_before_is_not_read_again_and_is_hidden_the_same(use):
    model = use(Model())
    text = "Asha went to the market and bought rice."
    first = mirror.ScrubSession().scrub(text)
    asked = model.asked
    assert "Asha" not in first and asked
    assert mirror.ScrubSession().scrub(text) == first and model.asked == asked
    mirror.ScrubSession().scrub(text + " Then home.")
    assert model.asked > asked


def test_each_session_numbers_for_itself(use):
    use(Model())
    session = mirror.ScrubSession()
    hidden = session.scrub("Asha went out.")
    assert session.rehydrate(hidden) == "Asha went out." and session.events[0]["original"] == "Asha"


def test_a_scan_that_failed_is_done_again(use):
    model = use(Model(fail=1))
    text = "Asha is at the library today."
    assert "Asha" in mirror.ScrubSession().scrub(text)       # the model saw nothing that time
    assert "Asha" not in mirror.ScrubSession().scrub(text)
    assert model.asked == 2


def test_another_models_findings_are_not_used(use):
    text = "Asha reads a lot."
    use(lambda t, batch_size=None: [[] for _ in t] if isinstance(t, list) else [])
    assert "Asha" in mirror.ScrubSession().scrub(text)
    use(Model())
    assert "Asha" not in mirror.ScrubSession().scrub(text)
    use(None)                                                # still loading: nothing is kept
    mirror.ScrubSession().scrub(text)
    use(Model())
    assert "Asha" not in mirror.ScrubSession().scrub(text)


def test_what_is_kept_is_bounded(use, monkeypatch):
    use(Model())
    monkeypatch.setattr(mirror, "_FOUND_MOST", 5)
    for n in range(12):
        mirror.ScrubSession().scrub(f"Line {n} of the notes.")
    assert len(mirror._found) == 5


# ── A page read back, and two chats at once (2026-12-22) ─────────────────────

def test_a_line_said_twice_is_read_once_and_a_changed_page_only_where_it_changed(use):
    """A page is mostly the lines it had before: the second change to one took 19 s, and now 1.5."""
    seen: list[str] = []

    class Watch(Model):
        def __call__(self, text, batch_size=None):
            seen.extend(text if isinstance(text, list) else [text])
            return super().__call__(text, batch_size)

    use(Watch())
    lines = ["<div>", "Asha pours the tea.", "<div>", "The tea is hot.", "<div>"]
    first = mirror.ScrubSession().scrub("\n".join(lines))
    assert "Asha" not in first
    assert sum(s.strip() == "<div>" for s in seen) <= 2      # one kind with its line break, one without
    seen.clear()
    changed = mirror.ScrubSession().scrub("\n".join([*lines, "Asha closes the shop."]))
    assert "Asha" not in changed
    assert not [s for s in seen if s.strip() in ("Asha pours the tea.", "The tea is hot.")]
    assert [s for s in seen if s.strip() == "Asha closes the shop."]


def test_what_is_found_lands_on_its_own_line_whatever_order_they_were_read_in(use):
    use(Model())
    text = "Asha is in the shop with a long list of errands to run.\nHi.\nThe shop: Asha.\nThe end of the shop."
    spans = mirror._isolation_spans(text)
    assert sorted(text[s["start"]:s["end"]] for s in spans) == ["Asha", "Asha"]
    assert sorted(s["start"] for s in spans) == [0, text.index("Asha", 5)]


def test_two_chats_take_turns_at_the_model(use):
    """Side by side they fought over every core: 75 s and not done, against 7.5 taking turns."""
    import threading
    import time
    at_once, most = [0], [0]

    class Slow(Model):
        def __call__(self, text, batch_size=None):
            at_once[0] += 1
            most[0] = max(most[0], at_once[0])
            time.sleep(0.01)
            at_once[0] -= 1
            return super().__call__(text, batch_size)

    use(Slow())
    texts = ["\n".join(f"Asha buys tea number {n} in shop {s}." for n in range(40)) for s in range(3)]
    out: dict[int, str] = {}
    threads = [threading.Thread(target=lambda i=i, t=t: out.__setitem__(i, mirror.ScrubSession().scrub(t)))
               for i, t in enumerate(texts)]
    [t.start() for t in threads]
    [t.join(20) for t in threads]
    assert len(out) == 3 and all("Asha" not in o for o in out.values())
    assert most[0] == 1


def test_a_failed_batch_gives_the_turn_back(use):
    model = use(Model(fail=1))
    mirror.ScrubSession().scrub("Asha is at the library today.")
    assert not mirror._model_turn.locked()
    assert "Asha" not in mirror.ScrubSession().scrub("Asha is home.") and model.asked


def _through_a_call(said: str, argument, spell) -> dict:
    """What a tool is given when a hosted model, shown `said`, writes `argument(its stand-ins)` into a call."""
    from primnox2.models import gateway
    from primnox2.tools import runtime
    session = mirror.ScrubSession()
    session.scrub(said)
    calls = gateway._StructuredCalls()
    calls.add([{"index": 0, "function": {"name": "write_file", "arguments": spell(argument([e["placeholder"] for e in session.mapping]))}}])
    stream = mirror.StreamRehydrator(session)
    written = "".join(calls.as_text())
    [call] = runtime.parse_calls("".join(stream.feed(ch) for ch in written) + stream.flush())
    assert "malformed" not in call
    return call["arguments"]


@pytest.mark.parametrize("spell", [lambda d: json.dumps(d, ensure_ascii=False), json.dumps, lambda d: d], ids=["raw", "escaped", "object"])
def test_a_tool_gets_the_real_values_however_the_call_was_spelled(monkeypatch, spell):
    # "\u00a7USERNAME_1\u00a7" is how a provider may write §USERNAME_1§ in a call, and the file "didn't exist".
    monkeypatch.setattr(mirror, "_pipeline", None)
    assert _through_a_call(r"C:\Users\anike\plan.md", lambda p: {"path": f"C:\\Users\\{p[0]}\\plan.md"}, spell) == {"path": r"C:\Users\anike\plan.md"}
    # What JSON has to escape: a password with a mark and a backslash, a key of several lines.
    assert _through_a_call('DB_PASS=a\\nb"c9', lambda p: {"text": f"x {p[0]} y {p[0]}"}, spell) == {"text": 'x a\\nb"c9 y a\\nb"c9'}
    key = "-----BEGIN PRIVATE" + " KEY-----\nMIIEpAIB\nAKCAQEA0Z\n-----END PRIVATE" + " KEY-----"
    assert _through_a_call(key, lambda p: {"text": p[0]}, spell)["text"].strip() == "MIIEpAIB\nAKCAQEA0Z"
    # And the sign itself, when somebody writes about it.
    assert _through_a_call("DB_PASS=abc12345", lambda p: {"text": r"\u00a7 is a sign"}, spell) == {"text": r"\u00a7 is a sign"}


def test_in_words_and_in_a_calls_code_a_value_stands_as_it_is(monkeypatch):
    monkeypatch.setattr(mirror, "_pipeline", None)
    session = mirror.ScrubSession()
    session.scrub('DB_PASS=a\\nb"c9')
    [ph] = [e["placeholder"] for e in session.mapping]
    for text in (f"It is {ph}.", f'<tool name="run_python">\n```python\np = r\'{ph}\'\n```\n</tool>',
                 f'<tool name="x">{{"a": 1}}</tool> then {ph}'):
        assert session.rehydrate(text) == text.replace(ph, 'a\\nb"c9')


@pytest.mark.parametrize("label", ["FIRSTNAME", "API_KEY", "GENERIC_KEY", "SECRET", "IPV4"])
def test_a_stand_in_that_arrives_in_pieces_is_known_whatever_its_label(label):
    session = mirror.ScrubSession()
    session._placeholder_for("the value", label)
    for size in range(1, 8):
        text = f"It is §{label}_1§, and §{label}_1§."
        stream = mirror.StreamRehydrator(session)
        said = "".join(stream.feed(text[i:i + size]) for i in range(0, len(text), size)) + stream.flush()
        assert said == "It is the value, and the value."
    assert session.rehydrate(f"§{label}_7§") == "[redacted]" and session.rehydrate("under § 5 and §5") == "under § 5 and §5"
