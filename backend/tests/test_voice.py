"""Speaking instead of typing: getting the model, reading a recording, and what a
doubtful reading is worth. The model is a stand-in that says what it is told to;
the last test uses the real one, where it has been downloaded."""
import io
import threading
import wave

import numpy as np
import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.study import lessons
from primnox2.voice import hearing

client = TestClient(app)


def sound(seconds: float = 1.0, *, rate: int = 16_000, channels: int = 1, loud: float = 0.3) -> bytes:
    tone = np.sin(np.arange(int(seconds * rate) * channels) * 0.2) * loud
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((tone * 32767).astype(np.int16).tobytes())
    return out.getvalue()


class Fake:
    """Says `alone`, or `hinted` when it was given a hint. Each is (words, how likely)."""

    end = -1

    def __init__(self, alone=("why is it green", -0.05), hinted=None, nobody=0.0, tongues=None):
        self.alone, self.hinted, self.nobody = alone, hinted or alone, nobody
        self.tongues = tongues or {"en": 0.98, "es": 0.01, "cy": 0.01}
        self.starts: list[tuple[str, list]] = []

    def encode(self, said):
        return said

    def languages(self, _sound):
        return self.tongues

    def words(self, text):
        return text.split()

    def start(self, language, hint):
        self.starts.append((language, hint))
        return [*hint, "sot"]

    def sot_at(self, start):
        return len(start) - 1

    def chance_nobody(self, _row):
        return self.nobody

    def step(self, _sound, tokens, past):
        if past is None:
            text, chance = self.hinted if len(tokens) > 1 else self.alone
            past = [(w, chance) for w in text.split()] + [(self.end, chance)]
            return [past[0]] * len(tokens), past[1:]
        return [past[0]], past[1:]

    def likeliest(self, row, *, first):
        return row

    def text(self, tokens):
        return " ".join(tokens)


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(hearing, "_model", None)
    monkeypatch.setattr(hearing, "_state", {"loading": False, "downloading": False, "reason": None})
    monkeypatch.setattr(hearing, "_rest_later", lambda: None)
    # Nothing here may reach the network.
    monkeypatch.setattr(hearing, "_fetch", lambda: pytest.fail("the model was downloaded"))


def use(monkeypatch, model):
    monkeypatch.setattr(hearing, "_model", model)
    return model


# ── reading a recording ──────────────────────────────────────────────────────
def test_the_words_and_that_they_can_be_used(monkeypatch):
    use(monkeypatch, Fake())
    assert hearing.hear(sound()) == hearing.Heard("why is it green", True, "en")


def test_a_reading_that_is_not_sure_is_made_again_without_the_hint(monkeypatch):
    # With English around it, a question in Spanish came out translated.
    m = use(monkeypatch, Fake(alone=("por qué", -0.1), hinted=("why", -0.5)))
    assert hearing.hear(sound(), hint="A tree.").text == "por qué"
    assert m.starts == [("en", ["A", "tree."]), ("en", [])]
    m = use(monkeypatch, Fake(alone=("cora fill", -0.6), hinted=("chlorophyll", -0.4)))
    heard = hearing.hear(sound(), hint="A tree.")
    assert (heard.text, heard.sure) == ("chlorophyll", False), "the likelier of the two, still to be looked at"
    m = use(monkeypatch, Fake(hinted=("chlorophyll", -0.1)))
    assert hearing.hear(sound(), hint="A tree.").text == "chlorophyll"
    assert len(m.starts) == 1, "a sure reading is made once"


def test_only_the_end_of_a_long_hint_is_used(monkeypatch):
    m = use(monkeypatch, Fake())
    hearing.hear(sound(), hint=" ".join(map(str, range(900))))
    assert m.starts[0][1] == [str(n) for n in range(900 - hearing.HINT_TOKENS, 900)]


@pytest.mark.parametrize("chances, known, wants", [
    ({"en": 0.5, "cy": 0.5001}, ("en",), "en"),           # an accent isn't Welsh
    ({"en": 0.1, "cy": 0.9}, ("en",), "cy"),              # but Welsh is
    ({"en": 0.4, "es": 0.35, "cy": 0.6}, ("es", "en"), "en"),
    ({"en": 0.3, "cy": 0.4}, (), "cy"),
    ({"en": 0.3, "cy": 0.4}, ("xx",), "cy"),
])
def test_which_language(chances, known, wants):
    assert hearing._language(chances, known) == wants


@pytest.mark.parametrize("model", [
    Fake(alone=("", -0.1)), Fake(alone=("you", -2.0)), Fake(alone=("thank you", -0.9), nobody=0.8),
    Fake(alone=("and so on " * 30, -0.1)),
])
def test_what_whisper_makes_of_a_noise_is_nothing(monkeypatch, model):
    use(monkeypatch, model)
    with pytest.raises(hearing.HearingError, match="Nothing was heard"):
        hearing.hear(sound(), hint="A tree.")


@pytest.mark.parametrize("bad, words", [
    (b"not a recording", "couldn’t be read"), (b"", "couldn’t be read"), (sound(rate=44_100), "couldn’t be read"),
    (sound(channels=2), "couldn’t be read"), (sound(30.5), "longer than 30 seconds"),
    (sound(0.1), "Nothing was heard"), (sound(loud=0.0), "Nothing was heard"),
])
def test_a_recording_that_cannot_be_used_says_why(monkeypatch, bad, words):
    use(monkeypatch, Fake())
    with pytest.raises(hearing.HearingError, match=words):
        hearing.hear(bad)


# ── getting it ready ─────────────────────────────────────────────────────────
def test_it_is_downloaded_once_and_says_how_far_it_is(monkeypatch, tmp_path):
    here, going = threading.Event(), threading.Event()
    fetched = []

    def fetch():
        fetched.append(1)
        going.set()
        here.wait(5)
        return "folder"

    monkeypatch.setattr(hearing, "_cached", lambda: None)
    monkeypatch.setattr(hearing, "_fetch", fetch)
    monkeypatch.setattr(hearing, "_load", lambda folder: Fake())
    from huggingface_hub import constants
    monkeypatch.setattr(constants, "HF_HUB_CACHE", str(tmp_path))
    blobs = tmp_path / "models--openai--whisper-base" / "blobs"
    blobs.mkdir(parents=True)
    (blobs / "x.incomplete").write_bytes(b"0" * 2_000_000)
    assert hearing.status()["state"] == "off"
    hearing.prepare()
    assert going.wait(5)
    now = hearing.prepare()                               # asked again while it is on its way
    assert (now["state"], now["downloading"], now["got_mb"], now["size_mb"]) == ("getting", True, 2, 295)
    with pytest.raises(hearing.NotReady, match="isn’t ready yet"):
        hearing.hear(sound())
    here.set()
    for t in threading.enumerate():
        if t.name == "voice-model":
            t.join(5)
    assert hearing.status()["state"] == "ready" and fetched == [1]


def test_a_failed_download_says_what_to_do_and_can_be_tried_again(monkeypatch):
    tries = []

    def fetch():
        tries.append(1)
        if len(tries) == 1:
            raise OSError("[Errno -3] Temporary failure in name resolution")
        return "folder"

    monkeypatch.setattr(hearing, "_cached", lambda: None)
    monkeypatch.setattr(hearing, "_fetch", fetch)
    monkeypatch.setattr(hearing, "_load", lambda folder: Fake())
    first = hearing.prepare(background=False)
    assert first["state"] == "failed" and "online" in first["reason"] and "Errno" not in first["reason"]
    assert hearing.prepare(background=False)["state"] == "ready"


def test_one_that_will_not_start_says_so(monkeypatch):
    monkeypatch.setattr(hearing, "_cached", lambda: "folder")
    monkeypatch.setattr(hearing, "_load", lambda folder: (_ for _ in ()).throw(RuntimeError("bad file")))
    out = hearing.prepare(background=False)
    assert out["state"] == "failed" and out["reason"].startswith("Speech recognition couldn’t start")


def test_its_memory_is_given_back_when_nobody_speaks(monkeypatch):
    use(monkeypatch, Fake())
    monkeypatch.setattr(hearing, "_used", hearing.time.monotonic())
    hearing._rest()
    assert hearing._model is not None, "used just now"
    monkeypatch.setattr(hearing, "_used", hearing.time.monotonic() - hearing.IDLE_S - 1)
    hearing._rest()
    assert hearing._model is None


# ── on a lesson ──────────────────────────────────────────────────────────────
def test_a_lesson_listens_for_its_own_words(monkeypatch):
    made = lessons.create("AVL rotations", quick=True)
    lessons.set_step(made["id"], 3)
    words = lessons.words_to_listen_for(made["id"])
    here = lessons.get(made["id"])["lesson"]["beats"][3]["beat"]["say"]
    # Only the end of it may be used, so the step on screen and the title are there.
    assert words.endswith(f"{here} AVL tree, balance, rotation. AVL rotations.")
    m = use(monkeypatch, Fake())
    r = client.post(f"/lessons/{made['id']}/hear?languages=es-ES,en", content=sound(), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 200 and r.json() == {"text": "why is it green", "sure": True, "language": "en"}
    assert m.starts[0][1][-2:] == ["AVL", "rotations."]


def test_what_goes_wrong_is_said_in_a_sentence(monkeypatch):
    made = lessons.create("AVL rotations", quick=True)
    url = f"/lessons/{made['id']}/hear"
    assert client.post(url, content=sound()).status_code == 409
    use(monkeypatch, Fake())
    assert client.post("/lessons/ls_gone/hear", content=sound()).status_code == 404
    quiet = client.post(url, content=sound(loud=0.0))
    assert quiet.status_code == 422 and quiet.json()["detail"].startswith("Nothing was heard.")
    long = client.post(url, content=b"0" * (hearing.MAX_BYTES + 1))
    assert long.status_code == 413 and "30 seconds" in long.json()["detail"]


def test_what_was_said_never_touches_the_disk(monkeypatch):
    import tempfile
    made = lessons.create("AVL rotations", quick=True)
    use(monkeypatch, Fake())
    monkeypatch.setattr(tempfile, "SpooledTemporaryFile", lambda *a, **k: pytest.fail("a temporary file"))
    monkeypatch.setattr(tempfile, "NamedTemporaryFile", lambda *a, **k: pytest.fail("a temporary file"))
    # Past the megabyte at which a form upload would be written out.
    assert client.post(f"/lessons/{made['id']}/hear", content=sound(29.5)).status_code == 200


@pytest.mark.skipif(hearing._cached() is None, reason="speech recognition isn't downloaded here")
def test_the_real_one_hears_nothing_in_silence_and_noise():
    model = hearing._load(hearing._cached())
    assert {"en", "es", "de", "hi"} <= set(model.tongues)
    noise = np.random.default_rng(5).standard_normal(48_000).astype(np.float32) * 0.05
    assert hearing._read(model, noise, "AVL rotations.", ("en",)) is None
