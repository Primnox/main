"""Voice: audio decoding, which engine hears what, and the honest refusals.

The engines are replaced by fakes that say what they were asked: the routing
decisions are the code under test here, and real accuracy is measured
separately on FLEURS (scripts/voice_eval, docs/VOICE.md).
"""
from __future__ import annotations

import io
import sys
import textwrap
import wave

import numpy as np
import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.voice import audio, engines, languages, router, tts


def wav_bytes(seconds=1.0, rate=16000, channels=1, width=2) -> bytes:
    t = np.linspace(0, seconds, int(rate * seconds), endpoint=False)
    tone = 0.3 * np.sin(2 * np.pi * 220 * t)
    frames = np.repeat(tone[:, None], channels, axis=1).reshape(-1)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes((frames * 32767).astype("<i2").tobytes())
    return out.getvalue()


# ── audio ────────────────────────────────────────────────────────────────────
def test_a_stereo_44k_recording_becomes_16k_mono():
    out = audio.decode(wav_bytes(seconds=2.0, rate=44100, channels=2))
    assert out.dtype == np.float32 and abs(len(out) - 32000) <= 1 and float(np.abs(out).max()) <= 1.0


@pytest.mark.parametrize("data, message", [
    (b"", "No audio"),
    (b"not audio at all", "couldn't be read"),
    (wav_bytes(seconds=0.1), "too short"),
])
def test_unusable_audio_is_refused_with_a_reason(data, message):
    with pytest.raises(audio.AudioError, match=message):
        audio.decode(data)


def test_wav_round_trip():
    a = audio.decode(wav_bytes(1.0))
    assert len(audio.decode(audio.to_wav(a))) == len(a)


# ── languages ────────────────────────────────────────────────────────────────
def test_all_22_scheduled_languages_and_english_are_listed():
    assert len(languages.LANGUAGES) == 23
    assert len(languages.WHISPER_CODES) == 15          # 14 scheduled + English
    assert not languages.get("ks").whisper and not languages.get("ks").sravaani


@pytest.mark.parametrize("text, script", [
    ("ମୁଁ ଭଲ ଅଛି", "or"), ("मैं ठीक हूँ", "hi"), ("আমি ভালো আছি", "bn"), ("நான் நலம்", "ta"),
    ("میں ٹھیک ہوں", "ur"), ("I am fine", None), ("", None),
])
def test_the_script_of_a_transcript(text, script):
    assert languages.script_of(text) == script


def test_indic_share():
    assert languages.indic_share("Hello there") == 0.0
    assert languages.indic_share("नमस्ते दोस्त") == 1.0
    # Vowel signs are marks, not letters: क ल ह against Meeting and at.
    assert languages.indic_share("Meeting कल है at 3") == 0.25


# ── routing ──────────────────────────────────────────────────────────────────
class FakeWhisper:
    name = "whisper"
    size = "fake"

    def __init__(self, probs):
        self.probs, self.asked = probs, []

    def available(self):
        return True

    def detect(self, audio):
        return self.probs

    def transcribe(self, audio, language):
        self.asked.append(language)
        return f"whisper heard {language}"


class FakeEngine:
    def __init__(self, name, ok=True, text=None):
        self.name, self.ok, self.text, self.asked = name, ok, text, []
        self.repo = name

    def available(self):
        return self.ok

    def transcribe(self, audio, language=None):
        self.asked.append(language)
        return self.text or f"{self.name} heard {language}"


@pytest.fixture
def fakes(monkeypatch):
    def install(probs, sravaani=False, sravaani_text=None):
        made = {"whisper": FakeWhisper(probs), "moonshine": FakeEngine("moonshine"),
                "sravaani": FakeEngine("sravaani", ok=sravaani, text=sravaani_text)}
        monkeypatch.setattr(engines, "_engines", made)
        return made
    return install


SPEECH = np.zeros(16000, dtype=np.float32)


def test_english_whisper_is_sure_of_goes_to_moonshine(fakes):
    made = fakes([("en", 0.97), ("hi", 0.03)])
    heard = router.transcribe(SPEECH)
    assert (heard.engine, heard.language, heard.uncertain) == ("moonshine", "en", False)
    assert heard.text == "moonshine heard None" or heard.text.startswith("moonshine heard")


def test_hindi_goes_to_whisper_without_sravaani_and_to_sravaani_with_it(fakes):
    made = fakes([("hi", 0.9), ("ur", 0.1)])
    assert router.transcribe(SPEECH).engine == "whisper" and made["whisper"].asked == ["hi"]
    made = fakes([("hi", 0.9), ("ur", 0.1)], sravaani=True, sravaani_text="मैं ठीक हूँ")
    heard = router.transcribe(SPEECH)
    assert (heard.engine, heard.language, heard.text) == ("sravaani", "hi", "मैं ठीक हूँ")


def test_odia_is_named_from_sravaanis_script_when_whisper_cannot_name_it(fakes):
    fakes([("bn", 0.55), ("hi", 0.45)], sravaani=True, sravaani_text="ମୁଁ ଭଲ ଅଛି")
    heard = router.transcribe(SPEECH)
    assert (heard.language, heard.language_name, heard.engine) == ("or", "Odia", "sravaani")


def test_the_same_script_keeps_whispers_name(fakes):
    """Devanagari does not tell Marathi from Hindi; Whisper's name stands."""
    fakes([("mr", 0.8), ("hi", 0.2)], sravaani=True, sravaani_text="मी ठीक आहे")
    assert router.transcribe(SPEECH).language == "mr"


def test_urdu_never_goes_to_sravaani(fakes):
    made = fakes([("ur", 0.9), ("hi", 0.1)], sravaani=True)
    heard = router.transcribe(SPEECH)
    assert heard.engine == "whisper" and made["sravaani"].asked == []


def test_a_weak_detection_is_marked_uncertain_with_the_runners_up(fakes):
    fakes([("as", 0.45), ("bn", 0.40), ("hi", 0.15)])
    heard = router.transcribe(SPEECH)
    assert heard.uncertain and [a["code"] for a in heard.alternatives] == ["bn", "hi"]


def test_a_picked_language_is_used_as_is(fakes):
    made = fakes([("hi", 0.99)])
    heard = router.transcribe(SPEECH, language="mr")
    assert (heard.language, heard.picked, heard.uncertain) == ("mr", True, False)
    assert made["whisper"].asked == ["mr"]


@pytest.mark.parametrize("pick, message", [
    ("or", "Odia needs the SraVaani speech model"),
    ("ks", "No speech engine on this computer can transcribe Kashmiri"),
    ("xx", "isn't a language Primnox listens for"),
])
def test_a_language_nothing_here_can_transcribe_is_refused(fakes, pick, message):
    fakes([("hi", 0.9)])
    with pytest.raises(router.VoiceError, match=message):
        router.transcribe(SPEECH, language=pick)


def test_status_says_what_each_language_needs(fakes):
    fakes([("hi", 1.0)])
    by_code = {l["code"]: l for l in router.status()["languages"]}
    assert by_code["hi"]["recognised"] and by_code["hi"]["detected"]
    assert not by_code["or"]["recognised"] and not by_code["or"]["detected"]
    fakes([("hi", 1.0)], sravaani=True)
    by_code = {l["code"]: l for l in router.status()["languages"]}
    assert by_code["or"]["recognised"] and by_code["or"]["detected"]
    assert by_code["brx"]["recognised"] and not by_code["brx"]["detected"]   # Devanagari: picked, not named


# ── HTTP ─────────────────────────────────────────────────────────────────────
@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_http_transcribe_and_status(client, fakes):
    fakes([("ta", 0.92), ("ml", 0.08)])
    r = client.post("/voice/transcribe", content=wav_bytes(1.0), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 200 and r.json()["language_name"] == "Tamil" and r.json()["engine"] == "whisper"
    assert client.post("/voice/transcribe", content=b"nope").status_code == 400
    assert client.post("/voice/transcribe?language=ks", content=wav_bytes(1.0)).status_code == 400
    status = client.get("/voice/status").json()
    assert len(status["languages"]) == 23 and status["reply_language"] == "en"


def test_http_speak_without_the_speech_model_is_503(client, monkeypatch):
    monkeypatch.setenv("PRIMNOX2_TTS_PYTHON", "/nonexistent/python")
    assert client.post("/voice/speak", json={"text": "hello"}).status_code == 503
    assert client.post("/voice/speak", json={"text": "  "}).status_code == 400


# ── speech out ───────────────────────────────────────────────────────────────
def test_what_gets_read_aloud_has_no_markdown_or_code():
    said = tts._clean("**Done.** See [the doc](https://x.y/z) or https://a.b\n```py\nprint(1)\n```\n# Next")
    assert said == "Done. See the doc or a link (code omitted) Next"


def test_the_worker_protocol(tmp_path, monkeypatch):
    """A stand-in worker that speaks the protocol: ready line, then one WAV per request."""
    fake = tmp_path / "worker.py"
    fake.write_text(textwrap.dedent(f"""
        import base64, json, sys
        print("a library banner on stdout")
        print(json.dumps({{"ready": True, "speakers": ["ryan"], "gpu": False}}), flush=True)
        wav = base64.b64encode({wav_bytes(0.5)!r}).decode()
        for line in sys.stdin:
            req = json.loads(line)
            if req["text"] == "fail":
                print(json.dumps({{"id": req["id"], "ok": False, "error": "boom"}}), flush=True)
            else:
                print(json.dumps({{"id": req["id"], "ok": True, "rate": 16000, "wav": wav}}), flush=True)
    """))
    monkeypatch.setenv("PRIMNOX2_TTS_PYTHON", sys.executable)
    monkeypatch.setattr(tts, "WORKER_SCRIPT", fake)
    try:
        out = tts.speak("Your reminder is set.")
        assert out[:4] == b"RIFF" and tts.status()["speakers"] == ["ryan"] and tts.status()["gpu"] is False
        with pytest.raises(tts.TTSUnavailable, match="boom"):
            tts.speak("fail")
        assert tts.speak("again")[:4] == b"RIFF"          # the worker survives a failed request
    finally:
        tts.shutdown()


# ── replies in English ───────────────────────────────────────────────────────
def _final_text(conversation_id: str, turn_id: str) -> str:
    from primnox2.chat import turns
    row = next(t for t in turns.get_history(conversation_id) if t["turn_id"] == turn_id)
    return (row.get("assistant_message") or {}).get("text") or ""


def test_a_reply_in_hindi_is_asked_once_for_english(conversation, scripted):
    from conftest import run_turn, wait_for_turn
    state = scripted("पानी उबलने का तापमान 100 डिग्री सेल्सियस होता है।", "Water boils at 100 degrees Celsius.")
    tid = run_turn(conversation, "पानी किस तापमान पर उबलता है?")
    assert wait_for_turn(tid) == "completed"
    assert _final_text(conversation, tid) == "Water boils at 100 degrees Celsius." and state["n"] == 2


@pytest.mark.parametrize("request_text, reply", [
    ("translate 'good morning' into Tamil", "காலை வணக்கம்"),
    ("how do I write thank you in Hindi?", "धन्यवाद (dhanyavaad)"),
    ("what does this mean?", 'It means "मैं ठीक हूँ" — I am fine.'),      # quoting is fine
    ("hello", "Hi! What can I do for you?"),
])
def test_replies_that_are_english_or_were_asked_for_are_left_alone(conversation, scripted, request_text, reply):
    from conftest import run_turn, wait_for_turn
    state = scripted(reply)
    tid = run_turn(conversation, request_text)
    assert wait_for_turn(tid) == "completed"
    assert _final_text(conversation, tid) == reply and state["n"] == 1


def test_a_spoken_turn_tells_the_model_the_language(conversation, monkeypatch):
    from conftest import wait_for_turn
    from primnox2.chat import turns
    from primnox2.kernel import scheduler as scheduler_module
    from primnox2.models import gateway
    seen = []

    def fake_stream(messages, usage=None, scrub_map=None, on_thinking=None, route=None,
                    override_profile=None, on_wait=None):
        seen.append(messages)
        yield "Sure, your reminder is set."

    monkeypatch.setattr(gateway, "stream_completion", fake_stream)
    turn = turns.create_turn(conversation, "நாளை காலை ஒன்பது மணிக்கு நினைவூட்டு")
    scheduler_module.enqueue(turn["turn_id"], "chat.reply", {
        "conversation_id": conversation, "text": "நாளை காலை ஒன்பது மணிக்கு நினைவூட்டு",
        "voice": {"language": "ta", "uncertain": False}})
    assert wait_for_turn(turn["turn_id"]) == "completed"
    system = seen[0][0]["content"]
    assert "spoken in Tamil and written down by speech recognition" in system
    assert "Always reply in English" in system


def test_http_turns_keep_only_known_voice_fields(client, monkeypatch):
    from primnox2.kernel import scheduler as scheduler_module
    captured = {}
    monkeypatch.setattr(scheduler_module, "enqueue", lambda tid, kind, payload: captured.update(payload))
    conv = client.post("/conversations", json={"title": "v"}).json()["id"]
    client.post(f"/conversations/{conv}/turns", json={"text": "hi", "voice": {"language": "TE", "uncertain": 1, "x": 9}})
    assert captured["voice"] == {"language": "te", "uncertain": True}
    captured.clear()
    client.post(f"/conversations/{conv}/turns", json={"text": "hi", "voice": {"language": "klingon"}})
    assert captured["text"] == "hi" and "voice" not in captured


def test_a_question_to_the_user_is_asked_in_english():
    """free/gemini-3.8-flash asked its follow-up question in Tamil."""
    from primnox2.tools import runtime
    from primnox2.tools.registry import ToolContext
    ctx = ToolContext(job_id="job_test", turn_id=None, conversation_id=None)
    out = runtime.execute("ask_user", {"question": "நாளைக்கு ஒரு பணியைச் சேர்க்கவா?",
                                       "options": ["ஆம்", "இல்லை"]}, ctx)
    assert out["status"] == "error" and "Ask again in English" in out["output"]


def test_a_reply_still_not_in_english_after_the_check_is_translated(conversation, scripted):
    from conftest import run_turn, wait_for_turn
    state = scripted("पानी 100 डिग्री पर उबलता है।", "जी, पानी 100 डिग्री सेल्सियस पर उबलता है।",
                     "Water boils at 100 degrees Celsius.")
    tid = run_turn(conversation, "पानी किस तापमान पर उबलता है?")
    assert wait_for_turn(tid) == "completed"
    assert _final_text(conversation, tid) == "Water boils at 100 degrees Celsius." and state["n"] == 3



def test_http_detect_names_the_likeliest_languages(client, fakes):
    fakes([("te", 0.7), ("kn", 0.2), ("ta", 0.06), ("ml", 0.04)])
    out = client.post("/voice/detect", content=wav_bytes(1.0)).json()["languages"]
    assert [l["code"] for l in out] == ["te", "kn", "ta"] and out[0]["name"] == "Telugu"
    assert client.post("/voice/detect", content=b"").status_code == 400


@pytest.mark.parametrize("text, empty", [
    ("ृ ृ ृ ृ ृ ृ ृ ृ ृ", True),                              # Whisper on a Hinglish clip, 2026-11-13
    ("", True), ("...", True),
    ("Thank you. Thank you. Thank you. Thank you. Thank you. Thank you.", True),
    ("अब हम देखेंगे की पस्तुदी को सेव कैसे करे हैं", False),
    ("no no no", False), ("ok", False),
])
def test_output_that_is_not_words_counts_as_nothing_heard(text, empty):
    assert router.nothing_heard(text) is empty
