# Voice: speak any Indian language, hear back English

Status: built and measured on 2026-11-13. Recognition and spoken replies run on this
computer; nothing is sent to a speech service. The engine for Indian languages
(SraVaani) is wired in but **not yet measured or enabled**: its download is gated and
needs a Hugging Face token, which this build was made without.

## What happens

```
microphone ─► 16 kHz WAV (frontend/src/lib/voice.ts)
          ─► POST /voice/transcribe (backend/primnox2/voice/routes.py)
          ─► Whisper names the language over the 22 scheduled languages + English
          ─► English it is sure of ──► Moonshine
             another language ──────► SraVaani, if its weights are here (its script then
                                      corrects the language name: Odia, Gujarati, …)
                                  └─► else Whisper in that language (warned as low accuracy)
          ─► transcript in the message box, "Heard in Tamil · 92% sure", language picker
          ─► sent with {language, uncertain}; the model is told it was spoken
          ─► reply in English (prompt + one check + one translation, see below)
          ─► read aloud: Qwen3-TTS on a GPU, the system voice otherwise
```

The transcript is never sent on its own: speech recognition makes mistakes, on some
languages many, so it lands in the message box to be read, fixed, or re-run in the
language that was actually spoken.

While you speak, a live caption shows the language (named once, from the first 2.5 s,
`POST /voice/detect`) and what has been heard so far, re-transcribed about every
1.2 s in that language. Each step waits for the last, so on a slow engine it updates
less often instead of falling behind. Stop runs the full detection and transcript,
which is what goes in the message box. Settings › Voice shows which engines are on
the computer, which languages are good, rough or missing, and the voice for replies.

## Engines

| Engine | Job | Size | Licence | Download |
|---|---|---|---|---|
| Whisper small (faster-whisper, int8) | names the language; transcribes when nothing better is here | 244M | MIT | open |
| Moonshine Streaming small | English | 123M | MIT | open |
| SraVaani 1.0 (IISc / ARTPARK) | 20 scheduled languages + 45 more Indian languages and dialects | 430M | MIT | **gated** |
| Qwen3-TTS 12Hz 0.6B CustomVoice | spoken replies, English (speaker `ryan`) | 0.6B | Apache-2.0 | open |

Not used, and why: Meta MMS (the one detector covering all 22 languages) is CC-BY-NC,
non-commercial; AI4Bharat IndicConformer is gated like SraVaani; Whisper large-v3-turbo
was measured (below) and is no better at Indian languages while being slower.

Qwen3-TTS runs in its own process and Python environment (`voice/tts_worker.py`):
`qwen-tts` 0.1.1 pins transformers 4.57.3 and fails on the backend's 5.x (a decorator's
call form, then config attributes), while Moonshine Streaming needs 5.x.

## Measured

Google FLEURS test recordings (CC-BY-4.0), the first N of each language's test split;
4 CPU cores, no GPU. CER is character error rate, the fairer measure for Indic scripts;
WER is words. Scripts and raw results: `scripts/voice_eval/`.

### Naming the language: Whisper small, 25 clips each

| Language | Right | Most often taken for |
|---|---|---|
| English | 100% | — |
| Bengali | 96% | Hindi 1 |
| Kannada | 96% | Malayalam 1 |
| Malayalam | 96% | Marathi 1 |
| Tamil | 96% | Malayalam 1 |
| Nepali | 92% | Hindi 2 |
| Hindi | 88% | Urdu 3 |
| Marathi | 88% | Hindi 2 |
| Telugu | 88% | Punjabi, Kannada, Malayalam |
| Punjabi | 72% | Hindi 5 |
| Gujarati | 60% | Punjabi 4, Marathi 2, Nepali 2 |
| Assamese | 0% | Bengali 22 (same script, closely related) |
| Odia | 0% | Nepali 11, Bengali 10 (Whisper has no Odia) |
| Sindhi | 0% | Hindi 10, Punjabi 7, Urdu 6 |
| Urdu | 0% | Hindi 25 (spoken Hindustani is shared) |

With SraVaani present, a wrong guess across scripts is corrected from the transcript's
script (Gujarati taken for Punjabi comes back as Gujarati; Odia is named from Odia
script). Within a script it is not: Assamese/Bengali and Hindi/Urdu stay as guessed,
and the picker in the message box is how to correct them.

Whisper large-v3-turbo names languages worse (Assamese 0%, Bengali 25%, Gujarati 17%,
12 clips each) and was stopped after four languages.

### Transcription

| Language | Engine | Clips | WER | CER | Speed (× real time) |
|---|---|---|---|---|---|
| English | Moonshine small | 25 | 10.0 | 4.9 | 0.09 |
| English | Whisper small | 25 | 7.4 | 3.1 | 0.30 |
| English | Whisper large-v3-turbo | 12 | 4.5 | 2.5 | 0.94 |
| Hindi | Whisper small | 8 | 56.7 | 23.8 | 0.57 |
| Tamil | Whisper small | 8 | 80.3 | 28.6 | 0.43 |
| Marathi | Whisper small | 8 | 107.1 | 72.9 | 0.75 |
| Telugu | Whisper small | 8 | 100.0 | 83.4 | 0.45 |
| Kannada | Whisper small | 8 | 100.0 | 84.1 | 0.36 |
| Malayalam | Whisper small | 8 | 111.7 | 93.6 | 0.31 |
| Bengali | Whisper small | 25 | 116.5 | 99.2 | 4.2* |
| Assamese | Whisper small | 25 | 120.6 | 98.5 | 4.5* |
| Bengali | Whisper large-v3-turbo | 12 | 97.0 | 67.6 | 1.10 |
| Gujarati | Whisper large-v3-turbo | 12 | 100.0 | 74.4 | 1.79 |
| Assamese | Whisper large-v3-turbo | 12 | 102.3 | 93.3 | 0.91 |

\* first run, before the app's loop guards (voice activity filter, n-gram and length caps).

**What this means:** English is reliable. Hindi and Tamil are readable but need
checking. Every other Indian language needs SraVaani: Whisper's transcripts of them are
mostly wrong, which is why the app warns on them. SraVaani's own published averages
(its model card, its test sets, not re-measured here): Hindi 12.4 WER, Bengali 19.8,
Gujarati 19.0, Marathi 19.7, Tamil 26.2, Telugu 25.1, Kannada 27.4, Malayalam 27.7,
Odia 25.7, Assamese 19.4.

Not measured at all: Bodo, Dogri, Konkani, Kashmiri, Maithili, Manipuri, Sanskrit and
Santali. FLEURS has no recordings of them and the sets that do (IndicVoices) are gated.

### Live, through the app

- The real microphone path in Chromium, a FLEURS clip as the microphone: English came
  back word for word ("…lag behind by twenty-five to thirty years") 7 s after Stop,
  model load included. Hindi: "Heard in Hindi · 89% sure", the transcript close with
  mistakes, and the warning shown.
- A spoken Tamil question ("what work do I have tomorrow?") on free/gemini-3.8-flash:
  it checked tomorrow's calendar and answered in English.
- A spoken Hindi turn on the same model: answered in Hindi, asked for English, answered
  in Hindi again, then translated; the user saw English.

### Code-switched speech (Hinglish)

30 clips from the `hinglish_clean` split of addyo07/noisy-hinglish-asr (Apache-2.0,
built from MUCS-Hinglish and CoSHE-500): Hindi sentences with English words in them
("अब मेल भेजने के लिए सिर्फ़ send बटन पर क्लिक करें"), through the app's whole
path (`scripts/voice_eval/eval_codeswitch.py`, results in
`results/res_codeswitch_hinglish.json`), without SraVaani:

| | |
|---|---|
| Language named | Hindi, 30 of 30 |
| Transcribed by | Whisper small, 30 of 30 |
| Character error | 52.4% |
| Word error | 73.2% |
| English words written in Latin letters | none: "सैंद बटन", "क्लिख", as the references write them |
| Speed | 2.6 × real time (4-core CPU, other jobs running) |

Short, clear sentences come through nearly whole ("अब हम देखेंगे की पस्तुदी को सेव
कैसे करे हैं"); long or technical ones lose most of their words. One clip came back
as "ृ ृ ृ ृ ृ ृ ृ ृ ृ", a vowel sign with no letter. Output like that (fewer than two
letters, or one phrase looped) is now treated as nothing heard: the app says it
didn't catch any words instead of putting it in the message box. SraVaani is the
engine meant for this; it has not been measured here (see below).

### Spoken replies

Qwen3-TTS 0.6B on the same 4-core CPU (Xeon with AVX-512 and AMX), warm, two sentences:

| Setting | Speech made | Time | × real time |
|---|---|---|---|
| fp32, 3 threads (first run, other jobs running) | 6.1 s | 33 s | 5.4 |
| fp32, 4 threads | 4.4 s / 6.6 s | 15.9 s / 23.4 s | 3.6 / 3.5 |
| bf16, 4 threads | 5.6 s / 5.5 s | 20.4 s / 30.2 s | 3.6 / 5.5 |
| int8 (dynamic quantization of the talker's linear layers), 4 threads | none | did not finish the first sentence in 4 min (a 25 min run made nothing) | — |

int8 is slower, not faster, on this CPU, so the worker stays at fp32. (`torch.ao`
dynamic quantization is also deprecated in favour of torchao.)

Moonshine transcribed its output word for word, so it is clear; on a CPU it is not
conversational. The worker now uses every core, and replies are spoken a sentence at a
time (the first plays while the next is made), which shortens the wait before speech
starts but cannot close the gap on a CPU. The app uses it by default only when the
worker reports a GPU, and the system voice otherwise; Settings › Voice switches it on
anyway. `scripts/setup_voice.py --gpu` installs CUDA PyTorch for NVIDIA cards and
`--amd` AMD's ROCm PyTorch for Radeon RX 9000 (gfx120X, from AMD's nightly index;
not tested here, as no AMD GPU was available).

## English replies

1. Every prompt says to reply in English unless a translation or another language is
   asked for (`tools/runtime.py`). A spoken turn adds which language it was and that
   recognition may have made mistakes.
2. A reply that is mostly in an Indic or Arabic script (quoted words and code don't
   count) is sent back once: "Reply in English only."
3. Still not English: one translation-only call, and that is what the user sees.
4. `ask_user` refuses a question that is not in English (the same model asked its
   follow-up in Tamil).

Asking for a translation, or for something "in Hindi", switches the check off for that turn.

## Setting up

```bash
python scripts/setup_voice.py --download
```

Recognition goes into the backend's own Python; Qwen3-TTS into
`<PRIMNOX2_HOME>/voice/tts-env` (`--gpu` for CUDA, `--no-tts` to skip it).

SraVaani, once you have a Hugging Face account:
1. accept the terms at https://huggingface.co/ARTPARK-IISc/SraVaani-1.0 ;
2. `huggingface-cli download ARTPARK-IISc/SraVaani-1.0`
   (or put the files in a folder and set `PRIMNOX2_SRAVAANI_PATH` to it).

It is used from the next recording; no restart.

Once SraVaani is there, measure it and the whole app path the same way:

```bash
python scripts/voice_eval/eval_asr.py <fleurs dir> sravaani:1.0 sravaani.json 25
python scripts/voice_eval/eval_asr.py <fleurs dir> router:app router.json 25
```

Settings, by environment variable: `PRIMNOX2_VOICE_WHISPER` (small), `PRIMNOX2_VOICE_MOONSHINE`
(small), `PRIMNOX2_VOICE_ENGLISH_SURE` (0.80), `PRIMNOX2_VOICE_UNCERTAIN_BELOW` (0.60),
`PRIMNOX2_VOICE_TTS`, `PRIMNOX2_VOICE_SPEAKER`, `PRIMNOX2_TTS_PYTHON`.

## Not done yet

- SraVaani is unmeasured (its download is gated), and SraVaani 0.5-live is not wired:
  live captions re-transcribe the recording so far rather than streaming.
- Telugu-English code-switching: no openly licensed test audio was found. Hindi-English
  is measured above.
- Qwen3-TTS on AMD GPUs: the setup option exists, untested.
