"""Every app feature the UI reaches through the API: create -> read -> change -> delete.

Nothing destructive to the user's data: only items this script creates are
changed or deleted, and the one setting it changes (a tunable) is put back.
"""
import json
import sys
import time

import httpx

B = "http://127.0.0.1:4109"
c = httpx.Client(base_url=B, timeout=60)
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}"[:240], flush=True)


def j(r):
    try:
        return r.json()
    except ValueError:
        return {}


# ── health, tools, models, guides ───────────────────────────────────────────
r = c.get("/health"); check("health", r.status_code == 200, str(j(r))[:80])
r = c.get("/tools"); tools = j(r).get("tools") or j(r)
check("tools listed", r.status_code == 200 and len(tools) >= 54, f"{len(tools)} tools")
r = c.get("/models"); check("models listed", r.status_code == 200, f"{len(j(r).get('profiles') or j(r).get('models') or [])} profiles")
r = c.get("/models/health"); check("model health", r.status_code == 200)
r = c.get("/guides"); guides = j(r).get("guides") or j(r)
check("guides listed", r.status_code == 200 and len(guides) > 0, f"{len(guides)} guides")
if guides:
    slug = guides[0].get("slug") if isinstance(guides[0], dict) else guides[0]
    r = c.get(f"/guides/{slug}"); check("guide opens", r.status_code == 200 and len(r.text) > 100, slug)

# ── conversations: create, rename, pin, archive, history, delete ────────────
r = c.post("/conversations", json={"title": "[api-test] conversation"}); conv = j(r).get("id")
check("conversation create", r.status_code == 200 and conv, conv)
r = c.patch(f"/conversations/{conv}", json={"title": "[api-test] renamed"}); check("conversation rename", r.status_code == 200)
r = c.patch(f"/conversations/{conv}", json={"pinned": True}); check("conversation pin", r.status_code == 200)
listed = {x["id"]: x for x in (j(c.get("/conversations")).get("conversations") or j(c.get("/conversations")).get("items") or [])}
row = listed.get(conv, {})
check("rename + pin visible in list", row.get("title") == "[api-test] renamed" and bool(row.get("pinned")), str({k: row.get(k) for k in ("title", "pinned")}))
r = c.patch(f"/conversations/{conv}", json={"archived": True}); check("conversation archive", r.status_code == 200)
r = c.get(f"/conversations/{conv}/history"); check("conversation history", r.status_code == 200)

# ── projects (folders): create, rename, move a chat in, delete ──────────────
r = c.post("/folders", json={"name": "[api-test] project"}); folder = j(r).get("id")
check("project create", r.status_code == 200 and folder, folder)
r = c.patch(f"/folders/{folder}", json={"name": "[api-test] project 2"}); check("project rename", r.status_code == 200)
r = c.patch(f"/conversations/{conv}", json={"folder_id": folder}); check("move chat into project", r.status_code == 200)
fl = j(c.get("/folders")); fl = fl.get("folders") or fl if isinstance(fl, dict) else fl
mine = [f for f in fl if isinstance(f, dict) and f.get("id") == folder]
check("project shows renamed", bool(mine) and mine[0].get("name") == "[api-test] project 2", str(mine[:1])[:120])
r = c.delete(f"/folders/{folder}"); check("project delete", r.status_code == 200)
r = c.delete(f"/conversations/{conv}"); check("conversation delete", r.status_code == 200)
check("conversation gone", conv not in {x["id"] for x in (j(c.get("/conversations")).get("conversations") or [])})

# ── memory: add, edit, find, forget one, restore, forget ───────────────────
r = c.post("/memories", json={"text": "API test: the user's practice room number is 4217.", "category": "personal"})
mem = j(r).get("id") or (j(r).get("memory") or {}).get("id")
check("memory add", r.status_code == 200 and mem, str(j(r))[:120])
r = c.patch(f"/memories/{mem}", json={"text": "API test: the user's practice room number is 4218."}); check("memory edit", r.status_code == 200)
ms = j(c.get("/memories")); ms = ms.get("memories") or ms.get("items") or ms if isinstance(ms, dict) else ms
hit = [m for m in ms if isinstance(m, dict) and m.get("id") == mem]
check("memory edit visible", bool(hit) and "4218" in json.dumps(hit), str(hit[:1])[:140])
r = c.delete(f"/memories/{mem}"); check("memory forget one", r.status_code == 200)
r = c.patch(f"/memories/{mem}", json={"restore": True}); check("memory restore", r.status_code == 200)
r = c.delete(f"/memories/{mem}"); check("memory forget again (cleanup)", r.status_code == 200)

# ── calendar: add, edit, list, delete ───────────────────────────────────────
r = c.post("/calendar/events", json={"title": "[api-test] lab", "start": "2026-11-30T09:00:00+05:30", "end": "2026-11-30T10:00:00+05:30"})
ev = j(r).get("id"); check("event create", r.status_code == 200 and ev, ev)
r = c.patch(f"/calendar/events/{ev}", json={"title": "[api-test] lab moved", "start": "2026-11-30T11:00:00+05:30", "end": "2026-11-30T12:00:00+05:30"})
check("event edit", r.status_code == 200)
evs = j(c.get("/calendar/events", params={"start": "2026-11-29T00:00:00+05:30", "end": "2026-12-02T00:00:00+05:30"}))
evs = evs.get("events") or evs if isinstance(evs, dict) else evs
check("event listed with edit", any(isinstance(e, dict) and e.get("id") == ev and "moved" in e.get("title", "") for e in evs), f"{len(evs)} events")
r = c.delete(f"/calendar/events/{ev}"); check("event delete", r.status_code == 200)

# ── library: upload, extraction, preview, search, delete ───────────────────
body = b"API test document. The secret word for this upload is marmalade-7731.\n"
r = c.post("/assets", files={"file": ("api-test-note.txt", body, "text/plain")})
asset = j(r).get("id"); check("upload", r.status_code == 200 and asset, asset)
status = ""
for _ in range(30):
    status = j(c.get(f"/assets/{asset}")).get("status")
    if status in ("ready", "failed"):
        break
    time.sleep(1)
check("upload extracted", status == "ready", status)
r = c.get(f"/assets/{asset}/preview"); check("upload preview", r.status_code == 200)
r = c.get(f"/assets/{asset}/download"); check("upload download", r.status_code == 200 and b"marmalade" in r.content)
time.sleep(2)
s = j(c.get("/search", params={"q": "marmalade-7731"}))
check("global search finds upload", "api-test-note" in json.dumps(s), str(s)[:160])
r = c.delete(f"/assets/{asset}"); check("upload delete", r.status_code == 200)

# ── workspaces: versions and diff (read-only, an existing deck) ─────────────
ws = j(c.get("/workspaces")); ws = ws.get("workspaces") or ws if isinstance(ws, dict) else ws
multi = [w for w in ws if isinstance(w, dict) and (w.get("current_version") or 1) >= 2]
check("workspaces listed", len(ws) > 0, f"{len(ws)} workspaces, {len(multi)} with versions")
if multi:
    w = multi[0]
    r = c.get(f"/workspaces/{w['id']}"); check("workspace opens", r.status_code == 200, w.get("title"))
    r = c.get(f"/workspaces/{w['id']}/diff", params={"a": 1, "b": w["current_version"]})
    check("workspace version diff", r.status_code == 200 and len(r.text) > 20, f"{len(r.text)} bytes")

# ── usage, trace, executions, tasks, drift, facts, knowledge ───────────────
r = c.get("/usage"); check("usage", r.status_code == 200)
convs = j(c.get("/conversations")).get("conversations") or []
real = next((x for x in convs if (x.get("turn_count") or 0) > 0), None)
if real:
    hist = j(c.get(f"/conversations/{real['id']}/history"))
    turn_ids = [t.get("id") for t in (hist.get("turns") or []) if isinstance(t, dict) and t.get("id")]
    if turn_ids:
        r = c.get(f"/turns/{turn_ids[-1]}/trace"); check("turn trace", r.status_code == 200, f"{len(r.text)} bytes")
        r = c.get(f"/turns/{turn_ids[-1]}/executions"); check("turn executions", r.status_code == 200)
    r = c.get(f"/conversations/{real['id']}/established"); check("established facts", r.status_code == 200)
    r = c.get(f"/conversations/{real['id']}/contradictions"); check("contradictions", r.status_code == 200)
for path in ("/tasks", "/drift/summary", "/facts", "/knowledge/scopes", "/integrations", "/benchmark", "/vault", "/account"):
    r = c.get(path); check(f"GET {path}", r.status_code == 200, f"{r.status_code}")
r = c.get("/facts/search", params={"q": "exam"}); check("facts search", r.status_code == 200)

# ── tunables: change one, read it back, put it back ────────────────────────
tun = j(c.get("/tunables")).get("tunables") or []
num = next((t for t in tun if isinstance(t, dict) and isinstance(t.get("value"), (int, float)) and not isinstance(t.get("value"), bool)), None)
if num:
    key, old = num["key"], num["value"]
    new = old + 1 if isinstance(old, int) else round(old * 1.1, 3)
    r = c.patch("/tunables", json={"tunables": {key: new}})
    after = {t["key"]: t.get("value") for t in (j(r).get("tunables") or []) if isinstance(t, dict)}
    check("tunable change", r.status_code == 200 and after.get(key) == new, f"{key}: {old} -> {after.get(key)}")
    r = c.patch("/tunables", json={"tunables": {key: old}})
    after = {t["key"]: t.get("value") for t in (j(r).get("tunables") or []) if isinstance(t, dict)}
    check("tunable restored", after.get(key) == old, f"{key} back to {after.get(key)}")

# ── study: course create, rename, delete ───────────────────────────────────
r = c.post("/courses", json={"name": "[api-test] Compiler Design", "code": "CD301"}); course = j(r).get("id")
check("course create", r.status_code == 200 and course, course)
r = c.post(f"/courses/{course}", json={"name": "[api-test] Compiler Design II", "code": "CD302"}); check("course edit", r.status_code == 200)
r = c.get("/courses"); check("course listed", "Compiler Design II" in r.text)
r = c.delete(f"/courses/{course}"); check("course delete", r.status_code == 200)
r = c.get("/lessons"); check("lessons list", r.status_code == 200)

passed = sum(ok for _, ok, _ in results)
print(f"\n{passed}/{len(results)} passed")
sys.exit(0 if passed == len(results) else 1)
