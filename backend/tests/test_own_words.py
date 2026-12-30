"""The model's own words, in the reply it is still working on, aren't read for private details (2026-12-22).

It saw only stand-ins, so what it wrote is handed back as it wrote it. Everything here is checked at the
gate itself: what a cloud supplier is really sent, by a supplier that writes it down."""
from __future__ import annotations

import re

import pytest

from primnox2.models import gateway
from primnox2.privacy import mirror

pytestmark = pytest.mark.usefixtures("mirror_on")

PAGE = "<style>:root{{--accent:#345}}</style><p>Ask for {name} at the shop in {place}. Teas: Assam, Vanilla.</p>"


class Model:
    """The detection model: finds the names below, and writes down what it was given to read."""

    NAMES = {"Meera": "FIRSTNAME", "Ravi": "FIRSTNAME", "Assam": "FIRSTNAME"}

    def __init__(self):
        self.read: list[str] = []

    def __call__(self, text, batch_size=None):
        if isinstance(text, list):
            return [self(t) for t in text]
        self.read.append(text)
        return [{"entity_group": label, "start": m.start(), "end": m.end(), "score": 0.99}
                for name, label in self.NAMES.items() for m in re.finditer(name, text)]


class Cloud:
    name, base_url, is_local, api_key = "cloud", "https://cloud.example", False, "k"

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def stream(self, messages, model=None, usage=None):
        self.sent.append([dict(m) for m in messages])
        reply = self.replies[min(len(self.sent), len(self.replies)) - 1]
        reply = reply(messages) if callable(reply) else reply
        for i in range(0, len(reply), 7):           # stand-ins arrive cut in two, as they do
            yield reply[i:i + 7]


class Local(Cloud):
    is_local = True


@pytest.fixture
def reader(monkeypatch):
    model = Model()
    monkeypatch.setattr(mirror, "_pipeline", model)
    monkeypatch.setattr(mirror, "_model_loading", False)
    monkeypatch.setattr(mirror, "ensure_model_ready", lambda timeout=0: True)
    return model


@pytest.fixture
def use(monkeypatch):
    def go(provider):
        monkeypatch.setattr(gateway, "active_provider", lambda: (provider, "cloud-model"))
        return provider
    return go


def _stand_in(messages, label):
    return re.search(rf"§{label}_\d+§", " ".join(m["content"] for m in messages if m["role"] == "user")).group(0)


def _page(messages):
    return PAGE.format(name=_stand_in(messages, "FIRSTNAME"), place=_stand_in(messages, "CITY"))


def _own(request):
    """What the supplier was sent as the model's own message."""
    [said] = [m["content"] for m in request if m["role"] == "assistant"]
    return said


def _ask(own, messages):
    with gateway.same_reply(own):
        return "".join(gateway.stream_completion(messages))


ASKED = {"role": "user", "content": "A page for my shop in Mysuru. I am Meera."}


def _second_step(use, *, own=None, change=lambda t: t, after="Tool completed."):
    """Two steps of a reply; what the supplier was sent as the model's own message in the second."""
    cloud = use(Cloud(_page, "Done."))
    own = own or mirror.OwnWords()
    shown = _ask(own, [ASKED])
    messages = [ASKED, {"role": "assistant", "content": change(shown)}, {"role": "user", "content": after}]
    _ask(own, messages)
    return shown, _own(cloud.sent[1]), messages, cloud


def test_its_own_page_goes_back_as_it_wrote_it_and_is_not_read(reader, use):
    cloud = use(Cloud(_page, "Done."))
    own = mirror.OwnWords()
    shown = _ask(own, [ASKED])
    assert "Meera" in shown and "Mysuru" in shown                      # the person sees the real thing
    reader.read.clear()
    _ask(own, [ASKED, {"role": "assistant", "content": shown}, {"role": "user", "content": "Tool completed."}])
    back = _own(cloud.sent[1])
    assert "Meera" not in back and "Mysuru" not in back
    assert back == PAGE.format(name="§FIRSTNAME_1§", place="§CITY_1§")
    assert "--accent" in back and "Assam" in back                      # its own words, not mistaken for a person's
    assert not any("--accent" in t for t in reader.read)


def test_what_the_app_keeps_and_shows_is_not_touched(reader, use):
    shown, _, messages, _ = _second_step(use)
    assert messages[1]["content"] == shown and "§" not in shown


def test_a_changed_message_is_read_like_any_other(reader, use):
    """The person's own edit, or anything else put into it, is not the model's word."""
    _, back, _, _ = _second_step(use, change=lambda t: t + " Or ask Ravi.")
    assert "Or ask §FIRSTNAME_" in back and not re.search("Ravi|Meera|Mysuru", back)
    assert any("Ravi" in t for t in reader.read)


def test_another_reply_does_not_know_it(reader, use):
    """An older reply may be a local model's, which saw the person's words as they are."""
    shown = PAGE.format(name="Meera", place="Mysuru") + " Ravi says hello."
    cloud = use(Cloud("Done."))
    _ask(mirror.OwnWords(), [ASKED, {"role": "assistant", "content": shown}, {"role": "user", "content": "And now?"}])
    assert not re.search("Ravi|Meera|Mysuru", _own(cloud.sent[0]))
    assert any("--accent" in t for t in reader.read)


def test_nothing_is_kept_from_a_model_that_saw_the_real_words(reader, use, monkeypatch):
    own = mirror.OwnWords()
    use(Local("Hello Meera."))
    assert _ask(own, [ASKED]) == "Hello Meera." and not own._said
    from primnox2.settings import service as settings
    real = settings.get
    monkeypatch.setattr(settings, "get", lambda k, d=None: "off" if k == "privacy.mirror_enabled" else real(k, d))
    use(Cloud("Hello Meera."))
    assert _ask(own, [ASKED]) == "Hello Meera." and not own._said


def test_a_reply_that_was_stopped_is_not_kept(reader, use):
    own = mirror.OwnWords()
    use(Cloud(_page))
    with gateway.same_reply(own):
        stream = gateway.stream_completion([ASKED])
        next(stream)
        stream.close()
    assert not own._said


def test_stand_ins_go_by_the_names_of_this_request(reader):
    """The numbers follow the order things are read in, and that can change between two steps. Handed back
    under its old number, Meera's page would have come back with Ravi's name in it."""
    first = mirror.ScrubSession()
    assert first.scrub("I am Meera.") == "I am §FIRSTNAME_1§."
    own = mirror.OwnWords()
    own.keep("For Meera", "For §FIRSTNAME_1§", first)
    now = mirror.ScrubSession()
    assert now.scrub("Ravi is here. I am Meera.") == "§FIRSTNAME_1§ is here. I am §FIRSTNAME_2§."
    assert now.hand_back(*own.find("For Meera")) == "For §FIRSTNAME_2§"
    # And one that nothing else in the request mentions any more keeps its cover.
    alone = mirror.ScrubSession()
    back = alone.hand_back(*own.find("For Meera"))
    assert "Meera" not in back and alone.rehydrate(back) == "For Meera"


def test_a_detail_hidden_elsewhere_is_hidden_in_its_words_too(reader):
    now = mirror.ScrubSession()
    now.scrub("Ravi, call 98450 or 30.")
    now._placeholder_for("98450", "PHONENUMBER")
    now._placeholder_for("30", "AMOUNT")
    back = now.hand_back("Ravi and Ravindra: 98450, padding: 30px 30", {})
    assert not re.search(r"\bRavi\b|98450", back)
    assert "Ravindra" in back and "30px 30" in back


def test_a_stand_in_it_made_up_is_nobody(reader):
    s = mirror.ScrubSession()
    assert s.hand_back("Dear §FIRSTNAME_9§, hello §CITY_", {}) == "Dear [redacted], hello "


def test_a_text_that_does_not_add_up_is_not_kept(reader):
    s = mirror.ScrubSession()
    s.scrub("I am Meera.")
    own = mirror.OwnWords()
    own.keep("Something else", "For §FIRSTNAME_1§", s)
    own.keep("", "", s)
    assert not own._said


def test_a_whole_reply_hands_its_page_back(conversation, reader, use, monkeypatch):
    """Through the scheduler: the step after a page is made, and then the next message, which reads it."""
    from conftest import run_turn, wait_for_turn

    from primnox2.settings import service as settings
    settings.set_many({"sandbox.auto_approve": "all"})
    make = lambda m: ('<tool name="artifact_create">{"title": "Tea", "kind": "markdown", "content": "'   # noqa: E731
                      + _page(m).replace('"', "'") + '"}</tool>')
    cloud = use(Cloud(make, "Here it is, Assam and all.", "Fine."))
    try:
        assert wait_for_turn(run_turn(conversation, ASKED["content"])) == "completed"
        steps = [s for s in cloud.sent if any("--accent" in m["content"] for m in s if m["role"] == "assistant")]
        assert steps, "the page was not sent back at all"
        for step in cloud.sent:
            assert not re.search("Meera|Mysuru", " ".join(m["content"] for m in step[1:]))
        assert "Assam" in next(m["content"] for m in steps[0] if m["role"] == "assistant")
        assert not any("--accent" in t for t in reader.read)
        cloud.sent.clear()
        assert wait_for_turn(run_turn(conversation, "And now?")) == "completed"
        # Said in an earlier reply: a hosted model's, so known for its own (mirror.written_by_hosted_model) and
        # not read either; the details the person gave are still hidden in it.
        assert not any("Here it is" in t for t in reader.read)
        sent = " ".join(m["content"] for m in cloud.sent[0][1:])
        assert "Assam" in sent and not re.search("Meera|Mysuru", sent)
    finally:
        settings.set_many({"sandbox.auto_approve": ""})
