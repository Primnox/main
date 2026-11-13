"""Links: any item to any other, so the things that belong together can be
reached from each other.

An item is named by its id, and the id says what it is:

  task_…   a task              cal_…   a Primnox calendar event
  rem_…    a reminder          ws_…    a note (or any workspace a chat made)
  conv_…   a chat

Two kinds of connection are read back together by `linked()`:
  - links someone made (this table): "this task is for that meeting";
  - links that are facts already: the chat an item was made in (its
    origin_turn_id), a task's reminders and steps, an event's reminders.
The second kind is never stored, so it cannot go stale.
"""
from __future__ import annotations

from datetime import datetime

from ..ids import new_id
from ..storage import db

PREFIXES = {"task_": "task", "cal_": "event", "rem_": "reminder", "ws_": "note", "conv_": "conversation"}
KINDS = tuple(PREFIXES.values())


class LinkError(ValueError):
    pass


def kind_of(item_id: str) -> str:
    item_id = str(item_id or "").strip()
    for prefix, kind in PREFIXES.items():
        if item_id.startswith(prefix):
            return kind
    if item_id.startswith("google:"):
        raise LinkError("Google Calendar events can't be linked: Primnox can read them but keeps nothing of them.")
    raise LinkError(f"{item_id!r} isn't the id of a task, event, reminder, note or chat.")


def _when(ms: int | None) -> str:
    return datetime.fromtimestamp(ms / 1000).astimezone().strftime("%a %d %b %H:%M") if ms else ""


def resolve(item_id: str) -> dict | None:
    """{id, kind, title, detail, done} for an item, or None if it is gone."""
    kind = kind_of(item_id)
    c = db.connect()
    if kind == "task":
        r = c.execute("SELECT title, status, due_at, due_all_day FROM tasks WHERE id=? AND deleted_at IS NULL",
                      (item_id,)).fetchone()
        if r is None:
            return None
        due = ""
        if r["due_at"]:
            local = datetime.fromtimestamp(r["due_at"] / 1000).astimezone()
            due = "due " + (local.strftime("%a %d %b") if r["due_all_day"] else local.strftime("%a %d %b %H:%M"))
        return {"id": item_id, "kind": kind, "title": r["title"], "detail": due, "done": r["status"] == "done"}
    if kind == "event":
        from ..agenda import service as agenda
        e = agenda.get(item_id)
        if e is None:
            return None
        start = agenda.parse(e["start"])
        detail = start.strftime("%a %d %b") + ("" if e["all_day"] else start.strftime(" %H:%M"))
        return {"id": item_id, "kind": kind, "title": e["title"], "detail": detail, "done": False, "start": e["start"]}
    if kind == "reminder":
        r = c.execute("SELECT text, fire_at, status FROM reminders WHERE id=?", (item_id,)).fetchone()
        if r is None or r["status"] == "cancelled":
            return None
        return {"id": item_id, "kind": kind, "title": r["text"],
                "detail": ("went off " if r["status"] == "done" else "") + _when(r["fire_at"]),
                "done": r["status"] == "done"}
    if kind == "note":
        r = c.execute("SELECT title FROM workspaces WHERE id=?", (item_id,)).fetchone()
        return None if r is None else {"id": item_id, "kind": kind, "title": r["title"], "detail": "", "done": False}
    r = c.execute("SELECT title FROM conversations WHERE id=?", (item_id,)).fetchone()
    return None if r is None else {"id": item_id, "kind": kind, "title": r["title"] or "Chat", "detail": "", "done": False}


def _pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


def link(a: str, b: str, *, origin: str = "user") -> dict:
    a, b = str(a or "").strip(), str(b or "").strip()
    if a == b:
        raise LinkError("An item can't be linked to itself.")
    for item in (a, b):
        if resolve(item) is None:
            raise LinkError(f"There is no {kind_of(item)} {item!r}.")
    x, y = _pair(a, b)
    with db.tx() as c:
        c.execute("INSERT OR IGNORE INTO links (id,a_kind,a_id,b_kind,b_id,origin,created_at) VALUES (?,?,?,?,?,?,?)",
                  (new_id("link"), kind_of(x), x, kind_of(y), y, origin,
                   int(datetime.now().timestamp() * 1000)))
    return {"a": resolve(a), "b": resolve(b)}


def unlink(a: str, b: str) -> bool:
    x, y = _pair(str(a or "").strip(), str(b or "").strip())
    with db.tx() as c:
        return c.execute("DELETE FROM links WHERE a_id=? AND b_id=?", (x, y)).rowcount > 0


def _origin_chat(table: str, item_id: str) -> str | None:
    from ..chat import turns
    r = db.connect().execute(f"SELECT origin_turn_id FROM {table} WHERE id=?", (item_id,)).fetchone()
    return turns.conversation_of(r["origin_turn_id"]) if r and r["origin_turn_id"] else None


_TABLE = {"task": "tasks", "event": "calendar_events", "reminder": "reminders", "note": "workspaces"}


def linked(item_id: str) -> list[dict]:
    """Everything connected to `item_id`, each once, with `how` saying why:
    "linked" (someone linked them), "made_in" / "made_here" (the chat it came
    from / what a chat made), "reminder", "about" (what a reminder is for),
    "step" / "part_of" (a task's subtasks / its parent)."""
    kind = kind_of(item_id)
    c = db.connect()
    found: dict[str, str] = {}

    def add(other: str | None, how: str):
        if other and other != item_id and other not in found:
            found[other] = how

    for r in c.execute("SELECT a_id, b_id FROM links WHERE a_id=? OR b_id=?", (item_id, item_id)):
        add(r["b_id"] if r["a_id"] == item_id else r["a_id"], "linked")
    if kind in _TABLE:
        add(_origin_chat(_TABLE[kind], item_id), "made_in")
    if kind == "task":
        for r in c.execute("SELECT id FROM reminders WHERE task_id=? AND status!='cancelled'", (item_id,)):
            add(r["id"], "reminder")
        parent = c.execute("SELECT parent_id FROM tasks WHERE id=?", (item_id,)).fetchone()
        add(parent["parent_id"] if parent else None, "part_of")
        for r in c.execute("SELECT id FROM tasks WHERE parent_id=? AND deleted_at IS NULL", (item_id,)):
            add(r["id"], "step")
    elif kind == "event":
        for r in c.execute("SELECT id FROM reminders WHERE event_id=? AND status!='cancelled'", (item_id,)):
            add(r["id"], "reminder")
    elif kind == "reminder":
        r = c.execute("SELECT task_id, event_id FROM reminders WHERE id=?", (item_id,)).fetchone()
        if r:
            add(r["task_id"], "about")
            add(r["event_id"], "about")
    elif kind == "conversation":
        turn_ids = [r["id"] for r in c.execute("SELECT id FROM turns WHERE conversation_id=?", (item_id,))]
        if turn_ids:
            marks = ",".join("?" * len(turn_ids))
            for table in ("tasks", "calendar_events", "reminders", "workspaces"):
                extra = " AND deleted_at IS NULL" if table == "tasks" else ""
                for r in c.execute(f"SELECT id FROM {table} WHERE origin_turn_id IN ({marks}){extra}", turn_ids):
                    add(r["id"], "made_here")

    out, gone = [], []
    for other, how in found.items():
        item = resolve(other)
        if item is None:
            gone.append(other)
            continue
        out.append({**item, "how": how})
    if gone:
        # A link whose other end was deleted: swept the first time it is read.
        with db.tx() as w:
            for other in gone:
                x, y = _pair(item_id, other)
                w.execute("DELETE FROM links WHERE a_id=? AND b_id=?", (x, y))
    order = {"task": 0, "event": 1, "reminder": 2, "note": 3, "conversation": 4}
    return sorted(out, key=lambda i: (order[i["kind"]], i["title"].lower()))


def search(query: str, limit: int = 20) -> list[dict]:
    """Items whose title contains `query`: for "link to…" and global search."""
    q = f"%{(query or '').strip().lower()}%"
    if q == "%%":
        return []
    c = db.connect()
    ids = [r["id"] for r in c.execute(
        "SELECT id FROM tasks WHERE deleted_at IS NULL AND lower(title) LIKE ? ORDER BY updated_at DESC LIMIT ?", (q, limit))]
    ids += [r["id"] for r in c.execute(
        "SELECT id FROM calendar_events WHERE lower(title) LIKE ? ORDER BY starts_at DESC LIMIT ?", (q, limit))]
    # An event's own reminder is not offered on its own: it is the event's
    # (it moves and goes with it), and listing both showed the title twice.
    ids += [r["id"] for r in c.execute(
        "SELECT id FROM reminders WHERE status!='cancelled' AND event_id IS NULL AND lower(text) LIKE ? "
        "ORDER BY fire_at DESC LIMIT ?", (q, limit))]
    ids += [r["id"] for r in c.execute(
        "SELECT id FROM workspaces WHERE lower(title) LIKE ? ORDER BY updated_at DESC LIMIT ?", (q, limit))]
    ids += [r["id"] for r in c.execute(
        "SELECT id FROM conversations WHERE lower(title) LIKE ? ORDER BY updated_at DESC LIMIT ?", (q, limit))]
    return [item for item in (resolve(i) for i in ids) if item][: limit * 2]
