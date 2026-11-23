import json, sys
raw = sys.stdin.read()
try:
    d = json.loads(raw)
except Exception:
    print("  not json:", raw[:200]); sys.exit()
if d.get("ok"):
    items = d.get("items") or []
    i = items[0] if items else {}
    t = (i.get("text") or "").replace("\n", " ")
    print(f"  OK {len(items)} items | backend {d.get('backend')} | {(i.get('title') or '')[:60]} | {len(t)} chars: {t[:130]}")
else:
    e = d.get("error") or {}
    print("  FAIL", e.get("code"), "|", (e.get("message") or "")[:220], "| hint:", (e.get("hint") or "")[:160])
