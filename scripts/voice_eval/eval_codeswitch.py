"""Code-switched speech (Hinglish) through the app's whole voice path.

usage: eval_codeswitch.py <hinglish_clean.parquet> <out.json> [N]

The clips and their transcripts come from the `hinglish_clean` golden split of
addyo07/noisy-hinglish-asr (Apache-2.0; built from MUCS-Hinglish and
CoSHE-500). References write English words in Devanagari ("सेटअप डायलॉग"), so
an engine that writes them in Latin letters scores worse than it heard; the
examples in the output show which is which.
"""
import io, json, re, sys, time, unicodedata
from pathlib import Path
import numpy as np, pyarrow.parquet as pq, soundfile as sf, jiwer
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from primnox2.voice import router as voice_router
from primnox2.voice.audio import resample

PARQUET, OUT = sys.argv[1], sys.argv[2]
N = int(sys.argv[3]) if len(sys.argv) > 3 else 30
PUNCT = re.compile(r"[।॥\"'“”‘’.,!?;:()\[\]{}\-–—…/\\]")
norm = lambda t: re.sub(r"\s+", " ", PUNCT.sub(" ", unicodedata.normalize("NFC", t).lower())).strip()

rows = pq.read_table(PARQUET).slice(0, N).to_pylist()
langs, engines, refs, hyps, latin, examples, t_audio, t_comp = {}, {}, [], [], 0, [], 0.0, 0.0
for r in rows:
    audio, sr = sf.read(io.BytesIO(r["audio"]["bytes"]), dtype="float32", always_2d=True)
    audio = resample(audio.mean(axis=1), sr)
    t0 = time.time()
    heard = voice_router.transcribe(audio)
    t_comp += time.time() - t0
    t_audio += len(audio) / 16000
    langs[heard.language] = langs.get(heard.language, 0) + 1
    engines[heard.engine] = engines.get(heard.engine, 0) + 1
    refs.append(norm(r["transcription"])); hyps.append(norm(heard.text) or "∅")
    latin += bool(re.search(r"[a-z]{3,}", hyps[-1]))
    if len(examples) < 6:
        examples.append({"ref": r["transcription"], "heard": heard.text, "language": heard.language, "engine": heard.engine})
res = {"clips": len(rows), "languages": langs, "engines": engines, "cer": round(jiwer.cer(refs, hyps) * 100, 1),
       "wer": round(jiwer.wer(refs, hyps) * 100, 1), "with_latin_words": latin, "rtf": round(t_comp / t_audio, 2),
       "examples": examples}
json.dump(res, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps({k: v for k, v in res.items() if k != "examples"}, ensure_ascii=False))
for e in examples:
    print("REF  ", e["ref"]); print("HEARD", f"[{e['language']}/{e['engine']}]", e["heard"]); print()
