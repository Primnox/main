# backend/procedures.py
"""Procedural memory: after every task that used memory or computer-use tools, keep a guide for next time.

The harness writes the guide, not the model, so it happens every single time. A guide is the user's goal,
the tool steps in order (short arguments, never tool output) and whether each step worked. Guides live in
their own table next to the memories (memory.db), so they never show up as facts about the user.

  - saved only when every step succeeded;
  - secrets never stored: argument values that look like passwords, PINs, tokens or keys are redacted,
    tool outputs (screen text, search results, memories) are never stored at all;
  - a newer way of doing the same task replaces the steps and the old version is kept in the guide's
    history (the memory system's "replaces, keep history" rule); one-step memory saves keep a single
    guide per tool so they do not flood the table;
  - before a new task, the best-matching guides (up to 2) are given to the model.
"""
import json
import re
import sqlite3
from datetime import datetime
from difflib import SequenceMatcher

from logger import get_logger
from memory import DB_PATH

log = get_logger("procedures")

MEMORY_TOOLS = {"save_memory", "search_memory", "save_note", "search_notes", "add_task", "list_tasks", "complete_task",
                "set_reminder"}
COMPUTER_TOOLS = {"read_screen", "describe_screen_vision"}   # plus any future click / type / open-app tools
SECRET_KEY = re.compile(r"pass(word|code)?|pin|token|secret|api[_ -]?key|otp|cvv|ssn", re.I)
SECRET_VALUE = re.compile(r"\b(pass(word|code)?|pin|token|secret|api[_ -]?key|otp|cvv)\b\s*(is|:|=)?\s*\S+", re.I)


def _db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.execute("""CREATE TABLE IF NOT EXISTS procedures (
        id INTEGER PRIMARY KEY AUTOINCREMENT, goal TEXT NOT NULL, signature TEXT NOT NULL, steps TEXT NOT NULL,
        uses INTEGER DEFAULT 1, history TEXT DEFAULT '[]', created TEXT, updated TEXT)""")
    conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS procedures_fts USING fts5(goal, content='procedures', content_rowid='id')")
    conn.execute("""CREATE TRIGGER IF NOT EXISTS procedures_ai AFTER INSERT ON procedures BEGIN
        INSERT INTO procedures_fts(rowid, goal) VALUES (new.id, new.goal); END;""")
    conn.execute("""CREATE TRIGGER IF NOT EXISTS procedures_au AFTER UPDATE ON procedures BEGIN
        INSERT INTO procedures_fts(procedures_fts, rowid, goal) VALUES('delete', old.id, old.goal);
        INSERT INTO procedures_fts(rowid, goal) VALUES (new.id, new.goal); END;""")
    return conn


def _redact(args):
    out = {}
    for k, v in (args or {}).items():
        v = str(v)
        if SECRET_KEY.search(k) or SECRET_VALUE.search(v):
            v = "[redacted]"
        out[k] = v[:60]
    return out


def should_record(steps):
    tools = [s["tool"] for s in steps]
    return bool(steps) and all(s["ok"] for s in steps) and (
        len(steps) >= 2 or any(t in MEMORY_TOOLS | COMPUTER_TOOLS for t in tools))


def record(goal, steps):
    """steps: [{"tool": name, "args": {...}, "ok": bool}]. Returns "added", "updated" or None."""
    if not should_record(steps):
        return None
    goal = SECRET_VALUE.sub("[redacted]", goal.strip())[:300]
    clean = [{"tool": s["tool"], "args": _redact(s.get("args")), "ok": True} for s in steps]
    sig = "+".join(s["tool"] for s in clean)
    single_memory = len(clean) == 1 and clean[0]["tool"] in MEMORY_TOOLS
    now = datetime.now().isoformat()
    conn = _db()
    try:
        sim = lambda r: SequenceMatcher(None, goal.lower(), r[1].lower()).ratio()
        rows = conn.execute("SELECT id, goal, steps, uses, history, signature FROM procedures").fetchall()
        same_sig = [r for r in rows if r[5] == sig]
        match = None
        if single_memory and same_sig:
            match = same_sig[0]                                   # one guide per one-step memory tool
        else:
            best_same = max(same_sig, key=sim, default=None)      # same steps, similar goal: same guide
            best_any = max([r for r in rows if not (len(json.loads(r[2])) == 1 and r[5] in MEMORY_TOOLS)],
                           key=sim, default=None)                 # same goal done a new way: replace its steps
            if best_same and sim(best_same) >= 0.6:
                match = best_same
            elif best_any and sim(best_any) >= 0.8:
                match = best_any
        if match:
            history = json.loads(match[4] or "[]")
            history = (history + [{"goal": match[1], "steps": json.loads(match[2]), "replaced": now}])[-5:]
            conn.execute("UPDATE procedures SET goal = ?, signature = ?, steps = ?, uses = ?, history = ?, updated = ? WHERE id = ?",
                         (goal, sig, json.dumps(clean), match[3] + 1, json.dumps(history), now, match[0]))
            conn.commit()
            return "updated"
        conn.execute("INSERT INTO procedures (goal, signature, steps, created, updated) VALUES (?, ?, ?, ?, ?)",
                     (goal, sig, json.dumps(clean), now, now))
        conn.commit()
        return "added"
    finally:
        conn.close()


def find(goal, limit=2):
    words = re.sub(r"[^a-zA-Z0-9\s]", " ", goal or "").split()
    words = [w for w in words if len(w) > 2]
    if not words:
        return []
    conn = _db()
    try:
        rows = conn.execute("""SELECT p.goal, p.steps, p.uses FROM procedures_fts f JOIN procedures p ON f.rowid = p.id
                               WHERE procedures_fts MATCH ? ORDER BY bm25(procedures_fts) LIMIT ?""",
                            (" OR ".join(words), limit)).fetchall()
    except sqlite3.OperationalError as e:
        log.warning(f"guide search failed: {e}")
        return []
    finally:
        conn.close()
    return [{"goal": g, "steps": json.loads(s), "uses": u} for g, s, u in rows]


def format_for_prompt(guides):
    if not guides:
        return ""
    lines = []
    for g in guides:
        steps = "; ".join(f"{s['tool']}({', '.join(f'{k}={v}' for k, v in s['args'].items())})" for s in g["steps"])
        lines.append(f"- \"{g['goal'][:120]}\" -> {steps[:300]}")
    return ("\n\n[GUIDES FROM PAST TASKS] How similar requests were done successfully before. Follow them when "
            "they fit the current request; ignore them otherwise.\n" + "\n".join(lines))
