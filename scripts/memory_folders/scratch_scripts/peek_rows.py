"""Print one row of a given question and gold.   python peek_rows.py <rows.jsonl> <q> [gold]"""
import json
import sys

rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
q = sys.argv[2]
want = sys.argv[3] if len(sys.argv) > 3 else None
for r in rows:
    g = json.loads(r["gold"])[next(iter(json.loads(r["gold"])))]["probabilities"]
    if r["meta"]["q"] == q and (want is None or want in g):
        print(json.loads(r["state"]))
        print(json.dumps(json.loads(r["questions"])[q]["criteria"], ensure_ascii=False))
        print("GOLD", g, r["meta"])
        break
