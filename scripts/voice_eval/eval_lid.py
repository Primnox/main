"""Spoken-language ID only, through the app's own router code (voice/engines.py:
Whisper.detect, renormalised over the 22 scheduled languages + English)."""
import glob, json, os, sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2] / "backend"))
import soundfile as sf
from primnox2.voice.engines import Whisper
FLEURS, SIZE, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
TRUE = {"as_in": "as", "bn_in": "bn", "en_us": "en", "gu_in": "gu", "hi_in": "hi", "kn_in": "kn", "ml_in": "ml",
        "mr_in": "mr", "ne_np": "ne", "or_in": "or", "pa_in": "pa", "sd_in": "sd", "ta_in": "ta", "te_in": "te", "ur_pk": "ur"}
w = Whisper(SIZE)
res = {}
for lang, code in TRUE.items():
    hits, tops, confs, t = 0, {}, [], 0.0
    files = sorted(glob.glob(os.path.join(FLEURS, lang, "*.wav")))
    for f in files:
        audio, _ = sf.read(f, dtype="float32")
        t0 = time.time(); probs = w.detect(audio); t += time.time() - t0
        top, p = probs[0]
        tops[top] = tops.get(top, 0) + 1
        hits += top == code
        confs.append(p)
    res[lang] = {"n": len(files), "acc": round(100 * hits / len(files), 1), "tops": tops,
                 "mean_conf": round(sum(confs) / len(confs), 3), "sec_per_clip": round(t / len(files), 2)}
    print(lang, res[lang], flush=True)
    json.dump(res, open(OUT, "w"), indent=1)
