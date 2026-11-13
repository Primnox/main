"""Spoken-language ID and transcription accuracy on FLEURS test clips.

usage: eval_asr.py <fleurs_dir> <engine> <out.json>
engine: whisper:<size> | moonshine:<size> | sravaani:1.0 | router:app
  sravaani  SraVaani alone (weights from PRIMNOX2_SRAVAANI_PATH or the HF cache)
  router    the app's whole path: detection, engine choice, transcription
            (primnox2/voice/router.py), i.e. what a user gets
"""
import glob, json, os, re, sys, time, unicodedata
import numpy as np, soundfile as sf, jiwer

FLEURS, ENGINE, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
LIMIT = int(sys.argv[4]) if len(sys.argv) > 4 else 10**9
WHISPER_CODE = {"as_in": "as", "bn_in": "bn", "en_us": "en", "gu_in": "gu", "hi_in": "hi", "kn_in": "kn",
                "ml_in": "ml", "mr_in": "mr", "ne_np": "ne", "or_in": None, "pa_in": "pa", "sd_in": "sd",
                "ta_in": "ta", "te_in": "te", "ur_pk": "ur"}       # Whisper has no Odia

PUNCT = re.compile(r"[।॥۔،؟\"'“”‘’.,!?;:()\[\]{}\-–—…/\\]")
def norm(t: str) -> str:
    t = unicodedata.normalize("NFC", t).lower()
    return re.sub(r"\s+", " ", PUNCT.sub(" ", t)).strip()

def clips(lang):
    for wav in sorted(glob.glob(os.path.join(FLEURS, lang, "*.wav")))[:LIMIT]:
        ref = open(wav[:-4] + ".txt", encoding="utf-8").read().splitlines()
        audio, sr = sf.read(wav, dtype="float32")
        assert sr == 16000, sr
        yield os.path.basename(wav), audio, ref[1] or ref[0]

kind, size = ENGINE.split(":")
results = {"engine": ENGINE, "langs": {}}
if kind in ("sravaani", "router"):
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2] / "backend"))
    from primnox2.voice import engines as voice_engines, languages as voice_languages, router as voice_router
    if kind == "sravaani" and not voice_engines.engine("sravaani").available():
        sys.exit("SraVaani's weights are not on this machine (see docs/VOICE.md).")
    langs = [l for l in WHISPER_CODE if not os.getenv("LANGS") or l in os.getenv("LANGS").split(",")]
elif kind == "whisper":
    from faster_whisper import WhisperModel
    model = WhisperModel(size, device="cpu", compute_type="int8", cpu_threads=4)
    langs = [l for l in WHISPER_CODE if not os.getenv("LANGS") or l in os.getenv("LANGS").split(",")]
else:
    import torch
    from transformers import AutoProcessor, MoonshineStreamingForConditionalGeneration
    torch.set_num_threads(4)
    repo = f"moonshine-ai/moonshine-streaming-{size}"
    model = MoonshineStreamingForConditionalGeneration.from_pretrained(repo).eval()
    proc = AutoProcessor.from_pretrained(repo)
    langs = ["en_us"]

for lang in langs:
    want = WHISPER_CODE[lang]
    refs, hyps, lid_hits, lid_tops, audio_s, compute_s = [], [], 0, {}, 0.0, 0.0
    for name, audio, ref in clips(lang):
        audio_s += len(audio) / 16000
        t0 = time.time()
        if kind == "router":
            heard = voice_router.transcribe(audio)
            top, hyp = heard.language, heard.text
            lid_tops[top] = lid_tops.get(top, 0) + 1
            lid_hits += int(top == (want or "or" if lang == "or_in" else want))
        elif kind == "sravaani":
            hyp = voice_engines.engine("sravaani").transcribe(audio)
            # Its script: what the router corrects the language name from. Scored
            # by script family, since Devanagari names Hindi and Marathi alike.
            top = voice_languages.script_of(hyp) or "en"
            lid_tops[top] = lid_tops.get(top, 0) + 1
            expected = want or "or"
            family = next((k for k, group in voice_router.SAME_SCRIPT.items() if expected in group), expected)
            lid_hits += int(top == family)
        elif kind == "whisper":
            top, prob, _ = model.detect_language(audio)
            lid_tops[top] = lid_tops.get(top, 0) + 1
            lid_hits += int(top == want)
            # Transcribe with the true language when Whisper has it: the router
            # forces the detected one, so this is the ceiling for a right LID.
            # Same settings as the app (voice/engines.py), plus a hard cap on
            # tokens so a looping decode costs seconds, not minutes.
            segs, _ = model.transcribe(audio, language=want or top, beam_size=1, vad_filter=True,
                                       condition_on_previous_text=False, no_repeat_ngram_size=4,
                                       max_new_tokens=200)
            hyp = " ".join(s.text for s in segs)
        else:
            inputs = proc(audio, return_tensors="pt", sampling_rate=16000)
            max_len = int(inputs.attention_mask.sum(-1).max().item() * 6.5 / 16000)
            with torch.inference_mode():
                ids = model.generate(**inputs, max_length=max_len)
            hyp = proc.decode(ids[0], skip_special_tokens=True)
        compute_s += time.time() - t0
        refs.append(norm(ref)); hyps.append(norm(hyp))
    n = len(refs)
    pairs = [(r, h) for r, h in zip(refs, hyps) if r]
    row = {"clips": n, "audio_s": round(audio_s, 1), "rtf": round(compute_s / audio_s, 3),
           "wer": round(jiwer.wer([r for r, _ in pairs], [h or "∅" for _, h in pairs]) * 100, 1),
           "cer": round(jiwer.cer([r for r, _ in pairs], [h or "∅" for _, h in pairs]) * 100, 1),
           "example": {"ref": refs[0][:120], "hyp": hyps[0][:120]}}
    if kind != "moonshine":
        row["lid_acc"] = round(lid_hits / n * 100, 1) if (want or kind != "whisper") else None
        row["lid_tops"] = dict(sorted(lid_tops.items(), key=lambda kv: -kv[1]))
    results["langs"][lang] = row
    print(lang, {k: v for k, v in row.items() if k != "example"}, flush=True)
    json.dump(results, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
