"""Kaggle GPU job, round 10: the ~500M memory model with change rows weighted up, who-is-who
decisions and two-person (third-person) training people.

Training: round 9's mix (round 7's change rows + the 9,522 filing decisions) with
  - the change-detection rows given TWICE (round 9 lost 104 -> 101 of 112 and DNLI -0.04 when
    filing rows were added; the fix tried here is weight, nothing else changed),
  - who-is-who decisions (folder incl. ASK, new-folder type, statement kind, about, merge, split)
    from the voted training people (identity.py + build_identity_rows.py),
  - the identity people and the two-person people as change-detection scenarios (voted replaces;
    pairs the vote rejected are skipped).
The soft "not a replacement" cap counts change-detection rows only, as in rounds 7 and 9.
Tests (none trained or tuned on): blind v2 change detection (r7 104/112, r9 101/112), LongMemEval
KU with Gemini facts (0.78), Dialogue NLI (r7 0.61 / 0.69), filing on 8 held-out people (r9 92/95/71),
who-is-who BLIND people (another writer; whole sections never in training) for r10 and r9, the
model filing blind v2 by itself (for local search scoring), and the head's retirements on blind v2
and REALTALK (scored locally; REALTALK never leaves Kaggle except as id pairs).
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import time

OUT, SRC = "/kaggle/working", "/tmp/ms"
LME = "data/blind_external/pairs_lme_ku.jsonl"
LLM_RUNNER = '''
import json, sys
import external_eval
facts = json.load(open(sys.argv[1], encoding="utf-8"))
external_eval.statements = lambda text, keep_all_if_none=True: facts.get(text) or [text]
sys.argv = ["external_eval.py"] + sys.argv[2:]
external_eval.main()
'''

IDEVAL = r'''
import glob, json, os, sys
from collections import Counter, defaultdict
sys.path.insert(0, "/tmp/ms/system_one")
from laya.agent import Agent
OUT = "/kaggle/working"
model_dir, tag = sys.argv[1], sys.argv[2]
agent = Agent(model_dir)
res = {}
for path in sorted(glob.glob("/kaggle/input/**/*_identity_rows.jsonl", recursive=True)):
    setname = os.path.basename(path).split("_identity_rows")[0]
    if setname in ("train", "pilot", "fit"):
        continue
    rows = [json.loads(l) for l in open(path, encoding="utf-8")]
    preds = []
    for i in range(0, len(rows), 32):
        chunk = rows[i:i + 32]
        by_q = defaultdict(list)
        for r in chunk:
            qs = json.loads(r["questions"]); name = next(iter(qs))
            by_q[json.dumps(qs)].append(r)
        for qj, rs in by_q.items():
            out = agent.predict_batch([json.loads(r["state"]) for r in rs], json.loads(qj))
            for r, o in zip(rs, out):
                name = next(iter(json.loads(qj)))
                p = o["answers"][name]["probabilities"]
                preds.append((r, max(p, key=p.get), round(max(p.values()), 3)))
    c = Counter()
    rec = []
    for r, got, conf in preds:
        m = r["meta"]; q = m["q"]
        gold = max(json.loads(r["gold"])[q]["probabilities"].items(), key=lambda kv: kv[1])[0]
        split = "held_out" if m["held_out"] else "seen"
        ok = got == gold
        for key in (q, f"{q}|{split}"):
            c[(key, "n")] += 1; c[(key, "ok")] += ok
        if q == "folder":
            g_new, p_new = gold == "new", got == "new"
            g_ask, p_ask = gold == "ask", got == "ask"
            if g_new and not p_new and not p_ask: c[("false link to an existing folder (gold new)", "n")] += 1
            if not g_new and not g_ask and p_new: c[("false new folder (gold existing)", "n")] += 1
            if not g_new and not g_ask and not p_new and not p_ask and not ok: c[("wrong existing folder", "n")] += 1
            c[("ask predicted", "n")] += p_ask; c[("ask gold", "n")] += g_ask; c[("ask both", "n")] += p_ask and g_ask
            if not ok and not p_ask and conf >= 0.8: c[("confidently wrong (p>=0.8)", "n")] += 1
        rec.append({"set": setname, "scenario": m["scenario"], "sid": m["sid"], "q": q, "gold": gold, "got": got,
                    "p": conf, "held_out": m["held_out"], "sections": m["sections"]})
    lines = [f"{tag} on who-is-who {setname}: {len(preds)} decisions"]
    for key in sorted({k for k, _ in c if (k, "ok") in c}):
        lines.append(f"  {key:22s} {c[(key, 'ok')]}/{c[(key, 'n')]} ({100 * c[(key, 'ok')] / c[(key, 'n')]:.1f}%)")
    for key in ("false link to an existing folder (gold new)", "false new folder (gold existing)", "wrong existing folder",
                "ask predicted", "ask gold", "ask both", "confidently wrong (p>=0.8)"):
        lines.append(f"  {key}: {c[(key, 'n')]}")
    print("\n".join(lines), flush=True)
    open(f"{OUT}/identity_{tag}_{setname}.txt", "w").write("\n".join(lines) + "\n")
    json.dump(rec, open(f"{OUT}/identity_{tag}_{setname}_preds.json", "w"), indent=0)
'''

SWEEP = r'''
import glob, json, os, sys, time
sys.path.insert(0, "/tmp/ms/system_one")
from build_train import QUESTIONS, embed, entities, names_in
from laya.agent import Agent
OUT = "/kaggle/working"
model_dir, tag = sys.argv[1], sys.argv[2]
agent = Agent(model_dir)
sets = json.load(open(glob.glob("/kaggle/input/**/sets.json", recursive=True)[0], encoding="utf-8"))
vec = embed(sorted({s["text"] for name in ("realtalk", "blind") for p in sets[name] for s in p["statements"]}))
def state(o, n):
    return f'Earlier ({o["date"]}) the user said: "{o["text"]}"\nLater ({n["date"]}) the user said: "{n["text"]}"'
for set_name in ("blind", "realtalk"):
    t0, out = time.time(), {}
    for p in sets[set_name]:
        sts = sorted(p["statements"], key=lambda s: (s["date"], s["id"]))
        live, got = [], []
        for i, new in enumerate(sts):
            names = names_in(sts[:i + 1]); ent_new = entities(new["text"], names)
            ranked = sorted(live, key=lambda o: -float(vec[o["text"]] @ vec[new["text"]]))
            cands = ranked[:15] + [o for o in ranked[15:] if entities(o["text"], names) & ent_new][:12]
            if cands:
                res = agent.predict_batch([state(o, new) for o in cands], QUESTIONS)
                probs = [r["answers"]["relation"]["probabilities"]["replaces"] for r in res]
                retire = {o["id"]: pr for o, pr in zip(cands, probs) if pr >= 0.5}
                got += [[o, new["id"], round(pr, 4)] for o, pr in retire.items()]
                live = [o for o in live if o["id"] not in retire]
            live.append(new)
        out[p["scenario"]] = got
    json.dump(out, open(f"{OUT}/retired_{tag}_{set_name}.json", "w"), indent=0)
    print(f"{tag} {set_name}: {sum(map(len, out.values()))} retired in {time.time() - t0:.0f}s", flush=True)
'''


def sh(cmd: str, check: bool = True) -> None:
    print(f"$ {cmd}", flush=True)
    subprocess.run(["bash", "-c", f"set -o pipefail; ({cmd}) 2>&1 | tee -a {OUT}/run.log"], check=check)


def one(pattern: str) -> str:
    found = glob.glob(f"/kaggle/input/**/{pattern}", recursive=True)
    assert found, f"{pattern} not in the attached inputs"
    return found[0]


def patch(path: str, old: str, new: str) -> None:
    s = open(path, encoding="utf-8").read()
    assert old in s, f"{path}: {old[:60]}"
    open(path, "w", encoding="utf-8").write(s.replace(old, new))


def main() -> None:
    t0 = time.time()
    os.environ["PYTHONUNBUFFERED"] = "1"
    sh("pip install -q laya scikit-learn")
    sh(f"rm -rf {SRC} && git clone -q --depth 1 https://github.com/Primnox/Memory-system {SRC}")
    os.chdir(f"{SRC}/system_one")
    sys.path.insert(0, os.getcwd())
    # the soft-row cap follows the change-detection rows only (filing and who-is-who rows excluded)
    patch("train_laya.py", 'ours = sum(1 for r in hard if r["meta"].get("source") != "dnli")',
          'ours = sum(1 for r in hard if r["meta"].get("source") != "dnli" and r["meta"]["kind"] not in ("filing", "identity"))')
    for f in glob.glob("data/train_*.json"):
        os.remove(f)
    for f in sorted(glob.glob("/kaggle/input/**/train_r7_*.json", recursive=True)):
        shutil.copy(f, "data/")
    for f in [one("train_identity_fit.json"), one("train_duo.json")]:
        shutil.copy(f, "data/")
    sh("python build_train.py")
    filing = one("train_filing_rows.jsonl")
    identity = one("fit_identity_rows.jsonl")
    r10 = "models/laya-memory-r10a"
    t1 = time.time()
    # change rows twice = the change task weighted x2 against filing and who-is-who
    sh(f"python train_laya.py --device cuda --rows data/train_rows.jsonl data/train_rows.jsonl {filing} {identity} "
       f"--soft-ratio 2 --epochs 3 --micro-batch 8 --grad-accum 4 --output-dir {r10}")
    print(f"r10a trained in {time.time() - t1:.0f}s", flush=True)
    for leftover in ("train_items.pt", "checkpoint_latest"):
        p = os.path.join(r10, leftover)
        shutil.rmtree(p) if os.path.isdir(p) else (os.path.exists(p) and os.remove(p))
    shutil.copytree(r10, f"{OUT}/{r10}")

    sh(f"python blind_pairs.py --model {r10} --tag r10a-clean --save-pairs", check=False)
    open("run_llm_pieces.py", "w").write(LLM_RUNNER)
    sh(f"python run_llm_pieces.py {one('facts_lme_ku.json')} --model {r10} --tag r10a-lme-llm --sentences --files {LME}",
       check=False)
    open("/tmp/ideval.py", "w").write(IDEVAL)
    sh(f"python /tmp/ideval.py {r10} r10a", check=False)
    r9 = [p for p in glob.glob("/kaggle/input/**/laya-memory-r9", recursive=True) if os.path.isdir(p)]
    if r9:
        sh(f"python /tmp/ideval.py {r9[0]} r9", check=False)
    open("/tmp/sweep.py", "w").write(SWEEP)
    sh(f"python /tmp/sweep.py {r10} r10a", check=False)
    # the r9 filer (one fact at a time on blind v2), unchanged, for local search scoring
    filer = open(one("r9_filer.py"), encoding="utf-8").read()
    open("/tmp/filer.py", "w").write(filer)
    sh(f"python /tmp/filer.py {r10} r10a", check=False)
    from huggingface_hub import hf_hub_download
    from build_dnli import tidy
    for split in ("test", "verified_test"):
        path = hf_hub_download("xksteven/dialogue_nli", f"dialogue_nli/dialogue_nli/dialogue_nli_{split}.jsonl",
                               repo_type="dataset")
        text = open(path, encoding="utf-8").read()
        try:
            rows = json.loads(text)
        except ValueError:
            rows = [json.loads(line) for line in text.splitlines() if line.strip()]
        with open(f"data/blind_external/pairs_dnli_{split}_full.jsonl", "w", encoding="utf-8") as f:
            for i, ex in enumerate(rows):
                old, new = tidy(ex["sentence2"]), tidy(ex["sentence1"])
                if len(old) < 8 or len(new) < 8:
                    continue
                f.write(json.dumps({"id": ex.get("id", f"{split}-{i}"), "source": f"dnli-{split}:{ex['label']}",
                                    "old_text": old, "new_text": new, "old_date": "2025-03-01",
                                    "new_date": "2025-06-01", "label": int(ex["label"] == "negative")},
                                   ensure_ascii=False) + "\n")
    sh(f"python external_eval.py --model {r10} --tag r10a-dnli --batch 64 --files "
       f"data/blind_external/pairs_dnli_test_full.jsonl data/blind_external/pairs_dnli_verified_test_full.jsonl",
       check=False)
    for f in glob.glob("results/blind_*r10a*") + glob.glob("results/external_r10a*"):
        if os.path.isfile(f):
            shutil.copy(f, OUT)
    sh(f"cd {OUT} && tar czf filed_r10a.tgz filed_r10a || true")
    print(f"done in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
