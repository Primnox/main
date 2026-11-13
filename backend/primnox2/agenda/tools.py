"""Calendar tools: what is on, and putting something on.

One listing tool over both calendars rather than one per source. "Am I free
on Thursday" has one answer, and a model given two tools answers it from
whichever it called first. Google events come back marked read-only, so the
model knows it can move a Primnox event and has to ask the user to move a
Google one.
"""
from __future__ import annotations

from datetime import timedelta

from ..storage import db
from ..tools.registry import LOW, MEDIUM, ToolContext, ToolSpec, register
from . import reminders, service


def _fmt(event: dict) -> str:
    if event["all_day"]:
        start = service.parse(event["start"])
        end = service.parse(event["end"])
        span = start.strftime("%a %d %b") + ("" if end.date() == start.date() else " – " + end.strftime("%a %d %b"))
        when = f"{span}, all day"
    else:
        start, end = service.parse(event["start"]), service.parse(event["end"])
        same_day = start.date() == end.date()
        when = f"{start.strftime('%a %d %b %H:%M')}–{end.strftime('%H:%M') if same_day else end.strftime('%a %d %b %H:%M')}"
    source = "Primnox" if event["source"] == "local" else f"Google · {event.get('calendar')}, read-only"
    if event.get("remind_minutes_before") is not None:
        source += f", reminder {event['remind_minutes_before']} min before"
    extra = "".join(f"\n    {k}: {event[k]}" for k in ("location", "notes") if event.get(k))
    return f"- [{event['id']}] {when} · {event['title']} ({source}){extra}"


def _now_line() -> str:
    now = service.local_now()
    return f"Now: {now.strftime('%A %d %B %Y, %H:%M')} (UTC{now.strftime('%z')[:3]}:{now.strftime('%z')[3:]})"


def _events(args: dict, ctx: ToolContext) -> dict:
    try:
        start = service.parse(args.get("from"), field="from") or service.local_now().replace(hour=0, minute=0, second=0, microsecond=0)
        end = service.parse(args.get("to"), field="to") or start + timedelta(days=7)
    except service.EventError as exc:
        return {"status": "error", "summary": str(exc), "output": str(exc)}
    if end <= start:
        end = start + timedelta(days=1)
    result = service.combined(start, end, args.get("query") or None)
    lines = [_now_line(), f"Showing {start.strftime('%a %d %b')} to {end.strftime('%a %d %b %Y')}."]
    google = result["google"]
    if google.get("error"):
        lines.append(f"Google Calendar couldn't be read: {google['error']}")
    elif not google.get("connected"):
        lines.append("(Google Calendar isn't connected; only Primnox's own calendar is shown.)")
    events = result["events"]
    lines += [_fmt(e) for e in events] or ["No events."]
    return {"status": "success", "summary": f"{len(events)} events", "output": "\n".join(lines)}


register(ToolSpec(
    name="calendar_events", danger=LOW, handler=_events,
    description="List calendar events in a date range — Primnox's calendar, plus Google Calendar if connected. "
                "Also tells you today's date and time.",
    parameters={
        "from": {"type": "string", "required": False, "description": "ISO date or date-time; default today."},
        "to": {"type": "string", "required": False, "description": "ISO date or date-time; default a week after from."},
        "query": {"type": "string", "required": False, "description": "Only events whose text contains this."},
    },
))


def _remind(value):
    """remind_minutes_before as the model sends it: a number, "10", or none/-1 for no reminder."""
    if value in (None, "") or str(value).strip().lower() in ("none", "no", "-1", "off"):
        return None
    return value


def _add(args: dict, ctx: ToolContext) -> dict:
    try:
        event = service.create(
            str(args.get("title") or ""), args.get("start"), args.get("end"),
            all_day=bool(args.get("all_day")), location=args.get("location"), notes=args.get("notes"),
            origin_turn_id=ctx.turn_id,
        )
    except service.EventError as exc:
        return {"status": "error", "summary": str(exc), "output": f"{exc} Nothing was added."}
    want = _remind(args.get("remind_minutes_before"))
    if want is not None:
        try:
            reminders.set_for_event(event, want, origin_turn_id=ctx.turn_id)
        except reminders.ReminderError as exc:
            # Asked for together; half of it is not what was asked for.
            with db.tx() as c:
                c.execute("DELETE FROM calendar_events WHERE id=?", (event["id"],))
            return {"status": "error", "summary": str(exc), "output": f"{exc} Nothing was added."}
        event = service.get(event["id"]) or event
    return {"status": "success", "summary": f"added {event['title']}",
            "output": "Added to the Primnox calendar:\n" + _fmt(event), "reminder_set": want is not None}


register(ToolSpec(
    name="calendar_add", danger=LOW, persistent=True, handler=_add,
    description="Add an event to the Primnox calendar. Times without an offset are the user's local time.",
    parameters={
        "title": {"type": "string", "required": True},
        "start": {"type": "string", "required": True,
                  "description": "ISO date-time like 2026-09-15T15:00, or a date like 2026-09-15 for an all-day event."},
        "end": {"type": "string", "required": False,
                "description": "Default one hour after start. For all-day events, the last day."},
        "all_day": {"type": "boolean", "required": False},
        "location": {"type": "string", "required": False},
        "notes": {"type": "string", "required": False},
        "remind_minutes_before": {"type": "number", "required": False,
                                  "description": "Also remind the user this many minutes before it starts (0 = at the "
                                                 "start). An all-day event counts back from 09:00 that day."},
    },
))


def _read_only(event_id: str) -> dict | None:
    if str(event_id).startswith("google:"):
        return {"status": "error", "summary": "Google events are read-only here",
                "output": "That event is in Google Calendar, which Primnox can read but not change. Tell the user to "
                          "change it in Google Calendar."}
    return None


def _update(args: dict, ctx: ToolContext) -> dict:
    refused = _read_only(args["event_id"])
    if refused:
        return refused
    try:
        event = service.update(str(args["event_id"]), **{k: args.get(k) for k in
                                                         ("title", "start", "end", "all_day", "location", "notes")})
        if "remind_minutes_before" in args:
            reminders.set_for_event(event, _remind(args["remind_minutes_before"]), origin_turn_id=ctx.turn_id)
            event = service.get(event["id"]) or event
    except (service.EventError, reminders.ReminderError) as exc:
        return {"status": "error", "summary": str(exc), "output": f"{exc} Nothing more was changed."}
    return {"status": "success", "summary": f"updated {event['title']}", "output": "Updated:\n" + _fmt(event),
            "reminder_set": event.get("remind_minutes_before") is not None and "remind_minutes_before" in args}


register(ToolSpec(
    name="calendar_update", danger=LOW, persistent=True, handler=_update,
    description="Change a Primnox calendar event — only the fields you pass change. Moving the start keeps its length, "
                "and its reminder moves with it.",
    parameters={
        "event_id": {"type": "string", "required": True, "description": "An id from calendar_events."},
        "title": {"type": "string", "required": False},
        "start": {"type": "string", "required": False},
        "end": {"type": "string", "required": False},
        "all_day": {"type": "boolean", "required": False},
        "location": {"type": "string", "required": False},
        "notes": {"type": "string", "required": False},
        "remind_minutes_before": {"type": "number", "required": False,
                                  "description": "Set its reminder this many minutes before; -1 removes it."},
    },
))


def _delete(args: dict, ctx: ToolContext) -> dict:
    refused = _read_only(args["event_id"])
    if refused:
        return refused
    try:
        event = service.delete(str(args["event_id"]))
    except service.EventError as exc:
        return {"status": "error", "summary": str(exc), "output": str(exc)}
    return {"status": "success", "summary": f"deleted {event['title']}", "output": "Deleted:\n" + _fmt(event)}


def _delete_prompt(args: dict) -> str:
    event = service.get(str(args.get("event_id")))
    if event is None:
        return f"Delete calendar event {args.get('event_id')!r}? (It doesn't seem to exist.)"
    return f"Delete this event from the Primnox calendar?\n\n{_fmt(event)[2:]}"


register(ToolSpec(
    name="calendar_delete", danger=MEDIUM, persistent=True, handler=_delete, prompt=_delete_prompt,
    description="Delete a Primnox calendar event. Asks the user first.",
    parameters={"event_id": {"type": "string", "required": True, "description": "An id from calendar_events."}},
))
