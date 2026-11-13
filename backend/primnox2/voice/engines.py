"""The speech engines. Each loads on first use, once, behind a lock, so the app
starts as fast as before and a machine that never uses voice never pays for it.

  Whisper   (faster-whisper, MIT)  names the language; transcribes 14 of the
            22 scheduled languages and English. Size: PRIMNOX2_VOICE_WHISPER.
  Moonshine (MIT)                  English only; small and fast, the default
            for English speech. Size: PRIMNOX2_VOICE_MOONSHINE.
  SraVaani  (MIT, gated download)  20 scheduled languages and 45 more Indian
            languages and dialects. Used only when its weights are already on
            this machine: PRIMNOX2_SRAVAANI_PATH, or the Hugging Face cache.
"""
from __future__ import annotations

import logging
import os
import tempfile
import threading
from pathlib import Path

import numpy as np

from .audio import RATE, to_wav
from .languages import WHISPER_CODES

log = logging.getLogger("primnox2.voice")

WHISPER_SIZE = os.getenv("PRIMNOX2_VOICE_WHISPER", "small")
MOONSHINE_SIZE = os.getenv("PRIMNOX2_VOICE_MOONSHINE", "small")
SRAVAANI_REPO = "ARTPARK-IISc/SraVaani-1.0"


class EngineUnavailable(RuntimeError):
    pass


def _threads() -> int:
    return max(1, min(8, (os.cpu_count() or 2) - 1))


class Whisper:
    name = "whisper"

    def __init__(self, size: str = WHISPER_SIZE):
        self.size = size
        self._model = None
        self._lock = threading.Lock()

    def available(self) -> bool:
        try:
            import faster_whisper  # noqa: F401
            return True
        except ImportError:
            return False

    def _load(self):
        with self._lock:
            if self._model is None:
                if not self.available():
                    raise EngineUnavailable("faster-whisper is not installed.")
                from faster_whisper import WhisperModel
                self._model = WhisperModel(self.size, device="cpu", compute_type="int8", cpu_threads=_threads())
            return self._model

    def detect(self, audio: np.ndarray) -> list[tuple[str, float]]:
        """(language, probability) for the languages Primnox listens for, best
        first, renormalised over that set: a Hindi speaker scored 2% Gujarati
        and 1% Korean has a 97/3 split here, not 97/2/1."""
        _, _, probs = self._load().detect_language(audio)
        ours = [(code, p) for code, p in probs if code in WHISPER_CODES]
        total = sum(p for _, p in ours) or 1.0
        return sorted(((c, p / total) for c, p in ours), key=lambda cp: -cp[1])

    def transcribe(self, audio: np.ndarray, language: str) -> str:
        segments, _ = self._load().transcribe(
            audio, language=language, beam_size=5, vad_filter=True,
            # Whisper invents text on silence; each segment stands alone.
            condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segments).strip()


class Moonshine:
    name = "moonshine"

    def __init__(self, size: str = MOONSHINE_SIZE):
        self.repo = f"moonshine-ai/moonshine-streaming-{size}"
        self._model = None
        self._proc = None
        self._lock = threading.Lock()

    def available(self) -> bool:
        try:
            import transformers
            return hasattr(transformers, "MoonshineStreamingForConditionalGeneration")
        except ImportError:
            return False

    def _load(self):
        with self._lock:
            if self._model is None:
                if not self.available():
                    raise EngineUnavailable("This transformers has no Moonshine Streaming.")
                from transformers import AutoProcessor, MoonshineStreamingForConditionalGeneration
                self._model = MoonshineStreamingForConditionalGeneration.from_pretrained(self.repo).eval()
                self._proc = AutoProcessor.from_pretrained(self.repo)
            return self._model, self._proc

    def transcribe(self, audio: np.ndarray, language: str = "en") -> str:
        import torch
        model, proc = self._load()
        inputs = proc(audio, return_tensors="pt", sampling_rate=RATE)
        # The model card's cap on output length, against hallucination loops.
        max_len = max(8, int(inputs.attention_mask.sum(-1).max().item() * 6.5 / RATE))
        with torch.inference_mode():
            ids = model.generate(**inputs, max_length=max_len)
        return proc.decode(ids[0], skip_special_tokens=True).strip()


class SraVaani:
    name = "sravaani"

    def __init__(self):
        self._model = None
        self._lock = threading.Lock()

    def path(self) -> Path | None:
        """Where the weights are, if they are on this machine. Never downloads:
        the repository is gated, and voice must not fail on a missing token."""
        env = os.getenv("PRIMNOX2_SRAVAANI_PATH", "").strip()
        if env:
            p = Path(env)
            return p if (p / "config.json").exists() else None
        try:
            from huggingface_hub import snapshot_download
            p = Path(snapshot_download(SRAVAANI_REPO, local_files_only=True))
            return p if (p / "config.json").exists() else None
        except Exception:                                   # noqa: BLE001 - not cached, no hub
            return None

    def available(self) -> bool:
        return self.path() is not None

    def _load(self):
        with self._lock:
            if self._model is None:
                path = self.path()
                if path is None:
                    raise EngineUnavailable("SraVaani's weights are not on this machine.")
                import torch
                from transformers import AutoModel
                self._model = AutoModel.from_pretrained(str(path), trust_remote_code=True).to(
                    "cuda" if torch.cuda.is_available() else "cpu").eval()
            return self._model

    def transcribe(self, audio: np.ndarray, language: str | None = None) -> str:
        model = self._load()
        # Its published interface takes file paths.
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(to_wav(audio))
            name = f.name
        try:
            hyps = model.transcribe(name, return_hypotheses=True)
        finally:
            os.unlink(name)
        first = hyps[0] if isinstance(hyps, (list, tuple)) and hyps else hyps
        return str(getattr(first, "text", first) or "").strip()


_engines: dict[str, object] = {}
_engines_lock = threading.Lock()


def engine(name: str):
    with _engines_lock:
        if name not in _engines:
            if name == "cloud":
                from .cloud import Cloud
                _engines[name] = Cloud()
            else:
                _engines[name] = {"whisper": Whisper, "moonshine": Moonshine, "sravaani": SraVaani}[name]()
        return _engines[name]
