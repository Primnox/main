"""One recording in, one transcript out, with the language it was in.

1. The language: the one the person picked, or Whisper's detection over the 22
   scheduled languages and English.
2. The engine: English that Whisper is sure of goes to Moonshine; anything
   else to SraVaani when its weights are here (it writes each language in its
   own script, which then corrects the language name: Whisper cannot name
   Odia, SraVaani writes it in Odia script); otherwise to Whisper in the
   detected language.
3. Honesty: a detection below UNCERTAIN_BELOW is marked uncertain, with the
   runner-up languages, so the app can ask "Was that Marathi?" rather than
   send a confident-looking guess. A language no engine here can transcribe
   is refused with the reason, not transcribed by an engine that cannot.
"""
from __future__ import annotations

import os
import time
import unicodedata
from dataclasses import asdict, dataclass, field

import numpy as np

from . import engines, languages, tts

ENGLISH_SURE = float(os.getenv("PRIMNOX2_VOICE_ENGLISH_SURE", "0.80"))
UNCERTAIN_BELOW = float(os.getenv("PRIMNOX2_VOICE_UNCERTAIN_BELOW", "0.60"))

# Languages written in the same script: SraVaani's script tells Devanagari from
# Tamil, not Hindi from Marathi, so within a group Whisper's name stands.
SAME_SCRIPT = {
    "hi": {"hi", "mr", "ne", "sa", "kok", "mai", "doi", "brx"},
    "bn": {"bn", "as", "mni"},
    "ur": {"ur", "sd", "ks"},
}


# Languages outside Whisper whose script is theirs alone, so SraVaani's
# transcript names them: Odia, Santali (Ol Chiki), Manipuri (Meitei Mayek).
SCRIPT_NAMED = {"or", "sat", "mni"}


class VoiceError(ValueError):
    pass


@dataclass
class Heard:
    text: str
    language: str
    language_name: str
    confidence: float
    engine: str
    uncertain: bool
    picked: bool                       # the person chose the language
    alternatives: list[dict] = field(default_factory=list)
    seconds: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


def nothing_heard(text: str) -> bool:
    """Output that is not words: what a model writes for noise or silence.

    Measured on Hinglish speech (scripts/voice_eval, 2026-11-13): one clip of
    thirty came back from Whisper as "ृ ृ ृ ृ ृ ृ ृ ृ ृ", a vowel sign with no
    letter, which would have gone into the message box. Whisper's other habit
    is one phrase over and over. Fewer than two letters, or six or more words
    made of a third as many different words (one phrase looped), count as
    nothing heard."""
    letters = sum(unicodedata.category(c).startswith("L") for c in text)
    if letters < 2:
        return True
    words = ["".join(c for c in w if unicodedata.category(c)[0] in "LMN").lower() for w in text.split()]
    words = [w for w in words if w]
    return len(words) >= 6 and len(set(words)) / len(words) <= 1 / 3


def _alternatives(probs: list[tuple[str, float]], skip: str) -> list[dict]:
    return [{"code": c, "name": languages.BY_CODE[c].name, "p": round(p, 3)}
            for c, p in probs if c != skip][:3]


def _by_script(text: str, guess: str) -> str:
    script = languages.script_of(text)
    if script is None:
        return guess
    if guess in SAME_SCRIPT.get(script, {script}):
        return guess
    return script


def transcribe(audio: np.ndarray, language: str | None = None) -> Heard:
    started = time.time()
    whisper = engines.engine("whisper")
    sravaani = engines.engine("sravaani")
    picked = language not in (None, "", "auto")
    probs: list[tuple[str, float]] = []

    if picked:
        lang = languages.get(language)
        if lang is None:
            raise VoiceError(f"{language!r} isn't a language Primnox listens for.")
        code, confidence = lang.code, 1.0
    else:
        if not whisper.available():
            raise VoiceError("Speech recognition isn't installed (faster-whisper is missing).")
        probs = whisper.detect(audio)
        if not probs:
            raise VoiceError("No speech was recognised in that recording.")
        code, confidence = probs[0]

    # Not for a language SraVaani lacks (Urdu, Kashmiri), detected or picked.
    use_sravaani = languages.BY_CODE[code].sravaani and (code != "en" or confidence < ENGLISH_SURE) \
        and sravaani.available()
    if use_sravaani:
        text, name = sravaani.transcribe(audio, code), "sravaani"
        if not picked:
            corrected = _by_script(text, code)
            if corrected != code:
                code, confidence = corrected, max(confidence, UNCERTAIN_BELOW)
    elif code == "en" and (picked or confidence >= ENGLISH_SURE) and engines.engine("moonshine").available():
        text, name = engines.engine("moonshine").transcribe(audio), "moonshine"
    elif code in languages.WHISPER_CODES and whisper.available():
        text, name = whisper.transcribe(audio, code), "whisper"
    else:
        lang = languages.BY_CODE[code]
        raise VoiceError(f"{lang.name} needs the SraVaani speech model, which isn't on this computer yet."
                         if lang.sravaani else f"No speech engine on this computer can transcribe {lang.name}.")

    lang = languages.BY_CODE[code]
    if nothing_heard(text or ""):
        text = ""
    return Heard(text=text, language=code, language_name=lang.name, confidence=round(confidence, 3),
                 engine=name, uncertain=not picked and confidence < UNCERTAIN_BELOW, picked=picked,
                 alternatives=_alternatives(probs, code), seconds=round(time.time() - started, 2))


def detect(audio: np.ndarray) -> list[dict]:
    """Which language this is, best first: for live captions, which name the
    language once early in a recording and then transcribe in it."""
    whisper = engines.engine("whisper")
    if not whisper.available():
        raise VoiceError("Speech recognition isn't installed (faster-whisper is missing).")
    return [{"code": c, "name": languages.BY_CODE[c].name, "p": round(p, 3)} for c, p in whisper.detect(audio)[:3]]


def status() -> dict:
    """What each engine can do on this machine, for Settings and the mic button."""
    w, m, s = (engines.engine(n) for n in ("whisper", "moonshine", "sravaani"))
    have_s = s.available()
    return {
        "engines": {
            "whisper": {"available": w.available(), "model": getattr(w, "size", None)},
            "moonshine": {"available": m.available(), "model": getattr(m, "repo", None)},
            "sravaani": {"available": have_s, "model": engines.SRAVAANI_REPO},
        },
        "languages": [
            {"code": lang.code, "name": lang.name, "native": lang.native,
             "recognised": lang.whisper or (have_s and lang.sravaani),
             # Whisper names its 14; with SraVaani, a language with a script of
             # its own (Odia, Santali, Meitei) is named from the transcript too.
             "detected": lang.whisper or (have_s and lang.code in SCRIPT_NAMED)}
            for lang in languages.LANGUAGES
        ],
        "reply_language": "en",
        "tts": tts.status(),
    }
