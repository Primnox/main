"""Task and reminder tools.

Three kinds of thing, and the descriptions say which is which, because a model
offered `calendar_add`, `task_add` and `reminder_add` side by side needs to be
told the difference rather than guess it:

  calendar_add  something that takes up time ("dentist 3-4pm")
  task_add      something to get done, maybe by a day or time ("finish the essay by Friday")
  reminder_add  a nudge at a moment ("remind me at 6 to call mum", "in 20 minutes")

Every result states what was stored in plain words, the exact time included,
so the model's reply can repeat a verified fact instead of its own guess at
what "tomorrow evening" meant. The prompt carries the date but not the time
(it is cached per day), so reminders also take `in_minutes`, computed here.
"""
from __future__ import annotations

from datetime import datetime

from ..storage import db
from ..tools.registry import LOW, MEDIUM, ToolContext, ToolSpec, register
from . import reminders, service, tasks


# ── formatting ───────────────────────────────────────────────────────────────
def _relative(target: datetime, now: datetime) -> str:
    seconds = int((target - now).total_seconds())
    future, s = seconds >= 0, abs(seconds)
    if s < 30:
        return "now"
    minutes = (s + 30) // 60      # nearest minute: "in 20 min" was printing as 19 a second later
    if minutes < 60:
        text = f"{minutes} min"
    elif minutes < 48 * 60:
        h, m = divmod(minutes, 60)
        text = f"{h} h" + (f" {m} min" if m else "")
    else:
        text = f"{minutes // (24 * 60)} days"
    return f"in {text}" if future else f"{text} ago"


def _day_word(target: datetime, now: datetime) -> str:
    """The day in words. Given only "Mon 16 Nov ... in 3 days", free/gemini-3.8-flash
    told a user on a Friday that their weekday reminder started "tomorrow"."""
    diff = (target.date() - now.date()).days
    if diff == 0:
        return "today"
    if diff == 1:
        return "tomorrow"
    if diff == -1:
        return "yesterday"
    if 1 < diff < 7:
        return f"on {target.strftime('%A')}"
    return f"on {target.strftime('%A %d %B')}"


def _due_text(task: dict, now: datetime) -> str:
    if not task["due"]:
        return ""
    due = service.parse(task["due"])
    when = due.strftime("%a %d %b") if task["due_all_day"] else due.strftime("%a %d %b %H:%M")
    late = ", overdue" if tasks.overdue(task, now) else ""
    return f" · due {when} ({_day_word(due, now)}{late})"


def _task_line(task: dict, now: datetime, indent: str = "") -> str:
    box = "done" if task["done"] else "doing" if task.get("doing") else "open"
    done_n, total = task.get("subtasks") or (0, 0)
    extra = "".join([
        _due_text(task, now),
        f" · {task['priority']} priority" if task["priority"] != "normal" else "",
        f" · list {task['list']}" if task["list"] and not indent else "",
        f" · {done_n}/{total} subtasks done" if total else "",
    ])
    notes = f"\n{indent}    notes: {task['notes']}" if task.get("notes") else ""
    return f"{indent}- [{task['id']}] ({box}) {task['title']}{extra}{notes}"


def _task_tree(found: list[dict], now: datetime) -> list[str]:
    """Subtasks indented under their parent when both are listed; a subtask
    listed without its parent says whose it is."""
    found = tasks.with_subtask_counts(found)
    listed = {t["id"] for t in found}
    lines = []
    for t in found:
        if t["parent_id"] and t["parent_id"] in listed:
            continue
        line = _task_line(t, now)
        if t["parent_id"]:
            parent = tasks.get(t["parent_id"])
            line += f" · subtask of \"{parent['title']}\" [{t['parent_id']}]" if parent else ""
        lines.append(line)
        lines += [_task_line(c, now, "    ") for c in found if c["parent_id"] == t["id"]]
    return lines


def _reminder_line(reminder: dict, now: datetime) -> str:
    # The exact instant, not the minute-rounded `at`: "in 20 min" read 19.
    at = datetime.fromtimestamp(reminder["fire_at"] / 1000).astimezone()
    if reminder["status"] == "pending":
        first = "next goes off " if reminder["repeat"] else ""
        when = f"{first}{at.strftime('%A %d %b %Y %H:%M')} ({_day_word(at, now)}, {_relative(at, now)})"
    elif reminder["status"] == "done":
        when = "went off " + _relative(datetime.fromtimestamp(reminder["fired_at"] / 1000).astimezone(), now)
    else:
        when = "cancelled"
    extra = "".join([
        f" · repeats {reminder['repeat']}" if reminder["repeat"] else "",
        f" · about task \"{reminder['task_title']}\" [{reminder['task_id']}]" if reminder["task_id"] else "",
        " · not yet dismissed" if reminder["alert"] else "",
    ])
    return f"- [{reminder['id']}] {when} · {reminder['text']}{extra}"


def _now_line(now: datetime) -> str:
    z = now.strftime("%z")
    return f"Now: {now.strftime('%A %d %B %Y, %H:%M')} (UTC{z[:3]}:{z[3:]})"


def _plain(args: dict, ctx: ToolContext, *keys: str) -> dict:
    """`args` with Privacy Mirror placeholders in `keys` turned back into the
    real text. A cloud model only ever saw "call §FIRSTNAME_1§"; the reminder
    that goes off on this device should say "call Priya". Nothing here leaves
    the device, so there is no reason to store the placeholder."""
    if ctx.rehydrate is None:
        return args
    out = dict(args)
    for key in keys:
        if isinstance(out.get(key), str):
            out[key] = ctx.rehydrate(out[key])
    return out


def _error(exc: Exception, nothing: str) -> dict:
    return {"status": "error", "summary": str(exc), "output": f"{exc} {nothing}"}


# ── tasks ────────────────────────────────────────────────────────────────────
def _task_add(args: dict, ctx: ToolContext) -> dict:
    args = _plain(args, ctx, "title", "notes", "list")
    now = service.local_now()
    want_reminder = args.get("remind_at") not in (None, "") or args.get("remind_in_minutes") not in (None, "")
    try:
        task = tasks.create(str(args.get("title") or ""), due=args.get("due"), notes=args.get("notes"),
                            priority=args.get("priority"), list_name=args.get("list"),
                            parent_id=args.get("parent_id") or None, origin_turn_id=ctx.turn_id)
    except tasks.TaskError as exc:
        return _error(exc, "Nothing was added.")
    lines = ["Added subtask:" if task.get("parent_id") else "Added task:", _task_line(task, now)]
    if want_reminder:
        try:
            reminder = reminders.create(None, at=args.get("remind_at"), in_minutes=args.get("remind_in_minutes"),
                                        task_id=task["id"], origin_turn_id=ctx.turn_id, now=now)
        except reminders.ReminderError as exc:
            # The task was asked for together with its reminder; half of that
            # request is not what the person asked for.
            with db.tx() as c:
                c.execute("DELETE FROM tasks WHERE id=?", (task["id"],))
            return _error(exc, "Nothing was added.")
        lines += ["Reminder set:", _reminder_line(reminder, now)]
    # `reminder_set` lets the scheduler believe "I'll remind you" after this
    # call only when a reminder really was set by it.
    return {"status": "success", "summary": f"added task {task['title']}", "output": "\n".join(lines),
            "reminder_set": want_reminder}


register(ToolSpec(
    name="task_add", danger=LOW, persistent=True, handler=_task_add,
    description="Add a task: something the user has to get done, optionally due on a day or by a time. "
                "Not for things that take up a slot of time (use calendar_add) or a bare nudge at a moment "
                "(use reminder_add). Times without an offset are the user's local time.",
    parameters={
        "title": {"type": "string", "required": True},
        "due": {"type": "string", "required": False,
                "description": "A day like 2026-09-15, or a deadline like 2026-09-15T19:00."},
        "notes": {"type": "string", "required": False},
        "priority": {"type": "string", "required": False, "description": "low, normal (default) or high."},
        "list": {"type": "string", "required": False,
                 "description": "Which list it belongs to, e.g. College or Work. Default: Inbox."},
        "remind_at": {"type": "string", "required": False,
                      "description": "Also set a reminder about it at this local time (ISO)."},
        "remind_in_minutes": {"type": "number", "required": False,
                              "description": "Also set a reminder about it this many minutes from now."},
        "parent_id": {"type": "string", "required": False,
                      "description": "Make it a subtask (step) of this task; one level deep."},
    },
))


def _task_list(args: dict, ctx: ToolContext) -> dict:
    now = service.local_now()
    view = (args.get("view") or "open").strip().lower()
    try:
        found = tasks.query(view, list_name=args.get("list") or None, text=args.get("query") or None, now=now)
    except tasks.TaskError as exc:
        return _error(exc, "")
    lines = [_now_line(now), f"Tasks ({view}):"] + (_task_tree(found, now) or ["No tasks."])
    return {"status": "success", "summary": f"{len(found)} tasks", "output": "\n".join(lines)}


register(ToolSpec(
    name="task_list", danger=LOW, handler=_task_list,
    description="List the user's tasks. Also tells you the current date and time.",
    parameters={
        "view": {"type": "string", "required": False,
                 "description": "open (default), today (due today or overdue), upcoming (next 7 days), "
                                "overdue, done, or all."},
        "list": {"type": "string", "required": False, "description": "Only this list, e.g. College or Inbox."},
        "query": {"type": "string", "required": False, "description": "Only tasks whose text contains this."},
    },
))


def _task_update(args: dict, ctx: ToolContext) -> dict:
    args = _plain(args, ctx, "title", "notes", "list")
    try:
        task = tasks.update(str(args["task_id"]), title=args.get("title"), due=args.get("due"),
                            clear_due=bool(args.get("clear_due")), notes=args.get("notes"),
                            priority=args.get("priority"), list_name=args.get("list"))
        if args.get("doing") is not None:
            task = tasks.set_doing(task["id"], _flag(args["doing"]))
    except tasks.TaskError as exc:
        return _error(exc, "Nothing was changed.")
    return {"status": "success", "summary": f"updated task {task['title']}",
            "output": "Updated task:\n" + _task_line(task, service.local_now())}


register(ToolSpec(
    name="task_update", danger=LOW, persistent=True, handler=_task_update,
    description="Change a task — only the fields you pass change. To mark it done use task_complete.",
    parameters={
        "task_id": {"type": "string", "required": True, "description": "An id from task_list or task_add."},
        "title": {"type": "string", "required": False},
        "due": {"type": "string", "required": False, "description": "A new day or deadline (ISO)."},
        "clear_due": {"type": "boolean", "required": False, "description": "true to remove the due date."},
        "notes": {"type": "string", "required": False},
        "priority": {"type": "string", "required": False},
        "list": {"type": "string", "required": False},
        "doing": {"type": "boolean", "required": False,
                  "description": "true when the user has started it (the board's Doing column); false puts it back."},
    },
))


def _flag(value) -> bool:
    """A boolean the way models send one: true, "true", "false", 0."""
    if isinstance(value, str):
        return value.strip().lower() not in ("false", "0", "no", "")
    return bool(value)


def _task_complete(args: dict, ctx: ToolContext) -> dict:
    done = True if args.get("done") is None else _flag(args["done"])
    try:
        task = tasks.set_done(str(args["task_id"]), done)
    except tasks.TaskError as exc:
        return _error(exc, "Nothing was changed.")
    said = "Marked done" if done else "Reopened"
    # Only when there were some: "the reminder was cancelled" about a task that
    # never had one was repeated to the user by free/gemini-3.8-flash.
    n = task.get("reminders_cancelled") or 0
    subs = task.get("subtasks_finished") or 0
    note = "".join([
        f" Its {subs} open subtask{'s' if subs != 1 else ''} marked done too." if subs else "",
        f" {n} pending reminder{'s' if n != 1 else ''} cancelled." if n else "",
    ])
    return {"status": "success", "summary": f"{said.lower()} {task['title']}",
            "output": f"{said}:{note}\n" + _task_line(task, service.local_now())}


register(ToolSpec(
    name="task_complete", danger=LOW, persistent=True, handler=_task_complete,
    description="Mark a task done (or, with done=false, open again). Done tasks' reminders are cancelled.",
    parameters={
        "task_id": {"type": "string", "required": True},
        "done": {"type": "boolean", "required": False, "description": "Default true."},
    },
))


def _task_delete(args: dict, ctx: ToolContext) -> dict:
    try:
        task = tasks.delete(str(args["task_id"]))
    except tasks.TaskError as exc:
        return _error(exc, "Nothing was deleted.")
    subs = task.get("subtasks_deleted") or 0
    with_subs = f" with its {subs} subtask{'s' if subs != 1 else ''}" if subs else ""
    return {"status": "success", "summary": f"deleted task {task['title']}",
            "output": f"Deleted{with_subs} (it can be restored from the Tasks page):\n"
                      + _task_line(task, service.local_now())}


def _task_delete_prompt(args: dict) -> str:
    task = tasks.get(str(args.get("task_id")))
    if task is None:
        return f"Delete task {args.get('task_id')!r}? (It doesn't seem to exist.)"
    return f"Delete this task?\n\n{_task_line(task, service.local_now())[2:]}"


register(ToolSpec(
    name="task_delete", danger=MEDIUM, persistent=True, handler=_task_delete, prompt=_task_delete_prompt,
    description="Delete a task the user no longer wants (not one they finished — use task_complete). Asks first.",
    parameters={"task_id": {"type": "string", "required": True}},
))


# ── reminders ────────────────────────────────────────────────────────────────
def _reminder_add(args: dict, ctx: ToolContext) -> dict:
    args = _plain(args, ctx, "text")
    now = service.local_now()
    try:
        reminder = reminders.create(args.get("text"), at=args.get("at"), in_minutes=args.get("in_minutes"),
                                    repeat=args.get("repeat"), task_id=args.get("task_id") or None,
                                    origin_turn_id=ctx.turn_id, now=now)
    except reminders.ReminderError as exc:
        return _error(exc, "Nothing was set.")
    return {"status": "success", "summary": f"reminder set: {reminder['text']}",
            "output": "Reminder set:\n" + _reminder_line(reminder, now), "reminder_set": True}


register(ToolSpec(
    name="reminder_add", danger=LOW, persistent=True, handler=_reminder_add,
    description="Set a reminder: a notification that goes off at a moment ('remind me at 6 to call mum', "
                "'in 20 minutes', 'every weekday at 9'). Give `at` or `in_minutes`, not both. Times without an "
                "offset are the user's local time; a bare day means 09:00.",
    parameters={
        "text": {"type": "string", "required": True, "description": "What the reminder says."},
        "at": {"type": "string", "required": False,
               "description": "Local time, ISO like 2026-09-15T18:00. For a repeating reminder, the first time "
                              "it goes off (its time of day is the time it repeats at)."},
        "in_minutes": {"type": "number", "required": False, "description": "Minutes from now."},
        "repeat": {"type": "string", "required": False,
                   "description": "Exactly one word: daily, weekdays, weekly or monthly. Omit for once. "
                                  "'Every weekday at 9:30' is repeat=weekdays with at=<next weekday>T09:30."},
        "task_id": {"type": "string", "required": False,
                    "description": "The task it is about; it is cancelled when that task is done."},
    },
))


def _reminder_list(args: dict, ctx: ToolContext) -> dict:
    now = service.local_now()
    view = (args.get("view") or "pending").strip().lower()
    try:
        found = reminders.query(view)
    except reminders.ReminderError as exc:
        return _error(exc, "")
    lines = [_now_line(now), f"Reminders ({view}):"] + ([_reminder_line(r, now) for r in found] or ["None."])
    return {"status": "success", "summary": f"{len(found)} reminders", "output": "\n".join(lines)}


register(ToolSpec(
    name="reminder_list", danger=LOW, handler=_reminder_list,
    description="List reminders. Also tells you the current date and time.",
    parameters={
        "view": {"type": "string", "required": False,
                 "description": "pending (default: still to go off), alerts (went off, not dismissed), or all."},
    },
))


def _reminder_update(args: dict, ctx: ToolContext) -> dict:
    args = _plain(args, ctx, "text")
    try:
        reminder = reminders.update(str(args["reminder_id"]), text=args.get("text"), at=args.get("at"),
                                    in_minutes=args.get("in_minutes"), repeat=args.get("repeat"))
    except reminders.ReminderError as exc:
        return _error(exc, "Nothing was changed.")
    return {"status": "success", "summary": f"updated reminder {reminder['text']}",
            "output": "Updated reminder:\n" + _reminder_line(reminder, service.local_now()),
            "reminder_set": reminder["status"] == "pending"}


register(ToolSpec(
    name="reminder_update", danger=LOW, persistent=True, handler=_reminder_update,
    description="Change a reminder's text, time or repeat. A new time also sets it again if it already went off. "
                "repeat=none makes it go off once.",
    parameters={
        "reminder_id": {"type": "string", "required": True, "description": "An id from reminder_list."},
        "text": {"type": "string", "required": False},
        "at": {"type": "string", "required": False},
        "in_minutes": {"type": "number", "required": False},
        "repeat": {"type": "string", "required": False},
    },
))


def _reminder_cancel(args: dict, ctx: ToolContext) -> dict:
    try:
        reminder = reminders.cancel(str(args["reminder_id"]))
    except reminders.ReminderError as exc:
        return _error(exc, "Nothing was changed.")
    return {"status": "success", "summary": f"cancelled reminder {reminder['text']}",
            "output": "Cancelled (reminder_update with a new time sets it again):\n"
                      + _reminder_line(reminder, service.local_now())}


register(ToolSpec(
    name="reminder_cancel", danger=LOW, persistent=True, handler=_reminder_cancel,
    description="Cancel a reminder so it does not go off.",
    parameters={"reminder_id": {"type": "string", "required": True}},
))
