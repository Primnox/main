"""What the main-chat brief costs the local model's prompt cache, measured.

The local model reuses its KV cache only up to the first token that differs from
the previous request, so where a block that changes sits in the prompt decides how
much of a long chat it has to read again. This runs a scripted ten-turn chat
through the REAL chat path (context.build, the scheduler) with the model replaced
by a fixed script, saves the prompts it would have sent, then replays them against
the real local model, in order, as the app would.

    capture   run the scripted chat, save each turn's first prompt
    reuse     how much of each prompt is an exact prefix of the one before it
              (needs no model, no timing noise)
    replay    send the saved prompts to Ollama and time them
    report    summarise a replay

Variants compared, built from two captures:
    before    a capture of the code BEFORE the brief (the session block)
    front     the brief ahead of the history, where the session block sat
    shipped   the brief after the history, just ahead of the new message (as built)

To capture "before", export the commit before the change and point PYTHONPATH at it:

    git archive <commit before the brief> backend | tar -x -C /tmp/base
    PYTHONPATH=/tmp/base/backend python scripts/bench_brief_cache.py capture before.json --long
    PYTHONPATH=backend           python scripts/bench_brief_cache.py capture after.json  --long
    python scripts/bench_brief_cache.py reuse  before.json after.json
    python scripts/bench_brief_cache.py replay before.json after.json replay.json --reps 4
    python scripts/bench_brief_cache.py report replay.json

What each number is. `prompt tokens` is the prompt size the server counted
(Ollama reports the whole prompt, cached part included). `prompt eval` is the
server's own time spent on the prompt (prompt_eval_duration), which is what shows
reuse; `ttft` is the client's time to the first streamed chunk. The first turn is
a cold start in every variant. Another process using the model shows up as spread
between repeats, so read the fastest repeat and the spread, not one run. "pinned"
holds the first system message constant: some turns inline a skill into it, which
re-reads the whole prompt in every variant and is not the brief's doing.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import random
import statistics
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

BRIEF_MARK = "Kept in mind for this conversation:"
HOST = "http://127.0.0.1:11434"
MODEL = "gemma4:26b-a4b-it-q4_K_M"
# What the app sends (models.ollama_context, models.temperature, keep-alive tunables).
NUM_CTX, TEMPERATURE, KEEP_ALIVE = 32768, 0.0, "30m"

TURNS = [
    "Hi, I'm planning a small Flask API for tracking my gym sessions. Python only, no JavaScript. "
    "Let a = 2 sets per exercise to start.",
    "What tables would you start with?",
    "Sketch the sessions table.",
    "Should I use SQLite or Postgres for this?",
    "SQLite is fine. My budget is now 20 USD a month for hosting.",
    "How do I validate the request body?",
    "Show me the endpoint for logging a session.",
    "What about authentication for just me?",
    "How would I paginate the list endpoint?",
    "Summarise what we've decided so far.",
]
REPLIES = [
    "A Flask API in Python is a good fit for this. Start with one app file, one SQLite database file and "
    "a small models module. With a = 2 sets per exercise as the default, you can seed a few exercises and "
    "check the numbers by hand before you add anything else.",
    "I'd start with three tables: exercises (id, name), sessions (id, performed_at, notes) and sets "
    "(id, session_id, exercise_id, reps, weight). Keep the foreign keys as plain integer columns first and "
    "add constraints once the shape settles.",
    "CREATE TABLE sessions (id INTEGER PRIMARY KEY, performed_at TEXT NOT NULL, notes TEXT, "
    "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP). Store the time as ISO 8601 text in UTC and "
    "convert it only when you display it.",
    "For a single-user gym log, SQLite is enough: no server to run, one file to back up, and Flask talks to "
    "it through the standard library. Move to Postgres only if you later need several writers at once.",
    "Good, SQLite it is. At 20 USD a month you can host the whole thing on a small VPS, with the database "
    "file on its disk and a nightly copy to cheap object storage.",
    "Validate in one place: parse the JSON into a small dataclass, check the types and ranges, and return "
    "a 400 with the field name when something is wrong. A library such as pydantic does this in a few lines.",
    "@app.post('/sessions') reads the JSON, validates it, inserts one row into sessions and the sets into "
    "the sets table in a single transaction, then returns the new session with a 201 status.",
    "Since it's only you, a single API token in an environment variable, checked in a before_request hook, "
    "is enough. Put the app behind HTTPS and rotate the token if the device holding it is lost.",
    "Use limit and offset query parameters, default the limit to 50, cap it at 200 and return the total "
    "count so the client knows when to stop asking for more pages.",
    "So far: a Flask API in Python only, SQLite for storage, three tables (exercises, sessions, sets), "
    "a = 2 sets per exercise by default, a single API token for auth, and a 20 USD a month hosting budget.",
]
# --long adds a paragraph to each reply, so the history is a realistic length
# (about 2.5k tokens by turn 10) and the brief's place relative to it matters.
PAD = [
    "Keep the project small at the start: one module for the app, one for the database access and one for the "
    "tests. Resist adding a framework for forms or an ORM until a real need appears, because every extra layer "
    "is something you have to learn, upgrade and debug later. Write the first test before the first route.",
    "Name things after what the gym calls them. A session is one visit, a set is one run of reps at one weight, "
    "and an exercise is the movement itself. If you later want programmes or templates, add them as new tables "
    "that point at exercises rather than changing these three, so old data keeps its meaning.",
    "Remember that SQLite stores types loosely, so declare the columns carefully and add CHECK constraints for "
    "the things that must never be wrong, such as reps being positive. Index the performed_at column, since "
    "almost every query will ask for a range of dates, and leave the other columns unindexed until you measure.",
    "The practical difference only shows up when several people write at once, or when the data no longer fits "
    "in memory on the host. A personal log will not reach either limit for years, and moving later is a one-day "
    "job if your queries stay in one module and you avoid database specific features.",
    "Back up by copying the file while the app is idle, or use the backup API from the sqlite3 module, which is "
    "safe even while the app runs. Keep a week of daily copies and a monthly one, and test a restore once, "
    "because a backup you have never restored is only a hope.",
    "Return errors in the same shape from every route, with a short code and a message a person can read, so the "
    "client only needs one way to show them. Log the full detail on the server, and never put raw exception text "
    "or file paths in a response, since those can leak how the app is built.",
    "Wrap the two inserts in one transaction so a failure leaves nothing half written, and let the database "
    "enforce the rule that a set belongs to a session. Return the created resource with its new id and the "
    "location header, which makes the endpoint easy to call from a script as well as from a page.",
    "Rate limit the login attempt route even for one user, because the token sits on a public address. Keep the "
    "token out of the repository, load it from the environment, and compare it with a constant time function "
    "so the check does not leak how many characters matched.",
    "Cursor based pagination is a better fit once the list grows, because offsets get slower and can skip rows "
    "when new data arrives between requests. For a personal log offset pagination is fine, and you can switch "
    "later without changing what the client sees if you keep the response shape the same.",
    "Next steps, in order: create the three tables, write the logging endpoint with its test, add the token "
    "check, then build the list endpoint with pagination. Deploy only after those four work together on your "
    "own machine, and keep a short changelog so you can see what changed when something breaks.",
]
# What the session_note tool (or the model) sets before a turn: {turn index: callable(ctx, turn number)}.
STATE = {
    1: lambda c, n: c.set_goal("Build a small Flask API that tracks gym sessions", turn=n),
    3: lambda c, n: c.ask("Should the database be SQLite or Postgres?", turn=n),
    4: lambda c, n: [c.resolve(q["id"], "SQLite") for q in c.unresolved()],
    7: lambda c, n: c.note_fact("Authentication is a single API token for one user", turn=n),
}


# ── capture ──────────────────────────────────────────────────────────────────
def capture(out: Path, long: bool) -> None:
    home = Path(tempfile.mkdtemp(prefix="primnox2-brief-bench-"))
    os.environ.update({
        "PRIMNOX2_HOME": str(home), "PRIMNOX2_AUTO_APPROVE": "all", "PRIMNOX2_MEMORY_PROBE": "0",
        "PRIMNOX2_MEMORY_EMBEDDINGS": "0", "PRIMNOX2_MEMORY_EMBEDDINGS_SUPERSEDE": "0",
        "PRIMNOX2_MEMORY_SEARCH_ENCODER": "0", "PRIMNOX2_MEMORY_AGENT": "0",
        "OLLAMA_HOST": "http://0.0.0.0:9", "OMNIROUTE_HOST": "http://0.0.0.0:9"})
    sys.path.insert(0, str(Path(os.environ.get("PYTHONPATH", "backend")).resolve()))
    from primnox2 import paths
    from primnox2.chat import turns
    from primnox2.cognition import session as session_context
    from primnox2.kernel import scheduler as scheduler_module
    from primnox2.models import gateway
    from primnox2.storage import db

    replies = [r + (" " + PAD[i] if long else "") for i, r in enumerate(REPLIES)]
    paths.configure(home)
    db.configure(home / "primnox.db")
    db.init()
    scheduler_module.scheduler.start()
    calls: list[list[dict]] = []

    def fake_stream(messages, usage=None, scrub_map=None, on_thinking=None, route=None,
                    override_profile=None, on_wait=None):
        calls.append([{"role": m["role"], "content": m["content"]} for m in messages])
        reply = replies[min(len(calls) - 1, len(replies) - 1)]
        if usage is not None:
            usage["input_tokens"] = sum(len(m["content"]) for m in messages) // 4
            usage["output_tokens"] = len(reply) // 4
            usage["model"] = "scripted"
        yield reply

    gateway.stream_completion = fake_stream
    conversation = turns.create_conversation("brief bench")["id"]
    captured = []
    for i, text in enumerate(TURNS):
        ctx = session_context.for_conversation(conversation)
        if i in STATE:
            STATE[i](ctx, i + 1)
            ctx.save()
        made = len(calls)
        turn = turns.create_turn(conversation, text)
        scheduler_module.enqueue(turn["turn_id"], "chat.reply", {"conversation_id": conversation, "text": text})
        deadline = time.time() + 60
        while time.time() < deadline and turns.status_of(turn["turn_id"]) not in turns.TERMINAL:
            time.sleep(0.05)
        if turns.status_of(turn["turn_id"]) != "completed" or len(calls) == made:
            raise SystemExit(f"turn {i + 1} did not complete")
        captured.append({"user": text, "messages": calls[made]})
    scheduler_module.scheduler.stop()
    out.write_text(json.dumps(captured, indent=1), encoding="utf-8")
    print(f"saved {len(captured)} turns to {out}")


# ── variants ─────────────────────────────────────────────────────────────────
def _load(path: str) -> list[list[dict]]:
    return [t["messages"] for t in json.load(open(path, encoding="utf-8"))]


def _is_brief(m: dict) -> bool:
    return m["role"] == "system" and m["content"].startswith(BRIEF_MARK)


def variants(before: list, after: list) -> dict[str, list]:
    """before / front / shipped. `after` is a capture of the code as built, with the
    brief just ahead of the new message; `front` moves it back to the slot the session
    block had: after the system prompt and the memory block, ahead of the other
    retrieved blocks and the history."""
    front = []
    for turn in copy.deepcopy(after):
        i = next((k for k, m in enumerate(turn) if _is_brief(m)), None)
        if i is not None:
            brief = turn.pop(i)
            slot = 1
            if turn[1]["role"] == "system" and turn[1]["content"].startswith("Background facts the user"):
                slot = 2
            turn.insert(slot, brief)
        front.append(turn)
    return {"before": copy.deepcopy(before), "front": front, "shipped": copy.deepcopy(after)}


def pin_first_system(turns: list) -> list:
    firsts = [t[0]["content"] for t in turns]
    pinned = max(set(firsts), key=firsts.count)
    out = copy.deepcopy(turns)
    for t in out:
        t[0]["content"] = pinned
    return out


# ── reuse (no model) ─────────────────────────────────────────────────────────
def _render(messages: list[dict]) -> str:
    return "".join(f"<{m['role']}>{m['content']}\n" for m in messages)


def _common_prefix(a: str, b: str) -> int:
    n, i = min(len(a), len(b)), 0
    while i < n and a[i] == b[i]:
        i += 1
    return i


def reuse(before_path: str, after_path: str) -> None:
    v = variants(_load(before_path), _load(after_path))
    for scenario in ("pinned", "real"):
        print(f"--- {scenario} first system message; turns 2-10 against the turn before; characters")
        for name, turns in v.items():
            turns = pin_first_system(turns) if scenario == "pinned" else turns
            texts = [_render(t) for t in turns]
            same = [_common_prefix(texts[i - 1], texts[i]) for i in range(1, len(texts))]
            new = [len(texts[i]) - same[i - 1] for i in range(1, len(texts))]
            print(f"{name:8s} new (not a prefix of the last prompt) {sum(new):7d}   per turn {new}")


# ── replay ───────────────────────────────────────────────────────────────────
def _chat(messages: list[dict]) -> dict:
    body = json.dumps({"model": MODEL, "messages": messages, "stream": True, "keep_alive": KEEP_ALIVE,
                       "options": {"temperature": TEMPERATURE, "num_ctx": NUM_CTX, "num_predict": 8}}).encode()
    req = urllib.request.Request(f"{HOST}/api/chat", data=body, headers={"Content-Type": "application/json"})
    started, first, final = time.perf_counter(), None, {}
    with urllib.request.urlopen(req, timeout=900) as resp:
        for raw in resp:
            if not raw.strip():
                continue
            chunk = json.loads(raw)
            if chunk.get("error"):
                raise RuntimeError(chunk["error"])
            message = chunk.get("message") or {}
            if first is None and (message.get("content") or message.get("thinking")):
                first = time.perf_counter() - started
            if chunk.get("done"):
                final = chunk
    return {"ttft_s": first if first is not None else time.perf_counter() - started,
            "tokens": final.get("prompt_eval_count"),
            "eval_ms": (final.get("prompt_eval_duration") or 0) / 1e6}


def replay(before_path: str, after_path: str, out: Path, reps: int, scenarios: list[str]) -> None:
    v = variants(_load(before_path), _load(after_path))
    print("loading the model ...", flush=True)
    _chat([{"role": "user", "content": "hi"}])
    results, rng = [], random.Random(7)
    for rep in range(reps):
        plan = [(s, name) for s in scenarios for name in v]
        rng.shuffle(plan)      # spreads other load on the model across the variants
        for scenario, name in plan:
            turns = pin_first_system(v[name]) if scenario == "pinned" else v[name]
            nonce = f"{rep}-{scenario}-{name}-{rng.random():.6f}"     # no two sequences share a prefix
            calls = []
            for t in turns:
                messages = copy.deepcopy(t)
                messages[0]["content"] = f"[run {nonce}]\n" + messages[0]["content"]
                calls.append(_chat(messages))
            results.append({"rep": rep, "scenario": scenario, "variant": name, "calls": calls})
            json.dump({"model": MODEL, "results": results}, open(out, "w", encoding="utf-8"), indent=1)
            print(f"rep {rep} {scenario:6s} {name:8s} prompt eval {sum(c['eval_ms'] for c in calls) / 1000:6.1f}s "
                  f"ttft {sum(c['ttft_s'] for c in calls):6.1f}s", flush=True)


# ── report ───────────────────────────────────────────────────────────────────
def report(path: str) -> None:
    data = json.load(open(path))["results"]
    groups: dict[tuple, list] = {}
    for r in data:
        groups.setdefault((r["scenario"], r["variant"]), []).append(r)

    def spread(values, fmt="{:.1f}"):
        values = sorted(values)
        return f"{fmt.format(statistics.median(values))} [{fmt.format(values[0])}-{fmt.format(values[-1])}]"

    print("prompt eval and ttft, seconds summed over the ten turns: median [min-max] over repeats")
    for (scenario, name), rs in sorted(groups.items()):
        print(f"{scenario:7s} {name:8s} n={len(rs)}  tokens {rs[0]['calls'][-1]['tokens']:>6d} (last turn)  "
              f"prompt eval {spread([sum(c['eval_ms'] for c in r['calls']) / 1000 for r in rs])}  "
              f"ttft {spread([sum(c['ttft_s'] for c in r['calls']) for r in rs])}")
    print("\nfastest repeat per turn, prompt eval ms (closest to a run nothing else was using the model in)")
    for (scenario, name), rs in sorted(groups.items()):
        n = len(rs[0]["calls"])
        fastest = [min(r["calls"][i]["eval_ms"] for r in rs) for i in range(n)]
        print(f"{scenario:7s} {name:8s} {[round(x) for x in fastest]}  sum {sum(fastest) / 1000:.2f}s, "
              f"turns 2-10 {sum(fastest[1:]) / 1000:.2f}s")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("capture"); p.add_argument("out"); p.add_argument("--long", action="store_true")
    p = sub.add_parser("reuse"); p.add_argument("before"); p.add_argument("after")
    p = sub.add_parser("replay"); p.add_argument("before"); p.add_argument("after"); p.add_argument("out")
    p.add_argument("--reps", type=int, default=3); p.add_argument("--scenarios", default="real,pinned")
    p = sub.add_parser("report"); p.add_argument("replay")
    args = ap.parse_args()
    if args.cmd == "capture":
        capture(Path(args.out), args.long)
    elif args.cmd == "reuse":
        reuse(args.before, args.after)
    elif args.cmd == "replay":
        replay(args.before, args.after, Path(args.out), args.reps, args.scenarios.split(","))
    else:
        report(args.replay)


if __name__ == "__main__":
    main()
