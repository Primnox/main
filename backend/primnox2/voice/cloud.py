"""Speech recognition by a cloud service, only when the user chooses one.

Voice stays on this computer by default (Whisper, voice/engines.py), and a
recording is never sent anywhere unless Settings › Voice names a speech
service. Then two ways, because providers differ:

  transcriptions   POST {url}/audio/transcriptions, OpenAI's speech-to-text
                   route, which OpenAI, Groq (Whisper large-v3) and others
                   serve. Returns the text and the language it heard.

  chat-audio       POST {url}/chat/completions with the recording as an
                   input_audio part, for models that take audio in a chat
                   (Gemini, GPT-4o audio). Asked for JSON: language and text.

Where it goes: the address in Settings › Voice, with its own key or, if none,
the chat provider's key. Never the chat provider by default. Measured
2026-11-13: APInex serves neither route (no transcriptions; its free Gemini
returns 502 for audio).
"""
from __future__ import annotations

import base64
import json
import os
import re
from urllib.parse import urlparse

import httpx
import numpy as np

from .audio import to_wav
from . import languages

PROTOCOLS = ("transcriptions", "chat-audio")
DEFAULT_MODEL = "whisper-1"
TIMEOUT_S = 60.0

_SYSTEM = ("You are a speech recognizer. Transcribe the audio exactly as spoken, in the language and "
           "script spoken (Devanagari for Hindi, Tamil script for Tamil, Latin for English), with no "
           "translation and no commentary. Reply with JSON only: "
           '{"language": "<ISO 639-1 code>", "text": "<transcript>"}.')


class CloudSpeechError(RuntimeError):
    pass


def settings() -> dict:
    """Where recordings go, read on every use so a change in Settings applies
    to the next recording."""
    url = (os.getenv("PRIMNOX2_VOICE_CLOUD_URL") or "").strip()
    key = (os.getenv("PRIMNOX2_VOICE_CLOUD_KEY") or "").strip()
    # Only a service the user named: a recording is never sent to the chat
    # provider just because one is set up.
    shared = bool(url) and url.rstrip("/") == (os.getenv("PRIMNOX_BASE_URL") or "").strip().rstrip("/")
    if url and not key:
        key = (os.getenv("PRIMNOX_API_KEY") or "").strip()
    protocol = (os.getenv("PRIMNOX2_VOICE_CLOUD_PROTOCOL") or "transcriptions").strip().lower()
    return {"url": url.rstrip("/"), "key": key, "shared": shared,
            "model": (os.getenv("PRIMNOX2_VOICE_CLOUD_MODEL") or DEFAULT_MODEL).strip(),
            "protocol": protocol if protocol in PROTOCOLS else "transcriptions"}


def _code(name: "str | None") -> "str | None":
    """"hindi", "Hindi" or "hi" -> "hi"; None when it is not one we list."""
    if not name:
        return None
    name = name.strip().lower()
    if languages.get(name):
        return languages.get(name).code
    for lang in languages.LANGUAGES:
        if lang.name.lower() == name:
            return lang.code
    return None


class Cloud:
    name = "cloud"

    def available(self) -> bool:
        s = settings()
        return bool(s["url"] and s["key"])

    def where(self) -> "str | None":
        return urlparse(settings()["url"]).hostname

    def transcribe(self, audio: np.ndarray, language: "str | None" = None) -> "tuple[str, str | None]":
        """(text, language code it heard, or None when the service did not say)."""
        s = settings()
        if not (s["url"] and s["key"]):
            raise CloudSpeechError("Speech recognition needs a cloud speech service: add one in Settings › Voice.")
        wav = to_wav(audio)
        try:
            if s["protocol"] == "chat-audio":
                return self._chat_audio(s, wav, language)
            return self._transcriptions(s, wav, language)
        except httpx.HTTPStatusError as e:
            host = urlparse(s["url"]).hostname
            if e.response.status_code in (404, 405):
                raise CloudSpeechError(f"{host} doesn't offer speech recognition. Choose a speech service in "
                                       "Settings › Voice.") from e
            if e.response.status_code in (401, 403):
                raise CloudSpeechError(f"{host} refused the speech request: check its key in Settings › Voice.") from e
            if e.response.status_code == 402:
                raise CloudSpeechError(f"{host} needs credit or a subscription for speech recognition.") from e
            raise CloudSpeechError(f"{host} couldn't transcribe that ({e.response.status_code}). Try again.") from e
        except httpx.HTTPError as e:
            raise CloudSpeechError(f"The speech service couldn't be reached: {e}") from e

    def _transcriptions(self, s: dict, wav: bytes, language: "str | None") -> "tuple[str, str | None]":
        data = {"model": s["model"], "response_format": "verbose_json", "temperature": "0"}
        if language:
            data["language"] = language
        r = httpx.post(f"{s['url']}/audio/transcriptions", headers={"Authorization": f"Bearer {s['key']}"},
                       data=data, files={"file": ("speech.wav", wav, "audio/wav")}, timeout=TIMEOUT_S)
        r.raise_for_status()
        body = r.json()
        return str(body.get("text") or "").strip(), language or _code(body.get("language"))

    def _chat_audio(self, s: dict, wav: bytes, language: "str | None") -> "tuple[str, str | None]":
        system = _SYSTEM + (f" The language is {languages.BY_CODE[language].name}." if language else "")
        body = {"model": s["model"], "temperature": 0, "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": [{"type": "input_audio", "input_audio": {
                "data": base64.b64encode(wav).decode(), "format": "wav"}}]}]}
        r = httpx.post(f"{s['url']}/chat/completions", headers={"Authorization": f"Bearer {s['key']}"},
                       json=body, timeout=TIMEOUT_S)
        r.raise_for_status()
        reply = (r.json().get("choices") or [{}])[0].get("message", {}).get("content") or ""
        found = re.search(r"\{.*\}", reply, re.S)
        try:
            parsed = json.loads(found.group(0)) if found else {}
        except json.JSONDecodeError:
            parsed = {}
        text = str(parsed.get("text") if parsed else reply).strip()
        return text, language or _code(parsed.get("language"))
