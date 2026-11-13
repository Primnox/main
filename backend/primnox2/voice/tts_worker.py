"""Qwen3-TTS worker: run by voice/tts.py with the TTS environment's Python.

Standalone on purpose: it imports nothing from primnox2, because it runs in a
separate environment (scripts/setup_voice.py) whose transformers is the
4.57.3 qwen-tts pins, while the backend is on 5.x.

Protocol, one JSON object per line:
  out  {"ready": true, "speakers": [...], "gpu": b} once, after the model loads
  in   {"id": 1, "text": "...", "speaker": "..."}    a request
  out  {"id": 1, "ok": true, "rate": 24000, "wav": "<base64 16-bit PCM WAV>"}
  out  {"id": 1, "ok": false, "error": "..."}
"""
import base64
import io
import json
import os
import sys
import wave


def _wav(samples, rate: int) -> bytes:
    import numpy as np
    pcm = (np.clip(np.asarray(samples, dtype="float32").reshape(-1), -1, 1) * 32767).astype("<i2").tobytes()
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(rate))
        w.writeframes(pcm)
    return out.getvalue()


def _speakers(model) -> list:
    for name in ("get_supported_speakers", "supported_speakers", "speakers"):
        found = getattr(model, name, None)
        if callable(found):
            found = found()
        if found:
            return list(found)
    return []


def main() -> None:
    # The protocol owns stdout. Libraries print banners and progress there, so
    # everything else is pointed at stderr before any of them is imported.
    out = sys.stdout
    sys.stdout = sys.stderr
    import torch
    from qwen_tts import Qwen3TTSModel
    # Every core: measured on 4 cores, 4 threads made speech in 3.6x real time
    # where 3 took 5.4x, and nothing else heavy runs while a reply is spoken.
    torch.set_num_threads(os.cpu_count() or 1)
    gpu = torch.cuda.is_available()
    model = Qwen3TTSModel.from_pretrained(
        os.getenv("PRIMNOX2_VOICE_TTS", "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"),
        device_map="cuda:0" if gpu else "cpu", dtype=torch.bfloat16 if gpu else torch.float32)
    speakers = _speakers(model)
    out.write(json.dumps({"ready": True, "speakers": speakers, "gpu": gpu}) + "\n")
    out.flush()
    for line in sys.stdin:
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        try:
            wavs, rate = model.generate_custom_voice(
                text=req["text"], language=req.get("language") or "English",
                speaker=req.get("speaker") or ("ryan" if "ryan" in speakers else (speakers or [None])[0]))
            reply = {"id": req.get("id"), "ok": True, "rate": int(rate),
                     "wav": base64.b64encode(_wav(wavs[0], rate)).decode()}
        except Exception as exc:                          # noqa: BLE001 - reported to the caller
            reply = {"id": req.get("id"), "ok": False, "error": f"{type(exc).__name__}: {exc}"}
        out.write(json.dumps(reply) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
