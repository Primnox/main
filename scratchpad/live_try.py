"""Send real chat turns to the running Primnox and show what happens."""
import json, sys, time
sys.path.insert(0, r"C:\project\scripts\cua_scenarios")
import run as R

def turn(text, answer_index=0, conv=None):
    conv = conv or R._http("POST", "/conversations", {"title": "[live try]"})["id"]
    t = R._http("POST", f"/conversations/{conv}/turns", {"text": text})
    tid = t.get("id") or t.get("turn", {}).get("id") or t.get("turn_id")
    answered, start = set(), time.time()
    while time.time() - start < float(__import__("os").environ.get("LIVE_TIMEOUT", "300")):
        for k, p in R._events(tid):
            if k in ("permission.request", "question.asked") and p.get("job_id") not in answered:
                answered.add(p["job_id"])
                if k == "permission.request":
                    choice = "allow_once"; print("  [permission]", p.get("action"))
                else:
                    opts = p.get("options") or []
                    pick = opts[min(answer_index, len(opts) - 1)] if opts else {"id": "none", "label": "?"}
                    choice = pick["id"]
                    print("  [question]", p.get("question"), "| options:", [o.get("label") for o in opts], "| picked:", pick.get("label"))
                R._http("POST", f"/permissions/{p['job_id']}", {"choice": choice})
        if R._status(tid) in R.FINAL:
            break
        time.sleep(1)
    ev = R._events(tid)
    tools = [p.get("name") for k, p in ev if k == "tool.call"]
    reply = next((p.get("assistant_message", {}).get("text", "") for k, p in ev if k == "turn.completed"), "")
    print("  status:", R._status(tid), "| tools:", tools, "| served:", R._served_by(tid, ev))
    print("  reply:", reply.replace("\n", " / ")[:900])
    return conv

for i, (text, ans) in enumerate(json.loads(sys.argv[1])):
    print(f"\n>>> {text}")
    turn(text, ans)
