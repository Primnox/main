"""First N test recordings + transcripts per FLEURS language, streamed (no full archive download)."""
import csv, io, os, sys, tarfile, urllib.request
OUT, N = sys.argv[1], int(sys.argv[2])
LANGS = ["as_in", "bn_in", "en_us", "gu_in", "hi_in", "kn_in", "ml_in", "mr_in", "ne_np", "or_in",
         "pa_in", "sd_in", "ta_in", "te_in", "ur_pk"]
BASE = "https://huggingface.co/datasets/google/fleurs/resolve/main/data"
csv.field_size_limit(10**7)
for lang in LANGS:
    d = os.path.join(OUT, lang); os.makedirs(d, exist_ok=True)
    if len([f for f in os.listdir(d) if f.endswith(".wav")]) >= N:
        print(lang, "cached"); continue
    tsv = urllib.request.urlopen(f"{BASE}/{lang}/test.tsv", timeout=60).read().decode()
    refs = {}
    for row in csv.reader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        if len(row) >= 4:
            refs[row[1]] = (row[2], row[3])          # raw transcription, normalised
    got = 0
    with urllib.request.urlopen(f"{BASE}/{lang}/audio/test.tar.gz", timeout=120) as resp:
        with tarfile.open(fileobj=resp, mode="r|gz") as tar:
            for m in tar:
                name = os.path.basename(m.name)
                if not name.endswith(".wav") or name not in refs:
                    continue
                with open(os.path.join(d, name), "wb") as f:
                    f.write(tar.extractfile(m).read())
                with open(os.path.join(d, name[:-4] + ".txt"), "w", encoding="utf-8") as f:
                    f.write(refs[name][0] + "\n" + refs[name][1] + "\n")
                got += 1
                if got >= N:
                    break
    print(lang, got, flush=True)
