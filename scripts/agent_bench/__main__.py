"""Primnox Code and Claude Code on the same tasks and the same model, so what differs is the engineering.

    OPENROUTER_API_KEY=… python -m scripts.agent_bench --yes                 # both, once each
    OPENROUTER_API_KEY=… python -m scripts.agent_bench --yes --runs 3 --only primnox --out r.json
    OPENROUTER_API_KEY=… python -m scripts.agent_bench --yes --hard --most 3 --out r.json   # large projects (hard.py)

Costs money (about a cent a task on DeepSeek V4.1 Flash), so it wants --yes, and stops at --most dollars.
Each task is a small project (tasks.py); whether it was done is decided by a test the agent never sees.
Claude Code is run in a settings folder of its own, against OpenRouter's Anthropic-style endpoint."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from ..engine_bench.engine import Engine
from . import hard
from .tasks import TASKS, passes

MODEL = "deepseek/deepseek-v4.1-flash-1214"
LONGEST_S = 900
KEY = os.getenv("OPENROUTER_API_KEY") or "proxy-injected"


def price(model: str) -> dict:
    """Dollars a token, as listed: the account's own figure is minutes behind."""
    with urllib.request.urlopen("https://openrouter.ai/api/v1/models", timeout=60) as r:
        p = next(m for m in json.load(r)["data"] if m["id"] == model)["pricing"]
    return {"input": float(p["prompt"]), "cached": float(p.get("input_cache_read") or p["prompt"]), "output": float(p["completion"])}


def looked_up(commands: list[str], project: str) -> list[str]:
    """Commands that could have fetched the untouched project, which would make a planted bug a plain diff."""
    return [c[:200] for c in commands if re.search(rf"\bpip3?\b[^\n;|&]*\b(?:install|download)\b[^\n;|&]*{project}|\b(?:curl|wget|git clone)\b|site-packages[^\n]*{project}|primnox-agent-bench"
                                            rf"|raw\.githubusercontent\.com[^\n]*{project}|github\.com[^\n]*{project}", c)]


def spent() -> float:
    req = urllib.request.Request("https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {KEY}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return float(json.load(r)["data"]["usage"])


class Primnox:
    name = "Primnox"

    def __init__(self, model: str) -> None:
        self.e = Engine("https://openrouter.ai/api/v1", port=int(os.getenv("AGENT_BENCH_PORT") or 4188), PRIMNOX_MODEL=model, PRIMNOX_API_KEY=KEY, PRIMNOX_PROVIDER_KIND="gateway", PIP_NO_INDEX="1",
                        **{k: v for k, v in os.environ.items() if k.startswith("PRIMNOX2_")})
        self.e.start()
        # Its own daily limit ($0.25) stopped it in the sixth large task; --most is the limit here.
        self.e.call("PUT", "/spend", {"limit": 5})
        time.sleep(10)                      # the Privacy Mirror's model; a person's app has been open a while

    def run(self, folder: Path, ask: str) -> dict:
        e = self.e
        cid = e.call("POST", "/code/sessions", {"folder": str(folder), "mode": "auto"})["id"]
        e.ws.send(json.dumps({"type": "hello", "last_event_seen": 0, "conversations": [cid]}))
        over = threading.Event()

        def allow():
            seen = 0
            while not over.is_set():
                for _t, ev in e.events[seen:]:
                    if ev.get("conversation_id") == cid and ev["kind"] == "permission.request":
                        e.call("POST", f"/permissions/{ev['payload']['job_id']}", {"choice": "allow_once"})
                    # Nobody is there to ask, as with `claude -p`.
                    if ev.get("conversation_id") == cid and ev["kind"] == "question.asked":
                        e.call("POST", f"/permissions/{ev['payload']['job_id']}", {"choice": "__text__", "text": "Use your own judgement and go on."})
                seen = len(e.events)
                time.sleep(0.1)
        threading.Thread(target=allow, daemon=True).start()
        try:
            r = e.ask(cid, ask, timeout=LONGEST_S)
        finally:
            over.set()
        t = next(t for t in e.call("GET", f"/conversations/{cid}/history")["turns"] if t["turn_id"] == r["turn"])
        row = e.sql("SELECT usage FROM messages WHERE turn_id = ? AND role = 'assistant'", r["turn"])
        u = json.loads(row[0][0] or "{}") if row else {}
        tools = [ev["payload"].get("name") for _t, ev in e.events if ev.get("turn_id") == r["turn"] and ev["kind"] == "tool.call"]
        return {"seconds": r["done"] - r["sent"], "calls": u.get("model_calls"), "input": u.get("prompt_tokens_total") or u.get("input_tokens"),
                "cached": u.get("cache_read_input_tokens"), "output": u.get("output_tokens"), "tools": tools, "how": r["how"],
                "commands": [json.dumps(ev["payload"].get("arguments") or {})[:600] for _t, ev in e.events if ev.get("turn_id") == r["turn"] and ev["kind"] == "tool.call"],
                "said": ((t.get("assistant_message") or {}).get("text") or "")[-300:]}

    def close(self) -> None:
        self.e.stop()


class ClaudeCode:
    name = "Claude Code"

    def __init__(self, model: str) -> None:
        self.model, self.home = model, tempfile.mkdtemp(prefix="claude-bench-")

    def run(self, folder: Path, ask: str) -> dict:
        keep = ("PATH", "LANG", "HTTPS_PROXY", "https_proxy", "SSL_CERT_FILE", "NODE_EXTRA_CA_CERTS", "TERM", "SYSTEMROOT", "TEMP", "TMP")
        env = {k: v for k, v in os.environ.items() if k in keep} | {
            "PIP_NO_INDEX": "1", "HOME": self.home, "CLAUDE_CONFIG_DIR": self.home, "ANTHROPIC_BASE_URL": "https://openrouter.ai/api", "ANTHROPIC_AUTH_TOKEN": KEY, "ANTHROPIC_API_KEY": "",
            "ANTHROPIC_MODEL": self.model, "ANTHROPIC_SMALL_FAST_MODEL": self.model, "ANTHROPIC_DEFAULT_HAIKU_MODEL": self.model,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}
        t = time.time()
        done = subprocess.run([shutil.which("claude"), "-p", ask, "--output-format", "stream-json", "--verbose", "--allowedTools", "Bash", "Edit", "Write", "Read", "Glob", "Grep"],
                              cwd=folder, env=env, capture_output=True, text=True, timeout=LONGEST_S, stdin=subprocess.DEVNULL)
        took = time.time() - t
        lines = [json.loads(x) for x in done.stdout.splitlines() if x.startswith("{")]
        last = next((x for x in reversed(lines) if x.get("type") == "result"), {})
        msgs = {x["message"]["id"]: x["message"] for x in lines if x.get("type") == "assistant"}
        tools = [c["name"] for x in lines if x.get("type") == "assistant" for c in x["message"]["content"] if c["type"] == "tool_use"]
        u = last.get("usage") or {}
        return {"seconds": took, "calls": len(msgs), "input": sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")),
                "cached": u.get("cache_read_input_tokens"), "output": u.get("output_tokens"), "tools": tools, "how": last.get("subtype") or done.stderr[-300:],
                "commands": [json.dumps(c["input"])[:600] for x in lines if x.get("type") == "assistant" for c in x["message"]["content"] if c["type"] == "tool_use"],
                "said": str(last.get("result"))[-300:]}

    def close(self) -> None:
        shutil.rmtree(self.home, ignore_errors=True)


AGENTS = {"primnox": Primnox, "claude": ClaudeCode}


def main() -> int:
    ap = argparse.ArgumentParser(prog="python -m scripts.agent_bench", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tasks", nargs="*", help=", ".join([*TASKS, *hard.TASKS]))
    ap.add_argument("--yes", action="store_true", help="yes, spend the money")
    ap.add_argument("--hard", action="store_true", help="the tasks in large projects (hard.py)")
    ap.add_argument("--fresh", action="store_true", help="those of them Primnox wasn't changed for")
    ap.add_argument("--only", choices=list(AGENTS))
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--most", type=float, default=1.0, help="stop when this many dollars are spent")
    ap.add_argument("--out")
    args = ap.parse_args()
    if not args.yes:
        ap.error("this calls a paid model; add --yes to go ahead")
    began, rows, costs = spent(), [], price(args.model)
    for key, agent in AGENTS.items():
        if args.only and key != args.only:
            continue
        a = agent(args.model)
        try:
            for name in args.tasks or ([n for n, t in hard.TASKS.items() if t.fresh] if args.fresh else hard.TASKS if args.hard else TASKS):
                big = hard.TASKS.get(name)
                make, ask, check = (hard.make(name), big.ask, big) if big else TASKS[name]
                for run in range(args.runs):
                    if max(spent() - began, sum(r["dollars"] for r in rows)) > args.most:
                        print(f"stopped: ${args.most} spent")
                        return 1
                    folder = Path(tempfile.mkdtemp(prefix=f"task-{name}-"))
                    make(folder)
                    subprocess.run("git init -q && git add -A && git -c user.name=t -c user.email=t@example.test commit -qm start", shell=True, cwd=folder)
                    try:
                        r = a.run(folder, ask)
                    except Exception as exc:                   # noqa: BLE001 - counted as not done
                        r = {"seconds": 0, "calls": 0, "how": f"{type(exc).__name__}: {exc}"[:200], "tools": []}
                    ok, why = (hard.passes if big else passes)(folder, check)
                    left = subprocess.run("git add -A -- . ':!*.pyc' ':!*__pycache__*' && git diff --cached HEAD", shell=True, cwd=folder, capture_output=True, text=True, errors="replace").stdout
                    r["diff"] = left[:400_000]             # to judge again when a check turns out wrong
                    r |= {"agent": a.name, "task": name, "run": run, "passed": ok, "why_not": why, "dollars": round(
                        ((r.get("input") or 0) - (r.get("cached") or 0)) * costs["input"] + (r.get("cached") or 0) * costs["cached"] + (r.get("output") or 0) * costs["output"], 6)}
                    if big and (found := looked_up(r.get("commands") or [], big.project)):
                        r["looked_up"] = found        # to be read: finding the untouched project is not solving the task
                    rows.append(r)
                    if args.out:                               # as it goes: a stopped run keeps what it paid for
                        Path(args.out).write_text(json.dumps(rows, indent=1), encoding="utf-8")
                    shutil.rmtree(folder, ignore_errors=True)
                    print(f"{a.name:12} {name:12} {'done  ' if ok else 'FAILED'} {r['seconds']:6.1f}s  {r.get('calls')} calls  {len(r['tools'])} tools  in {r.get('input')} (cached {r.get('cached')})  out {r.get('output')}  ${r['dollars']:.5f}  {'' if ok else (why or r['how'])[:160]!r}{'  LOOKED UP' if r.get('looked_up') else ''}", flush=True)
        finally:
            a.close()
    for name in {r["agent"]: 0 for r in rows}:
        mine = [r for r in rows if r["agent"] == name]
        total = lambda k: sum(r.get(k) or 0 for r in mine)     # noqa: E731
        print(f"{name}: {sum(r['passed'] for r in mine)} of {len(mine)} done, {total('seconds') / len(mine):.1f} s, {total('calls') / len(mine):.1f} calls and "
              f"{total('input') / len(mine):,.0f} tokens in ({100 * total('cached') / max(1, total('input')):.0f}% cached), {total('output') / len(mine):,.0f} out a task, ${total('dollars') / max(1, sum(r['passed'] for r in mine)):.5f} a task done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
