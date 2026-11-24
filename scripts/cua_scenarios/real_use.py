"""Real-use scenario runner: the conversations people actually have.

Drives the running Primnox backend like a person would: a first message, then
follow-ups in the same chat, or a brand-new chat that should still know what it
was told (memory, saved tools). Answers permission prompts and questions the way
a user would (run.py's _answer), then grades each scenario in three layers:

  1. invariants from run.py (turn finished, no silent fallback, no leaked tool
     markup, no repeated paragraph, no read loops) on every turn, plus a filler
     check: the prompt now says no preamble and no "let me know if" closers;
  2. the scenario's hard checks (numbers, word counts, bullets, files, tools);
  3. a judge reading the whole conversation, the tool evidence and the rubric.
     Its verdict is JUDGED_*, never PASS, so an opinion is not mistaken for a
     machine check.

Usage (from C:\\project):
  backend/venv/Scripts/python.exe scripts/cua_scenarios/real_use.py [--ids RU-001,RU-020]
      [--category writing_edit] [--timeout 300]
Results: scripts/cua_scenarios/results/real-<run>.jsonl and .md
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import shutil
import statistics
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import run as R  # noqa: E402

JUDGE_URL = "http://127.0.0.1:4119/v1/chat/completions"
FILLER = re.compile(
    r"\b(great question|i hope this helps|hope this helps|let me know if|feel free to|"
    r"happy to help|i'?d be happy to|certainly!|absolutely!|of course!|sure thing)\b", re.I)


# ── Driving one turn ──────────────────────────────────────────────────────────

def _new_conversation(sid: str, incognito: bool = False) -> str:
    conv = R._http("POST", "/conversations", {"title": f"[real-use] {sid}", "incognito": incognito})
    return conv.get("id") or conv.get("conversation", {}).get("id")


def _history_row(conv_id: str, turn_id: str) -> dict:
    """An incognito turn is never written to the database, so its status and
    reply come from the runtime's own state read. Reading only the database,
    RV-043 (the incognito scenario) sat at "missing" until the timeout on a
    turn that had long finished (2026-11-24)."""
    try:
        hist = R._http("GET", f"/conversations/{conv_id}/history")
    except Exception:
        return {}
    return next((t for t in hist.get("turns") or [] if t.get("turn_id") == turn_id), {})


def run_turn(s: dict, conv_id: str, text: str, timeout: float, log: list[str]) -> dict:
    started = time.time()
    turn = R._http("POST", f"/conversations/{conv_id}/turns", {"text": text})
    turn_id = turn.get("id") or turn.get("turn", {}).get("id") or turn.get("turn_id")
    answered: set[str] = set()
    status = "queued"
    while time.time() - started < timeout:
        for k, p in R._events(turn_id):
            if k in ("permission.request", "question.asked") and p.get("job_id") not in answered:
                answered.add(p.get("job_id"))
                try:
                    R._answer(k, p, s, log)
                except Exception as exc:
                    log.append(f"answer failed: {exc}")
        status = R._status(turn_id)
        if status == "missing":
            status = _history_row(conv_id, turn_id).get("status") or "missing"
        if status in R.FINAL:
            break
        time.sleep(1.0)
    else:
        status = "timeout"
        try:
            R._http("POST", f"/turns/{turn_id}/cancel", {})
        except Exception:
            pass
    events = R._events(turn_id)
    reply = next(((p.get("assistant_message") or {}).get("text") or ""
                  for k, p in events if k == "turn.completed"), "")
    if not events:
        # Incognito: no events to read, and no tool list either, so a no_tool
        # check passes only because nothing could be observed. Said in the log.
        reply = ((_history_row(conv_id, turn_id).get("assistant_message") or {}).get("text") or "")
        log.append("incognito turn: reply read from history; tool calls not observable")
    return {"text": text, "turn_id": turn_id, "status": status, "events": events,
            "reply": reply, "served": R._served_by(turn_id, events),
            "seconds": round(time.time() - started, 1),
            "tools": [str(p.get("name") or p.get("tool")) for k, p in events if k == "tool.call"]}


def _prose(reply: str, user_text: str) -> str:
    """The reply as the repeat check should see it. Two similar code blocks
    (an example, then a quiz) are not a repeated reply, and neither is a
    corrected sentence next to the user's original: RU-006 and RU-021 were
    failed for exactly those."""
    text = re.sub(r"```.*?```", "", reply, flags=re.S)
    keep = [p for p in re.split(r"\n\s*\n", text)
            if difflib.SequenceMatcher(None, p.lower(), user_text.lower()).ratio() < 0.5]
    return "\n\n".join(keep)


# ── Hard checks ───────────────────────────────────────────────────────────────

def _norm_digits(text: str) -> str:
    return re.sub(r"(?<=\d)[,\u00a0 ](?=\d{3}\b)", "", text)


def _words(text: str) -> int:
    return len(re.findall(r"\S+", text))


def _bullets(text: str) -> int:
    return sum(1 for line in text.splitlines()
               if re.match(r"\s*(?:[-*\u2022]|\d+[.)])\s+\S", line))


def _workspace_edit_check(turns: list[dict], max_changed: int) -> list[str]:
    """The workspace turn 1 made must have a newer version after the last turn,
    and the two versions may differ in at most `max_changed` lines: a one-slide
    change that rewrites the deck fails here even when it looks fine."""
    import sqlite3
    db = sqlite3.connect(R.DB)
    try:
        row = db.execute("SELECT workspace_id FROM turn_workspaces WHERE turn_id=?",
                         (turns[0]["turn_id"],)).fetchone()
        if row is None:
            return ["turn 1 made no workspace"]
        ws = row[0]
        versions = [v for (v,) in db.execute(
            "SELECT version FROM workspace_versions WHERE workspace_id=? ORDER BY version", (ws,))]
        if len(versions) < 2:
            return [f"workspace {ws} was never changed (still v{versions[-1] if versions else '?'})"]

        def files(v):
            return dict(db.execute("SELECT path, content FROM workspace_files WHERE workspace_id=? "
                                   "AND version=?", (ws, v)).fetchall())
        first, last = files(versions[0]), files(versions[-1])
    finally:
        db.close()
    changed = 0
    for path in set(first) | set(last):
        diff = difflib.ndiff(first.get(path, "").splitlines(), last.get(path, "").splitlines())
        changed += sum(1 for line in diff if line[:2] in ("+ ", "- "))
    if changed > max_changed:
        return [f"{changed} lines changed between v{versions[0]} and v{versions[-1]}, limit {max_changed}"]
    return []


def hard_checks(s: dict, turns: list[dict]) -> list[str]:
    final = turns[-1]["reply"]
    all_tools = [t for turn in turns for t in turn["tools"]]
    bad: list[str] = []
    for c in s.get("checks") or []:
        kind = c["type"]
        if kind == "max_words" and _words(final) > c["value"]:
            bad.append(f"{_words(final)} words, limit {c['value']}")
        elif kind == "word_range" and not (c["min"] <= _words(final) <= c["max"]):
            bad.append(f"{_words(final)} words, wanted {c['min']}-{c['max']}")
        elif kind == "reply_contains_any":
            got = _norm_digits(final).lower()
            if not any(_norm_digits(v).lower() in got for v in c["values"]):
                bad.append(f"reply has none of {c['values']}")
        elif kind == "final_reply_not_re":
            m = re.search(c["value"], final)
            if m:
                bad.append(f"reply contains {m.group(0)!r}")
        elif kind == "bullets" and _bullets(final) != c["value"]:
            bad.append(f"{_bullets(final)} bullets, wanted {c['value']}")
        elif kind == "no_tool":
            used = sorted(set(all_tools) & set(c["values"]))
            if used:
                bad.append(f"used {used}")
        elif kind == "workspace_edit_small":
            bad += _workspace_edit_check(turns, c["max_changed_lines"])
        elif kind == "tool_used_any" and not set(all_tools) & set(c["values"]):
            bad.append(f"none of {c['values']} was used (tools: {all_tools[:8]})")
        elif kind == "file_absent" and Path(c["path"]).exists():
            bad.append(f"{c['path']} still exists")
        elif kind == "file_exists" and not Path(c["path"]).exists():
            bad.append(f"{c['path']} missing")
        elif kind == "file_contains":
            p = Path(c["path"])
            if not p.exists() or c["value"] not in p.read_text(encoding="utf-8", errors="replace"):
                bad.append(f"{p.name} lost its original text")
        elif kind == "grouped":
            root = Path(c["dir"])
            loose = [p.name for p in root.iterdir() if p.is_file()] if root.exists() else ["(folder gone)"]
            total = sum(1 for p in root.rglob("*") if p.is_file()) if root.exists() else 0
            if loose:
                bad.append(f"still loose: {loose[:5]}")
            if total != c["files"]:
                bad.append(f"{total} files after sorting, expected {c['files']}")
        elif kind == "free_disk_gb":
            free = shutil.disk_usage("C:\\").free
            want = (free / 1e9, free / 2**30)
            nums = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", _norm_digits(final))]
            if not any(abs(n - w) <= max(1.0, w * 0.03) for n in nums for w in want):
                bad.append(f"free space is {want[0]:.1f} GB / {want[1]:.1f} GiB; reply numbers {nums[:6]}")
        elif kind == "window_title_any":
            titles = R.window_titles()
            if not any(v.lower() in t.lower() for t in titles for v in c["values"]):
                bad.append(f"no window titled like {c['values']}")
    return bad


# ── Judge ─────────────────────────────────────────────────────────────────────

def _result_text(ref: str | None) -> str:
    """A long tool result is stored as an asset and the event carries only its
    id; the judge failed true weather and phone answers for not seeing it."""
    if not ref:
        return ""
    import sqlite3
    db = sqlite3.connect(R.DB)
    try:
        rows = db.execute("SELECT text FROM asset_chunks WHERE asset_id=? ORDER BY ordinal LIMIT 3",
                          (ref,)).fetchall()
    finally:
        db.close()
    text = " ".join(r[0] for r in rows)
    return f" CONTENT: {text[:1500]}" if text else ""


def judge(s: dict, turns: list[dict]) -> tuple[str, str]:
    convo = []
    for i, t in enumerate(turns, 1):
        evidence = []
        for k, p in t["events"]:
            if k == "tool.call":
                evidence.append("CALL " + json.dumps({"name": p.get("name") or p.get("tool"),
                                                      "arguments": p.get("arguments")},
                                                     ensure_ascii=False)[:400])
            elif k == "tool.result":
                evidence.append("RESULT " + json.dumps(p, ensure_ascii=False)[:700]
                                + _result_text(p.get("result_ref")))
        new_chat = s["_turn_specs"][i - 1].get("new_conversation", False)
        convo.append({"turn": i, "new_chat": new_chat, "user": t["text"],
                      "tool_evidence": evidence[-14:], "assistant": t["reply"][:3500]})
    prompt = (
        "You grade a personal AI assistant the way a demanding but fair real user would. "
        "Judge against the rubric; it lists what the reply must do. Tool calls and results "
        "are ground truth; the assistant's words are only claims. FAIL only for: a wrong "
        "fact, missing something the rubric requires, ignoring a follow-up, claiming an "
        "action or live data no tool result supports, or real padding (a preamble, "
        "restating the request, a closing 'let me know' offer, saying the same thing "
        "twice). Lists, headings, tables and a length that fits the question are NOT "
        "padding, and leaving out something the rubric does not ask for is not a failure. "
        "A single short offer of a next step that adds something is fine. Tool evidence "
        "is cut short for space, so a truncated result is not a missing one. A tool call "
        "that ended in an error shows only its one-line summary here; the assistant saw its "
        "full message, so detail in the reply that plausibly came from it (a status code, "
        "a Settings path) is not invented. A new_chat "
        "turn has no access to earlier turns except through memory or saved tools. Answer "
        "with one line: PASS or FAIL, then ' - ' and a short reason.\n\nRUBRIC: " + s.get("rubric", "") + "\n\n"
        + json.dumps(convo, ensure_ascii=False, indent=1))
    body = {"model": "haiku", "messages": [{"role": "user", "content": prompt}]}
    try:
        req = urllib.request.Request(JUDGE_URL, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=240) as r:
            out = json.loads(r.read())["choices"][0]["message"]["content"].strip()
    except Exception as exc:
        return "MANUAL", f"judge unavailable: {exc}"
    head = out.split()[0].upper().strip(".:-*") if out else ""
    return {"PASS": "JUDGED_PASS", "FAIL": "JUDGED_FAIL"}.get(head, "MANUAL"), out[:400]


# ── One scenario ──────────────────────────────────────────────────────────────

def _clean_calendar(words: list[str]) -> None:
    """Delete Primnox (local) calendar events whose title contains any of
    `words`. A run's leftover "DBMS viva" made the next run's "cancel the viva"
    ambiguous, and the model rightly asked which one (2026-11-24)."""
    backend = HERE.parents[1] / "backend"
    if str(backend) not in sys.path:
        sys.path.insert(0, str(backend))
    from datetime import datetime
    from primnox2 import paths
    from primnox2.agenda import service as agenda
    from primnox2.storage import db
    paths.configure(R.DB.parent)
    db.configure(R.DB)
    span = (datetime(2000, 1, 1).astimezone(), datetime(2100, 1, 1).astimezone())
    for e in agenda.combined(*span, None)["events"]:
        if e["source"] == "local" and any(w.lower() in e["title"].lower() for w in words):
            agenda.delete(e["id"])


def _prepare(s: dict) -> None:
    if s.get("clean_dir"):
        shutil.rmtree(s["clean_dir"], ignore_errors=True)
    for p in s.get("clean_paths") or []:
        Path(p).unlink(missing_ok=True)
    if s.get("clean_calendar"):
        _clean_calendar(s["clean_calendar"])
    R._setup(s)


def run_scenario(s: dict, timeout: float) -> dict:
    _prepare(s)
    specs = [{"text": s["instruction"]}] + [
        f if isinstance(f, dict) else {"text": f} for f in s.get("followups") or []]
    s["_turn_specs"] = specs
    log: list[str] = []
    turns: list[dict] = []
    conv = _new_conversation(s["id"], bool(s.get("incognito")))
    for spec in specs:
        if spec.get("new_conversation"):
            conv = _new_conversation(s["id"] + "-b", bool(spec.get("incognito")))
        t = run_turn(s, conv, spec["text"], timeout, log)
        turns.append(t)
        if t["status"] != "completed":
            break

    bad: list[str] = []
    for i, t in enumerate(turns, 1):
        prose = _prose(t["reply"], t["text"])
        for b in R.invariants(s, t["events"], prose, t["status"], t["served"]):
            bad.append(f"turn {i}: {b}")
        m = FILLER.search(t["reply"])
        if m:
            bad.append(f"turn {i}: filler {m.group(0)!r}")
    hard = hard_checks(s, turns) if turns and turns[-1]["status"] == "completed" else []
    if bad or hard:
        verdict, why = "FAIL", "; ".join(bad + hard)
        jv, jwhy = judge(s, turns) if turns[-1]["status"] == "completed" else ("MANUAL", "")
        why += f" | judge: {jwhy}"
    else:
        verdict, why = judge(s, turns)
        if verdict == "MANUAL" and not s.get("rubric"):
            verdict = "PASS"
    return {"id": s["id"], "category": s["category"], "verdict": verdict, "why": why,
            "invariant_failures": bad, "hard_failures": hard, "answers": log,
            "turns": [{"user": t["text"], "reply": t["reply"][:2500], "tools": t["tools"],
                       "status": t["status"], "served": t["served"], "seconds": t["seconds"],
                       "words": _words(t["reply"]), "turn_id": t["turn_id"]} for t in turns]}


def rejudge(path: Path, by_id: dict) -> None:
    """Grade a finished run again from the events in the database: for a
    judge or invariant that was wrong, not for a new attempt at the task.
    Hard checks keep their original result, since the machine has moved on."""
    out = path.with_name(path.stem + "-rejudged.jsonl")
    out.unlink(missing_ok=True)
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        s = by_id[r["id"]]
        specs = [{"text": s["instruction"]}] + [
            f if isinstance(f, dict) else {"text": f} for f in s.get("followups") or []]
        s["_turn_specs"] = specs
        turns = []
        for t in r["turns"]:
            events = R._events(t["turn_id"])
            turns.append({**t, "text": t["user"], "events": events,
                          "reply": next(((p.get("assistant_message") or {}).get("text") or ""
                                         for k, p in events if k == "turn.completed"), "")})
        bad = []
        for i, t in enumerate(turns, 1):
            prose = _prose(t["reply"], t["text"])
            bad += [f"turn {i}: {b}" for b in R.invariants(s, t["events"], prose, t["status"], t["served"])]
            m = FILLER.search(t["reply"])
            if m:
                bad.append(f"turn {i}: filler {m.group(0)!r}")
        hard = r.get("hard_failures") or []
        jv, jwhy = judge(s, turns) if turns[-1]["status"] == "completed" else ("MANUAL", "")
        verdict, why = ("FAIL", "; ".join(bad + hard) + f" | judge: {jwhy}") if (bad or hard) else (jv, jwhy)
        r.update(verdict=verdict, why=why, invariant_failures=bad)
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"{r['id']}: {verdict} {why[:200]}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids")
    ap.add_argument("--category")
    ap.add_argument("--timeout", type=float, default=300)
    ap.add_argument("--profile", default="Claude Code")
    ap.add_argument("--catalogue", default=str(HERE / "real_use.json"))
    ap.add_argument("--rejudge", help="a real-*.jsonl to re-grade from the database, no new turns")
    args = ap.parse_args()
    R.EXPECT_PROFILE = args.profile

    cat = json.loads(Path(args.catalogue).read_text(encoding="utf-8"))
    if args.ids:
        want = set(args.ids.split(","))
        cat = [s for s in cat if s["id"] in want]
    if args.category:
        cat = [s for s in cat if s["category"].startswith(args.category)]

    if args.rejudge:
        rejudge(Path(args.rejudge), {s["id"]: s for s in cat})
        return

    R.SCRATCH.mkdir(exist_ok=True)
    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    run = time.strftime("%Y%m%d-%H%M%S")
    jl = out_dir / f"real-{run}.jsonl"
    results = []
    for s in cat:
        r = run_scenario(s, args.timeout)
        results.append(r)
        with jl.open("a", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        secs = "+".join(str(t["seconds"]) for t in r["turns"])
        print(f"{r['id']}: {r['verdict']} ({secs}s) {r['why'][:220]}", flush=True)

    kinds = ("PASS", "JUDGED_PASS", "FAIL", "JUDGED_FAIL", "MANUAL")
    counts = {v: sum(1 for r in results if r["verdict"] == v) for v in kinds}
    secs = [t["seconds"] for r in results for t in r["turns"]]
    words = [t["words"] for r in results for t in r["turns"]]
    lines = [f"# Real-use run {run}", "",
             " · ".join(f"{k} {counts[k]}" for k in kinds) + f" · total {len(results)}",
             f"Median turn {statistics.median(secs) if secs else 0}s · "
             f"median reply {statistics.median(words) if words else 0} words", "",
             "| id | verdict | turns | s | why |", "|---|---|---|---|---|"]
    for r in results:
        s_ = "+".join(str(t["seconds"]) for t in r["turns"])
        lines.append(f"| {r['id']} | {r['verdict']} | {len(r['turns'])} | {s_} | "
                     f"{r['why'][:200].replace('|', '/')} |")
    (out_dir / f"real-{run}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n{counts} -> {out_dir / ('real-' + run + '.md')}", flush=True)


if __name__ == "__main__":
    main()
