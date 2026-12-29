"""Which conversations are code sessions, and the folder each one works in."""
from __future__ import annotations

import re
import time
from pathlib import Path

from ..chat import told, turns
from ..storage import db


class FolderError(ValueError):
    pass


# How a session works. 'ask': every edit is shown and approved first. 'edits':
# edits apply straight away. 'plan': read only — Primnox looks around and
# proposes a plan, and nothing in the folder changes. 'auto': edits and commands
# both go ahead, except the commands coding/command_risk.py puts to the person.
# Commands ask in every other mode (coding/tools.py code_run is always_ask).
MODES = ("ask", "edits", "auto", "plan")
DEFAULT_MODE = "ask"

# How hard the model thinks (tracker 9.16; models/gateway.py turn_effort says
# what each means per provider). 'auto' changes nothing.
EFFORTS = ("auto", "low", "medium", "high")
DEFAULT_EFFORT = "auto"


def _real_folder(folder: str) -> Path:
    text = (folder or "").strip().strip('"')
    if not text:
        raise FolderError("Choose a folder for the session.")
    path = Path(text).expanduser()
    if not path.is_absolute():
        raise FolderError(f"{text} is not a full path. Use one like C:\\Users\\you\\project.")
    try:
        real = path.resolve(strict=True)
    except (OSError, RuntimeError):
        raise FolderError(f"{text} does not exist.")
    if not real.is_dir():
        raise FolderError(f"{real} is a file, not a folder.")
    return real


def create(folder: str, mode: str = DEFAULT_MODE, engine: str = "", model: "str | None" = None, thinking: "str | None" = None) -> dict:
    """A new conversation bound to `folder`.

    Titled "New Chat" on purpose: the runtime retitles that from the first
    message, which says what the session is for better than the folder does.
    The folder is shown beside the title instead. `model` and `thinking`: what another agent works with,
    when it was chosen already (engines.py); None is what was chosen last.
    """
    real = _real_folder(folder)
    if (mode or DEFAULT_MODE) not in MODES:
        raise FolderError(f"Unknown mode {mode!r}. Use one of: {', '.join(MODES)}.")
    from . import engines
    try:
        who = engines.check(engine)
    except engines.EngineError as exc:
        raise FolderError(str(exc))
    conv = turns.create_conversation(title="New Chat")
    with db.tx() as c:
        c.execute("INSERT INTO code_sessions (conversation_id, folder, created_at) VALUES (?,?,?)",
                  (conv["id"], str(real), int(time.time() * 1000)))
    mode = set_mode(conv["id"], mode)
    if who:
        engines.begin_with(conv["id"], who, model, thinking)
    return {**conv, "folder": str(real), "turn_count": 0, "mode": mode, "effort": DEFAULT_EFFORT, "engine": who or engines.PRIMNOX}


def mode_for(conversation_id: str | None) -> str | None:
    """The session's mode, or None when the conversation is not a code session."""
    if not conversation_id:
        return None
    row = db.connect().execute(
        "SELECT st.mode FROM code_sessions s LEFT JOIN code_session_settings st"
        "  ON st.conversation_id = s.conversation_id WHERE s.conversation_id = ?",
        (conversation_id,)).fetchone()
    if row is None:
        return None
    return row["mode"] if row["mode"] in MODES else DEFAULT_MODE


def set_mode(conversation_id: str, mode: str) -> str:
    mode = (mode or DEFAULT_MODE).strip().lower()
    if mode not in MODES:
        raise FolderError(f"Unknown mode {mode!r}. Use one of: {', '.join(MODES)}.")
    with db.tx() as c:
        c.execute("INSERT INTO code_session_settings (conversation_id, mode, updated_at) VALUES (?,?,?)"
                  " ON CONFLICT(conversation_id) DO UPDATE SET mode = excluded.mode,"
                  " updated_at = excluded.updated_at",
                  (conversation_id, mode, int(time.time() * 1000)))
    return mode


def effort_for(conversation_id: str | None) -> str | None:
    """The session's effort, or None when the conversation is not a code session."""
    if not conversation_id:
        return None
    row = db.connect().execute(
        "SELECT e.effort FROM code_sessions s LEFT JOIN code_session_effort e"
        "  ON e.conversation_id = s.conversation_id WHERE s.conversation_id = ?",
        (conversation_id,)).fetchone()
    if row is None:
        return None
    return row["effort"] if row["effort"] in EFFORTS else DEFAULT_EFFORT


def set_effort(conversation_id: str, effort: str) -> str:
    effort = (effort or "").strip().lower()
    if effort not in EFFORTS:
        raise FolderError(f"Unknown effort {effort!r}. Use one of: {', '.join(EFFORTS)}.")
    with db.tx() as c:
        c.execute("INSERT INTO code_session_effort (conversation_id, effort, updated_at) VALUES (?,?,?)"
                  " ON CONFLICT(conversation_id) DO UPDATE SET effort = excluded.effort,"
                  " updated_at = excluded.updated_at",
                  (conversation_id, effort, int(time.time() * 1000)))
    return effort


def approval_mode(conversation_id: str | None, global_mode: str) -> str:
    """The approval preset for a request in this conversation.

    Outside a code session, the Primnox-wide setting. Inside one, the
    session's mode decides edits: 'edits' and 'auto' approve them, 'ask' and 'plan' ask
    (never looser than the global setting: 'off' stays 'off')."""
    mode = mode_for(conversation_id)
    if mode is None:
        return global_mode
    if mode in ("edits", "auto"):
        return "all"
    return "off" if global_mode == "off" else "safe"


def folder_for(conversation_id: str | None) -> Path | None:
    if not conversation_id:
        return None
    row = db.connect().execute("SELECT folder FROM code_sessions WHERE conversation_id = ?",
                               (conversation_id,)).fetchone()
    return Path(row["folder"]) if row else None


def ids() -> set[str]:
    rows = db.connect().execute("SELECT conversation_id FROM code_sessions").fetchall()
    return {r["conversation_id"] for r in rows}


def list_sessions(limit: int = 200, archived: bool = False) -> list[dict]:
    """The sessions in the Code list, newest first; `archived` lists the ones
    put away instead, which had no way back: the chats' archive leaves Code
    sessions out (app.list_conversations)."""
    rows = db.connect().execute(
        "SELECT c.id, c.title, c.created_at, c.updated_at, c.pinned_at, c.archived_at, s.folder,"
        "       COALESCE(st.mode, 'ask') AS mode,"
        "       COALESCE(e.effort, 'auto') AS effort,"
        "       COALESCE(g.engine, 'primnox') AS engine,"
        "       (SELECT COUNT(*) FROM turns t WHERE t.conversation_id = c.id) AS turn_count,"
        "       (SELECT t.status FROM turns t WHERE t.conversation_id = c.id"
        "         ORDER BY t.seq_in_conversation DESC LIMIT 1) AS last_status"
        "  FROM code_sessions s JOIN conversations c ON c.id = s.conversation_id"
        "  LEFT JOIN code_session_settings st ON st.conversation_id = s.conversation_id"
        "  LEFT JOIN code_session_effort e ON e.conversation_id = s.conversation_id"
        "  LEFT JOIN code_session_engine g ON g.conversation_id = s.conversation_id"
        f" WHERE c.archived_at IS {'NOT ' if archived else ''}NULL"
        " ORDER BY c.updated_at DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        row = dict(r)
        row["activity"] = _activity(row.pop("last_status"))
        out.append(row)
    return out


def _activity(status: str | None) -> str | None:
    """What a session's row should say about its newest request, seen from
    another session: still working, stopped to ask, or failed. Nothing once it
    finished or was stopped on purpose."""
    if status == "awaiting_input":
        return "waiting"
    if status == "failed":
        return "failed"
    if status in ("queued", "thinking", "streaming", "tool_running"):
        return "working"
    return None


def recent_folders(limit: int = 8) -> list[str]:
    return [p["folder"] for p in recent_projects(limit)]


def recent_projects(limit: int = 8) -> list[dict]:
    """The folders worked in, most recent first, with how much was done there.

    Archived sessions count: a project does not stop being recent because its
    old sessions were tidied away."""
    rows = db.connect().execute(
        "SELECT s.folder, MAX(c.updated_at) AS last, COUNT(*) AS sessions FROM code_sessions s"
        "  JOIN conversations c ON c.id = s.conversation_id"
        " GROUP BY s.folder ORDER BY last DESC LIMIT ?", (limit,)).fetchall()
    return [{"folder": r["folder"], "updated_at": r["last"], "sessions": r["sessions"]}
            for r in rows if Path(r["folder"]).is_dir()]


# ── Commands the person always allows ───────────────────────────────────────
# Anything that can join a second command onto the first, or hand text to a
# shell, keeps asking: "npm test; Remove-Item -Recurse ~" must never ride on a
# rule for "npm test".
_CHAINING = re.compile(r"[;&|<>`\n\r]|\$\(|\$\{|@\(")
# A shell runs whatever its arguments say (-Command, -EncodedCommand and its
# abbreviation -e, /c, /k), so a rule for one is the exact command.
_SHELLS = {"powershell", "pwsh", "cmd", "bash", "sh", "wsl", "zsh"}
# An interpreter does too when handed code inline (python -c, node -p,
# node --eval, ruby -e…): any flag first means the exact command. Running a
# file or a module is narrower, and the rule names it: "python -m pytest",
# never "python -m".
_INTERPRETERS = {"python", "python3", "py", "node", "deno", "bun", "ruby", "perl", "php", "lua"}
# Runners whose next word is the thing run: "npm run dev", not "npm run".
_RUNNERS = {"run", "exec", "x", "dlx", "script"}
_NEVER = {"iex", "invoke-expression", "start-process", "remove-item", "rm", "del", "rmdir", "rd", "format",
          "invoke-command", "icm", "saps", "start"}


def rule_for(command: str) -> str | None:
    """The rule "Always allow" would make for `command`, or None when none is safe."""
    # Chaining is looked for before whitespace is folded: a newline is a
    # second command, and folding it into a space hid it.
    if _CHAINING.search(command or ""):
        return None
    text = " ".join((command or "").split())
    if not text:
        return None
    words = text.split(" ")
    # A full path to the program is the program: C:\Python311\python.exe is python.
    head = re.split(r"[\\/]", words[0])[-1].lower().removesuffix(".exe")
    if head in _NEVER:
        return None
    if head in _SHELLS:
        return text
    if head in _INTERPRETERS and len(words) > 1:
        if words[1] == "-m" and len(words) > 2:
            return " ".join(words[:3])
        if words[1].startswith(("-", "/")):
            return text
        return " ".join(words[:2])
    if len(words) > 2 and (words[1].startswith("-") or words[1].lower() in _RUNNERS):
        return " ".join(words[:3])
    return " ".join(words[:2])


def _matches(rule: str, command: str) -> bool:
    if _CHAINING.search(command or ""):
        return False
    text = " ".join((command or "").split())
    if not text:
        return False
    return text == rule or text.startswith(rule + " ")


def command_allowed(conversation_id: str | None, command: str) -> bool:
    if not conversation_id:
        return False
    rows = db.connect().execute("SELECT prefix FROM code_command_rules WHERE conversation_id = ?",
                                (conversation_id,)).fetchall()
    return any(_matches(r["prefix"], command) for r in rows)


def allow_command(conversation_id: str, command: str) -> str | None:
    rule = rule_for(command)
    if rule is None or mode_for(conversation_id) is None:
        return None
    with db.tx() as c:
        c.execute("INSERT OR IGNORE INTO code_command_rules (conversation_id, prefix, created_at) VALUES (?,?,?)",
                  (conversation_id, rule, int(time.time() * 1000)))
    return rule


def command_rules(conversation_id: str) -> list[str]:
    rows = db.connect().execute("SELECT prefix FROM code_command_rules WHERE conversation_id = ? ORDER BY created_at",
                                (conversation_id,)).fetchall()
    return [r["prefix"] for r in rows]


def remove_command_rule(conversation_id: str, prefix: str) -> None:
    with db.tx() as c:
        c.execute("DELETE FROM code_command_rules WHERE conversation_id = ? AND prefix = ?", (conversation_id, prefix))


# ── Fork ─────────────────────────────────────────────────────────────────────
def fork(conversation_id: str, up_to_turn_id: str | None = None) -> dict:
    """A new session in the same folder and mode that carries this one's
    conversation up to (and including) `up_to_turn_id`, or all of it.

    The questions and replies are copied, so the model sees the same history.
    The steps between (each read, diff and command output) live in the event
    log and are not copied; the fork shows those requests as their text."""
    from ..ids import new_id

    folder = folder_for(conversation_id)
    if folder is None:
        raise FolderError("That isn't a Code session.")
    conn = db.connect()
    src = conn.execute("SELECT title FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
    limit = None
    if up_to_turn_id:
        row = conn.execute("SELECT seq_in_conversation FROM turns WHERE id = ? AND conversation_id = ?",
                           (up_to_turn_id, conversation_id)).fetchone()
        if row is None:
            raise FolderError("That request isn't in this session.")
        limit = row[0]
    turn_rows = conn.execute(
        "SELECT * FROM turns WHERE conversation_id = ? AND status IN ('completed','cancelled')"
        + (" AND seq_in_conversation <= ?" if limit is not None else "") + " ORDER BY seq_in_conversation",
        (conversation_id, limit) if limit is not None else (conversation_id,)).fetchall()
    title = f"{(src['title'] if src else 'Session')} (fork)"
    from . import engines
    worker = engines.row(conversation_id)
    row = create(str(folder), mode_for(conversation_id) or DEFAULT_MODE, worker["engine"] if worker else "")
    new_conv = row["id"]
    if worker:
        # The same agent, model and thinking. It starts a conversation of its own and is told this one (_said_before).
        engines.keep(new_conv, worker["engine"], model=worker["model"], thinking=worker["thinking"])
    with db.tx() as c:
        c.execute("UPDATE conversations SET title = ? WHERE id = ?", (title, new_conv))
        for i, t in enumerate(turn_rows, start=1):
            tid = new_id("turn")
            c.execute("INSERT INTO turns (id, conversation_id, seq_in_conversation, status, created_at, completed_at)"
                      " VALUES (?,?,?,?,?,?)", (tid, new_conv, i, t["status"], t["created_at"], t["completed_at"]))
            for m in conn.execute("SELECT * FROM messages WHERE turn_id = ?", (t["id"],)).fetchall():
                c.execute("INSERT INTO messages (id, turn_id, role, text, model_text, partial, blocks, usage, created_at)"
                          " VALUES (?,?,?,?,?,?,?,?,?)",
                          (new_id("msg"), tid, m["role"], m["text"], m["model_text"], m["partial"], m["blocks"],
                           m["usage"], m["created_at"]))
            told.copy(c, t["id"], tid)
        for rule in command_rules(conversation_id):
            c.execute("INSERT OR IGNORE INTO code_command_rules (conversation_id, prefix, created_at) VALUES (?,?,?)",
                      (new_conv, rule, int(time.time() * 1000)))
    from . import dirs
    dirs.copy(conversation_id, new_conv)
    return {**row, "title": title, "turn_count": len(turn_rows)}
