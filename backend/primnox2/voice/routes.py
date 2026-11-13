"""HTTP for voice. Recognition is CPU-heavy, so it runs off the event loop
and one recording at a time: two at once would each take twice as long and
starve the websocket that is streaming a reply."""
from __future__ import annotations

import asyncio
import threading

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from . import audio as voice_audio
from . import router as voice_router
from .engines import EngineUnavailable

router = APIRouter()
_one_at_a_time = threading.Lock()


def _run(data: bytes, language: str | None) -> dict:
    with _one_at_a_time:
        return voice_router.transcribe(voice_audio.decode(data), language).to_dict()


@router.post("/voice/transcribe")
async def transcribe(request: Request, language: str | None = None) -> dict:
    """Body: the recording (WAV, or FLAC). `language`: a code from /voice/status, or omit to detect."""
    data = await request.body()
    try:
        return await asyncio.to_thread(_run, data, language)
    except (voice_audio.AudioError, voice_router.VoiceError, EngineUnavailable) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/voice/detect")
async def detect(request: Request) -> dict:
    """Body: a recording so far. The likeliest languages, best first."""
    data = await request.body()

    def run() -> dict:
        with _one_at_a_time:
            return {"languages": voice_router.detect(voice_audio.decode(data))}
    try:
        return await asyncio.to_thread(run)
    except (voice_audio.AudioError, voice_router.VoiceError, EngineUnavailable) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/voice/status")
def status() -> dict:
    return voice_router.status()


@router.post("/voice/speak")
async def speak(request: Request) -> Response:
    """Body: {"text": "..."}. English speech as WAV, from Qwen3-TTS."""
    from . import tts
    body = await request.json()
    try:
        wav = await asyncio.to_thread(tts.speak, str(body.get("text") or ""))
    except tts.TTSUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(content=wav, media_type="audio/wav")
