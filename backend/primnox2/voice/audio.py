"""Audio in: whatever the microphone or a file gave, as 16 kHz mono float32.

The app records WAV itself (frontend/src/lib/voice.ts), so this needs no
ffmpeg: WAV is read with the standard library, and FLAC/OGG through
soundfile when it is installed.
"""
from __future__ import annotations

import io
import wave

import numpy as np

RATE = 16_000
MAX_SECONDS = 120          # one utterance, not a meeting recording


class AudioError(ValueError):
    pass


def decode(data: bytes) -> np.ndarray:
    if not data:
        raise AudioError("No audio was received.")
    try:
        samples, rate = _read_wav(data)
    except (wave.Error, EOFError):
        try:
            import soundfile as sf
            samples, rate = sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
            samples = samples.mean(axis=1)
        except Exception as exc:                       # noqa: BLE001 - any unreadable file
            raise AudioError("That audio couldn't be read. Send WAV (16-bit PCM) or FLAC.") from exc
    audio = resample(samples.astype(np.float32), rate, RATE)
    if len(audio) < RATE // 4:
        raise AudioError("That recording is too short to hear anything in.")
    if len(audio) > MAX_SECONDS * RATE:
        raise AudioError(f"That recording is longer than {MAX_SECONDS} seconds.")
    return audio


def _read_wav(data: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(data)) as w:
        width, channels, rate = w.getsampwidth(), w.getnchannels(), w.getframerate()
        raw = w.readframes(w.getnframes())
    if width == 2:
        samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 4:
        samples = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    elif width == 1:
        samples = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise wave.Error(f"{width * 8}-bit WAV")
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    return samples, rate


def resample(audio: np.ndarray, rate: int, target: int = RATE) -> np.ndarray:
    """Linear-interpolation resampling. Speech recognisers band-limit their own
    input; the browser already records at 16 kHz, so this mostly runs on files."""
    if rate == target or len(audio) == 0:
        return audio
    n = int(round(len(audio) * target / rate))
    return np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(np.float32)


def to_wav(audio: np.ndarray, rate: int = RATE) -> bytes:
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2").tobytes()
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return out.getvalue()
