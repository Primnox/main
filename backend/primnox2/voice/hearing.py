"""Speech into words, on this computer.

A browser's own speech recognition sends what was said to Google or Microsoft,
which a local-first app must not do. Whisper runs here instead, through the
transformers and torch the Privacy Mirror already brings. Nothing said is kept:
the sound lives in memory for the second or two it takes, and is never written
to disk or logged.

`whisper-base` is small enough to fetch once (290 MB) and takes about half a
second for a question on four CPU cores. Alone it trips on the words a lesson
is about: "Dakes Refale" for Dijkstra, "Cora fill" for chlorophyll. Whisper
takes the text said before as a hint, so `hear` wants the words of what the
person is looking at. Words wrong, on study questions read by synthetic voices
(measured 2026-12-22; real voices and microphones were not):

    built-in lessons, 10 recordings     5.3% alone    2.1% with the lesson's words
    ten topics, 22 recordings           8.9% alone    1.0% with a fitting sentence
    the 970 MB model, the same 22       4.4% alone    and ten times slower

The hint can also mislead: with English around it, a question in Spanish came
out translated. So a reading that isn't sure is made again without it and the
likelier one kept, and `sure` says whether the words can be used as they are or
should be looked at first.
"""
from __future__ import annotations

import io
import logging
import os
import threading
import time
import wave
import zlib
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

MODEL = "openai/whisper-base"
# Pinned, so what runs here is what was measured, whatever its page says later.
REVISION = "e37978b90ca9030d5170a5c07aadb050351a65bb"
FILES = ("added_tokens.json", "config.json", "generation_config.json", "merges.txt", "model.safetensors",
         "normalizer.json", "preprocessor_config.json", "special_tokens_map.json", "tokenizer.json",
         "tokenizer_config.json", "vocab.json")
SIZE = 294_777_000

RATE = 16_000
# Whisper hears thirty seconds at a time, and a question is shorter than that.
MAX_SECONDS = 30
MIN_SECONDS = 0.3
MAX_BYTES = MAX_SECONDS * RATE * 2 + 4096     # with room for the file's own header
TOO_LONG = f"That was longer than {MAX_SECONDS} seconds. Ask it in fewer words."
MAX_TOKENS = 160
HINT_TOKENS = 200
MAX_CHARS = 500

# Average log-probability of a word piece. Of 88 recordings, half with noise laid
# over them, 61 of the 64 above -0.2 had the words right and 8 of the 24 below it.
SURE = -0.2         # at or above: the words are used as they are
DOUBTFUL = -0.7     # below, and Whisper thinks nobody spoke: nobody did
HOPELESS = -1.2     # below: nothing that could be made out
NO_SPEECH = 0.6     # Whisper's own threshold for "nobody is speaking"
# A language nobody here is known to use has to be this likely: a strong accent
# otherwise turns a short English question into Welsh.
STRANGE_LANGUAGE = 0.85

# It weighs as much in memory as a browser tab with a video. Given back after this.
IDLE_S = 600


class HearingError(Exception):
    """Why nothing was heard, in words for the person."""


class NotReady(HearingError):
    pass


@dataclass(frozen=True)
class Heard:
    text: str
    sure: bool
    language: str


# ── getting it ready ─────────────────────────────────────────────────────────
_lock = threading.Lock()
_hearing = threading.Lock()
_model = None
_used = 0.0
_state = {"loading": False, "downloading": False, "reason": None}


def _cached() -> str | None:
    """The folder it was downloaded to, if all of it is there."""
    try:
        from huggingface_hub import snapshot_download
        folder = snapshot_download(MODEL, revision=REVISION, allow_patterns=list(FILES), local_files_only=True)
    except Exception:                                       # noqa: BLE001 - not there, or only partly
        return None
    return folder if all(os.path.exists(os.path.join(folder, f)) for f in FILES) else None


def _so_far() -> int:
    """Bytes downloaded, by looking: the library says files, not bytes, and one
    file is nearly all of it."""
    try:
        from huggingface_hub import constants
        blobs = Path(constants.HF_HUB_CACHE) / f"models--{MODEL.replace('/', '--')}" / "blobs"
        return min(SIZE, sum(f.stat().st_size for f in blobs.iterdir() if f.is_file()))
    except OSError:
        return 0


def _fetch() -> str:
    from huggingface_hub import snapshot_download
    return snapshot_download(MODEL, revision=REVISION, allow_patterns=list(FILES))


def _load(folder: str):
    return _Whisper(folder)


def status() -> dict:
    """`off` (not asked for yet), `getting`, `ready` or `failed`, with how much of
    the one download is here."""
    with _lock:
        loading, downloading, reason = _state["loading"], _state["downloading"], _state["reason"]
        ready = _model is not None
    state = "ready" if ready else "getting" if loading else "failed" if reason else "off"
    return {"state": state, "downloading": downloading, "reason": reason,
            "got_mb": round(_so_far() / 1e6) if downloading else 0, "size_mb": round(SIZE / 1e6)}


def prepare(*, background: bool = True) -> dict:
    """Download it if it isn't here, and load it. Asked again after a failure, it tries again."""
    global _used
    with _lock:
        _used = time.monotonic()
        start = _model is None and not _state["loading"]
        if start:
            _state.update(loading=True, downloading=False, reason=None)
    if start:
        if background:
            threading.Thread(target=_get_ready, name="voice-model", daemon=True).start()
        else:
            _get_ready()
    return status()


def _get_ready() -> None:
    global _model
    made, reason = None, None
    try:
        folder = _cached()
        if folder is None:
            with _lock:
                _state["downloading"] = True
            try:
                folder = _fetch()
            except Exception:                               # noqa: BLE001
                log.warning("speech recognition could not be downloaded", exc_info=True)
                reason = ("Speech recognition couldn’t be downloaded. Check that this computer is online and has "
                          "300 MB free, then press the microphone again.")
        if folder is not None:
            try:
                made = _load(folder)
            except Exception:                               # noqa: BLE001
                log.warning("speech recognition could not be started", exc_info=True)
                reason = "Speech recognition couldn’t start on this computer. Type your question instead."
    finally:
        with _lock:
            _model = made
            _state.update(loading=False, downloading=False, reason=reason if made is None else None)
    if made is not None:
        _rest_later()


def _rest_later() -> None:
    timer = threading.Timer(IDLE_S, _rest)
    timer.daemon = True
    timer.start()


def _rest() -> None:
    """Give the memory back once nobody has spoken for a while."""
    global _model
    with _lock:
        if _model is None:
            return
        if time.monotonic() - _used >= IDLE_S:
            _model = None
            return
    _rest_later()


# ── hearing ──────────────────────────────────────────────────────────────────
def samples(sound: bytes):
    """16 kHz, one channel, 16 bits a sample: what the window sends."""
    import numpy as np
    try:
        with wave.open(io.BytesIO(sound)) as w:
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2):
                raise HearingError("That recording couldn’t be read. Try saying it again.")
            if w.getnframes() > RATE * MAX_SECONDS:
                raise HearingError(TOO_LONG)
            data = w.readframes(w.getnframes())
    except (wave.Error, EOFError) as e:
        raise HearingError("That recording couldn’t be read. Try saying it again.") from e
    return np.frombuffer(data[:len(data) // 2 * 2], np.int16).astype(np.float32) / 32768


def hear(sound: bytes, *, hint: str = "", languages: tuple[str, ...] = ()) -> Heard:
    """The words in a recording. `hint` is what the person is looking at;
    `languages` the ones they are known to use, likeliest first."""
    global _used
    said = samples(sound)
    with _lock:
        model, _used = _model, time.monotonic()
    if model is None:
        raise NotReady("Speech recognition isn’t ready yet. Press the microphone again in a moment.")
    nothing = HearingError("Nothing was heard. Check that the right microphone is on, then try again.")
    if len(said) < RATE * MIN_SECONDS or float(abs(said).max()) < 0.002:
        raise nothing
    with _hearing:
        return _read(model, said, hint, languages) or _raise(nothing)


def _raise(e: Exception):
    raise e


def _read(model, said, hint: str, languages: tuple[str, ...]) -> Heard | None:
    sound = model.encode(said)
    language = _language(model.languages(sound), languages)
    best = _decode(model, sound, language, model.words(hint)[-HINT_TOKENS:] if hint.strip() else [])
    if hint.strip() and (best.likely < SURE or not best.text):
        plain = _decode(model, sound, language, [])
        if plain.text and (plain.likely > best.likely or not best.text):
            best = plain
    if not best.text or best.likely < HOPELESS or (best.nobody > NO_SPEECH and best.likely < DOUBTFUL):
        return None
    return Heard(best.text[:MAX_CHARS], best.likely >= SURE, language)


def _language(chances: dict[str, float], known: tuple[str, ...]) -> str:
    best = max(chances, key=chances.get)
    known = tuple(k for k in known if k in chances)
    if not known or best in known or chances[best] >= STRANGE_LANGUAGE:
        return best
    return max(known, key=chances.get)


@dataclass(frozen=True)
class _Reading:
    text: str
    likely: float   # average log-probability of what was written
    nobody: float   # how likely it is that nobody spoke


def _decode(model, sound, language: str, hint: list[int]) -> _Reading:
    """The likeliest words, one piece after another."""
    start = model.start(language, hint)
    rows, past = model.step(sound, start, None)
    nobody = model.chance_nobody(rows[model.sot_at(start)])
    out, total = [], 0.0
    row = rows[-1]
    while True:
        piece, chance = model.likeliest(row, first=not out)
        total += chance
        if piece == model.end or len(out) >= MAX_TOKENS:
            break
        out.append(piece)
        rows, past = model.step(sound, [piece], past)
        row = rows[-1]
    text = " ".join(model.text(out).split())
    raw = text.encode()
    # The same few words over and over is what Whisper makes of a noise.
    stuck = len(raw) > 40 and len(raw) / len(zlib.compress(raw)) > 2.4
    return _Reading("" if stuck else text, total / (len(out) + 1), nobody)


class _Whisper:
    """Whisper, one step at a time. Its own `generate` hides what is needed here
    (how likely the words are, whether anyone spoke) behind settings that have
    changed name between versions."""

    def __init__(self, folder: str) -> None:
        import inspect
        import torch
        from transformers import WhisperFeatureExtractor, WhisperForConditionalGeneration, WhisperTokenizerFast
        self.torch = torch
        self.tokenizer = WhisperTokenizerFast.from_pretrained(folder)
        self.ears = WhisperFeatureExtractor.from_pretrained(folder)
        # .float(): newer transformers keep a checkpoint's own dtype, and a CPU
        # can't multiply halves (the same trap as memory/embeddings.py).
        self.net = WhisperForConditionalGeneration.from_pretrained(folder).float().eval()
        # What it has worked out so far goes back in under a name that is changing:
        # 5.x warns that `past_key_values` goes in 5.40, older ones know no other.
        takes = inspect.signature(self.net.forward).parameters
        self.keep = "cache" if "cache" in takes else "past_key_values"
        made = self.net.generation_config
        token = self.tokenizer.convert_tokens_to_ids
        self.end, self.sot = token("<|endoftext|>"), token("<|startoftranscript|>")
        self.before, self.plain = token("<|startofprev|>"), token("<|notimestamps|>")
        self.task, self.nobody = token("<|transcribe|>"), token("<|nospeech|>")
        self.tongues = {k.strip("<|>"): v for k, v in made.lang_to_id.items()}
        size = self.net.config.vocab_size
        never = torch.zeros(size, dtype=torch.bool)
        never[[t for t in (made.suppress_tokens or []) if 0 <= t < size]] = True
        never[self.plain:] = True                           # timestamps
        self.never = never
        self.never_first = never.clone()
        self.never_first[[t for t in (made.begin_suppress_tokens or []) if 0 <= t < size]] = True

    def encode(self, said):
        with self.torch.inference_mode():
            heard = self.ears(said, sampling_rate=RATE, return_tensors="pt").input_features.float()
            return self.net.get_encoder()(heard).last_hidden_state

    def step(self, sound, tokens: list[int], past):
        with self.torch.inference_mode():
            out = self.net(encoder_outputs=(sound,), decoder_input_ids=self.torch.tensor([tokens]),
                           use_cache=True, **{self.keep: past})
        kept = getattr(out, self.keep, None)
        return out.logits[0], out.past_key_values if kept is None else kept

    def languages(self, sound) -> dict[str, float]:
        rows, _ = self.step(sound, [self.sot], None)
        ids = list(self.tongues.values())
        return dict(zip(self.tongues, rows[-1][ids].softmax(-1).tolist()))

    def words(self, text: str) -> list[int]:
        return self.tokenizer(" " + text.strip(), add_special_tokens=False).input_ids

    def start(self, language: str, hint: list[int]) -> list[int]:
        return ([self.before] + hint if hint else []) + [self.sot, self.tongues[language], self.task, self.plain]

    def sot_at(self, start: list[int]) -> int:
        return start.index(self.sot)

    def chance_nobody(self, row) -> float:
        return float(row.softmax(-1)[self.nobody])

    def likeliest(self, row, *, first: bool) -> tuple[int, float]:
        chances = row.masked_fill(self.never_first if first else self.never, float("-inf")).log_softmax(-1)
        piece = int(chances.argmax())
        return piece, float(chances[piece])

    def text(self, tokens: list[int]) -> str:
        return self.tokenizer.decode(tokens, skip_special_tokens=True, clean_up_tokenization_spaces=False)
