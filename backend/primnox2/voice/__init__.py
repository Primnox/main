"""Voice: speech in any Indian language (or English) in, English out.

    microphone ─► audio.py (16 kHz mono) ─► router.py ─► engine ─► transcript ─► chat
                                              │
                         Whisper names the language, then the audio goes to
                         Moonshine (English), SraVaani (Indian languages, when
                         its weights are on this machine) or Whisper itself.

Replies are in English whatever was spoken (kernel/scheduler.py), and
tts.py can read them aloud with Qwen3-TTS.
"""
