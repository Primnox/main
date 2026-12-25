"""Calendar tools: what is on, and putting something on.

One listing tool over both calendars rather than one per source. "Am I free
on Thursday" has one answer, and a model given two tools answers it from
whichever it called first. Google events come back marked read-only, so the
model knows it can move a Primnox event and has to ask the user to move a
Google one.
"""
from __future__ import annotations

from datetime import timedelta

from ..tools.registry import LOW, MEDIUM, ToolContext, ToolSpec, register
from . import doing, plain, rules, service


def _fmt(event: dict, *, full: bool = False) -> str:
    if event["all_day"]:
        start = service.parse(event["start"])
        end = service.parse(event["end"])
        span = start.strftime("%a %d %b") + ("" if end.date() == start.date() else " – " + end.strftime("%a %d %b"))
        when = f"{span}, all day"
    else:
        start, end = service.parse(event["start"]), service.parse(event["end"])
        same_day = start.date() == end.date()
        when = f"{start.strftime('%a %d %b %H:%M')}–{end.strftime('%H:%M') if same_day else end.strftime('%a %d %b %H:%M')}"
    source = "Primnox" if event["source"] == "local" else (
        f"{'Google · ' if event['source'] == 'google' else ''}{event.get('calendar')}, read-only")
    extra = "".join(f"\n    {k}: {event[k]}" for k in ("location", "notes") if event.get(k))
    said = rules.describe(event, full=full) if event["source"] == "local" else ""
    also = (f"\n    {said}" if said else "") + (f"\n    Primnox does this then: {event['ask']}" if event.get("ask") else "")
    return f"- [{event['id']}] {when} · {event['title']} ({source}){also}{extra}"


def _now_line() -> str:
    now = service.local_now()
    return f"Now: {now.strftime('%A %d %B %Y, %H:%M')} (UTC{now.strftime('%z')[:3]}:{now.strftime('%z')[3:]})"


# A search with no dates looks this far back and ahead. Measured 2026-11-24
# (ST-027, RG-051): "submit stress-lab report" was added for 3 December, then
# calendar_events {"query": "submit stress-lab report"} searched the default
# week (24 Nov to 1 Dec), found 0 events, and "move the deadline" failed.
SEARCH_BACK_DAYS = 31
SEARCH_AHEAD_DAYS = 366


def _events(args: dict, ctx: ToolContext) -> dict:
    query = (args.get("query") or "").strip()
    searching = bool(query) and not args.get("from") and not args.get("to")
    try:
        today = service.local_now().replace(hour=0, minute=0, second=0, microsecond=0)
        start = (service.parse(args.get("from"), field="from")
                 or (today - timedelta(days=SEARCH_BACK_DAYS) if searching else today))
        last = service.read(args.get("to"), field="to")
        # A day with no time is that whole day: "from Friday to Sunday" left Sunday out, and somebody was told it was free.
        end = ((last[0] if last[2] else last[0] + timedelta(days=1)) if last
               else today + timedelta(days=SEARCH_AHEAD_DAYS) if searching else start + timedelta(days=7))
    except service.EventError as exc:
        return {"status": "error", "summary": str(exc), "output": str(exc)}
    if end <= start:
        end = start + timedelta(days=1)
    result = service.combined(start, end, query or None)
    lines = [_now_line(), f"Showing {start.strftime('%a %d %b')} to {end.strftime('%a %d %b %Y')}."]
    google = result["google"]
    if google.get("error"):
        lines.append(f"Google Calendar couldn't be read: {google['error']}")
    elif not google.get("connected"):
        if not result["links"]:
            lines.append("(No other calendar is connected; only Primnox's own is shown.)")
    lines += [f"{one['name']} may be out of date: {one['error']}" for one in result["links"] if one["error"]]
    events = result["events"]
    lines += [_fmt(e) for e in events] or ["No events."]
    due, late, undated = _to_do(start, end, today, query)
    lines += due
    summary = f"{len(events)} {'event' if len(events) == 1 else 'events'}"
    if due:
        summary += f", {len(due) - 1} to do"
    if late:
        lines += late
    if undated and not searching:
        lines.append(f"{undated} more on the to-do list {'has' if undated == 1 else 'have'} no date (todo lists them).")
    return {"status": "success", "summary": summary, "output": "\n".join(lines)}


def _to_do(start, end, today, query: str) -> "tuple[list[str], list[str], int]":
    """What is on the to-do list for those days, what is late, and how many have no date. "What do I have this week?" is
    one question: asked of a real model on 2026-12-24, it listed the events, said "that's all", and three things to do
    by the 30th were not in the answer."""
    from ..todos import service as todos

    lo, hi, day = (int(t.timestamp() * 1000) for t in (start, end, today))
    left = [t for t in todos.open_() if query.lower() in t["text"].lower()]
    due = [t for t in left if t["due"] is not None and max(lo, day) <= t["due"] < hi]
    late = [t for t in left if t["due"] is not None and t["due"] < day and lo <= day < hi]
    return (["To do by then (the to-do list; change these with todo):", *todos.lines(due).splitlines()] if due else [],
            ["Late, still to do:", *todos.lines(late).splitlines()] if late else [],
            sum(t["due"] is None for t in left))


register(ToolSpec(
    name="calendar_events", danger=LOW, handler=_events,
    description="What the user has on in a date range: events from Primnox's calendar and their others if connected, and what "
                "is due on their to-do list. Also tells you today's date and time.",
    parameters={
        "from": {"type": "string", "required": False, "description": "ISO date or date-time; default today."},
        "to": {"type": "string", "required": False, "description": "The last day, or a date-time; default a week after from."},
        "query": {"type": "string", "required": False,
                  "description": ("Only events whose text contains this. With no from/to, a query "
                                  "searches the past month and the coming year.")},
    },
))


RULE_ARGS = ("remind_minutes", "repeat", "repeat_until")
# What a reminder can't do is said with it: until 2026-12-23 there were none, and a reply implied there were.
REACH = ("\nThe reminder pops up on this computer while Primnox is open, also behind other windows. If Primnox is "
         "closed then, it shows when Primnox next opens. It doesn't reach a phone: say so only if they will be away "
         "from the computer or it is something they can't afford to miss.")



def _reach(event: dict) -> str:
    from ..settings import tunables

    if event["remind_minutes"] is None:
        return ""
    if not tunables.get("calendar.reminders"):
        return ("\nThe user has switched reminders off (Settings, General), so nothing will pop up. If they wanted a "
                "reminder, tell them that.")
    return REACH


RULE_PARAMETERS = {
    "remind_minutes": {"type": "integer", "required": False,
                       "description": ("How long before the start Primnox reminds the user. Default 10. Pass 0 for "
                                       "\"remind me at 6 to …\", more for what needs getting ready or travel (1440 is the "
                                       "day before), -1 for no reminder.")},
    "repeat": {"type": "string", "required": False,
               "description": ("How often it comes again: daily, weekdays, weekly, fortnightly, monthly, yearly, or never. "
                               "One event for each day of the week it is on.")},
    "repeat_until": {"type": "string", "required": False, "description": "The last day it repeats, if it ends."},
}


def _same(args: dict) -> "dict | None":
    """One of that name at that time that is there already: a reply that broke off after it was added is asked for again,
    and a model may send a call twice."""
    got = service.read(args.get("start"), field="start", hint=str(args.get("title") or ""))
    if got is None:
        return None
    title, day = " ".join(str(args.get("title") or "").split()).casefold(), got[0].replace(hour=0, minute=0)
    for e in service.combined(day, day + timedelta(days=1), None)["events"]:
        if e["source"] == "local" and e["title"].casefold() == title and (
                e["all_day"] if not got[2] else not e["all_day"] and service.parse(e["start"]) == got[0]):
            return e
    return None


def _add(args: dict, ctx: ToolContext) -> dict:
    try:
        there = _same(args)
        if there is not None:
            return {"status": "success", "summary": f"{there['title']} is there already", "said": plain.event(there, "Already on your calendar"),
                    "output": "That is on the calendar already, at that time, so nothing was added. To change it, use "
                              "calendar_update; if they do want two, give this one a name that tells them apart:\n"
                              + _fmt(there, full=True)}
        event = service.create(
            str(args.get("title") or ""), args.get("start"), args.get("end"),
            all_day=_yes(args.get("all_day")), location=args.get("location"), notes=args.get("notes"),
            origin_turn_id=ctx.turn_id, **{k: args.get(k) for k in RULE_ARGS},
        )
    except service.EventError as exc:
        return {"status": "error", "summary": str(exc), "output": f"{exc} Nothing was added."}
    past = ""
    if not event["all_day"] and service.parse(event["start"]) < service.local_now():
        # EV-030 (2026-11-24): "add 'team meeting' yesterday at 5pm" was booked
        # and confirmed like any other event. It is kept (logging something
        # that happened is legitimate) but the reply has to say it is past.
        past = ("\nThis start time is already in the past. Tell the user so, and ask whether they meant a "
                "future date or just want it logged.")
    return {"status": "success", "summary": f"added {event['title']}", "said": plain.event(event, "Added to your calendar"),
            "output": "Added to the Primnox calendar:\n" + _fmt(event, full=True) + past + _reach(event)}


register(ToolSpec(
    name="calendar_add", danger=LOW, persistent=True, handler=_add,
    description=("Add an event or a reminder to the Primnox calendar, once or repeating. Times without an offset are the "
                 "user's local time. Primnox reminds the user before it starts. When the user mentions something of their own "
                 "that is settled and has a day (a flight, an exam, an appointment), add it without being asked and say so in "
                 "a few words; not what is only an idea, a question or somebody else's. What they didn't say (which "
                 "eight o'clock, how long, how early to remind) you decide, from what it is; ask only when a wrong guess "
                 "would cost them something."),
    parameters={
        "title": {"type": "string", "required": True},
        "start": {"type": "string", "required": True,
                  "description": ("ISO date-time like 2026-09-15T15:00, or a date like 2026-09-15 for an all-day "
                                  "event. The user's own words also work ('friday 27 november 10am', "
                                  "'tomorrow 7am'), placeholders included, so pass them as written when unsure.")},
        "end": {"type": "string", "required": False,
                "description": "Default one hour after start. For all-day events, the last day."},
        "all_day": {"type": "boolean", "required": False},
        "location": {"type": "string", "required": False},
        "notes": {"type": "string", "required": False},
        **RULE_PARAMETERS,
    },
))


def _task_when(args: dict) -> "tuple[dict, str]":
    """The arguments of a scheduled task as service.create takes them, and its times in words."""
    prompt = str(args.get("prompt") or "").strip()
    if not prompt:
        raise service.EventError("Say what Primnox is to do then, in prompt.")
    said = str(args.get("start") or "").strip()
    got = service.read(said, field="start", hint=prompt)
    if got is None:
        raise service.EventError("Say when, in start.")
    start, _, timed = got
    if not timed:
        raise service.EventError("Say what time of day too, in start: 2026-09-15T08:00.")
    try:
        repeat = rules.clean_repeat(args.get("repeat"))
        doing.clean(prompt)
    except (rules.RuleError, doing.AskError) as exc:
        raise service.EventError(str(exc)) from None
    if not repeat and start < service.local_now():
        raise service.EventError("That time is already past.")
    until = service.parse(args.get("repeat_until"), field="repeat_until") if repeat else None
    words = start.strftime("%A %d %B at %H:%M") if not repeat else (
        f"{rules.REPEATS[repeat]} at {start.strftime('%H:%M')}, from {start.strftime('%A %d %B')}"
        + (f" until {until.strftime('%A %d %B')}" if until else ""))
    title = str(args.get("title") or "").strip() or " ".join(prompt.split())[:60]
    # A length of nothing would hide it in the day; a quarter of an hour is about what it takes.
    return {"title": title, "start": start.isoformat(), "end": (start + timedelta(minutes=15)).isoformat(), "ask": prompt,
            "repeat": repeat or "never", "repeat_until": args.get("repeat_until") if repeat else None}, words


def _task_check(args: dict, ctx: ToolContext) -> "str | None":
    from ..coding import sessions

    if sessions.folder_for(ctx.conversation_id) is not None:
        return "This is a Code session: use code_schedule here."
    try:
        _task_when(args)
    except service.EventError as exc:
        return f"{exc} Nothing was scheduled."
    return None


def _task(args: dict, ctx: ToolContext) -> dict:
    try:
        made, words = _task_when(args)
        event = service.create(made.pop("title"), made.pop("start"), made.pop("end"), ask_in=ctx.conversation_id,
                               origin_turn_id=ctx.turn_id, **made)
    except service.EventError as exc:
        return {"status": "error", "summary": str(exc), "output": f"{exc} Nothing was scheduled."}
    return {"status": "success", "summary": f"scheduled {event['title']}", "said": plain.event(event, "Scheduled"),
            "output": f"Scheduled, {words}:\n{_fmt(event)}\nIt runs in this chat while Primnox is open on this computer. If "
                      "Primnox is closed then, it runs once when it next opens. It is in the calendar, where the user can "
                      "change or stop it. Don't do the task now unless they asked for that too."}


def _task_prompt(args: dict) -> str:
    try:
        made, words = _task_when(args)
    except service.EventError as exc:
        return str(exc)
    return (f"Have Primnox do this by itself, {words}?\n\n“{made['ask']}”\n\nIt runs in this chat while Primnox is open, "
            "and uses your model each time. You can stop it in the calendar.")


register(ToolSpec(
    name="schedule_task", danger=MEDIUM, persistent=True, handler=_task, prompt=_task_prompt,
    # What it writes is sent later as the person's own words, so nothing but the person puts it there.
    always_ask=True, precheck=_task_check,
    description=("Have Primnox do something by itself later, once or again and again, and answer in this chat then: \"every "
                 "morning at 8 tell me the news\", \"on Friday check whether the tickets are out\". The user approves it "
                 "first. It is kept in the calendar: calendar_events lists it, calendar_update moves it, calendar_delete "
                 "stops it. For something the user does themselves, use calendar_add."),
    parameters={
        "prompt": {"type": "string", "required": True,
                   "description": ("What to do then, whole, as the user would ask it at that moment and without the timing: "
                                   "\"What is in the news this morning? Five lines, with links.\"")},
        "start": {"type": "string", "required": True, "description": "The first time, like calendar_add's start, with a time of day."},
        "title": {"type": "string", "required": False, "description": "Two or three words for the calendar, like \"Morning news\"."},
        "repeat": RULE_PARAMETERS["repeat"],
        "repeat_until": RULE_PARAMETERS["repeat_until"],
    },
))


def _yes(value) -> bool:
    """A model that writes its calls as text sends "false" as often as false, and the word is not nothing."""
    return value.strip().lower() in ("true", "yes", "1") if isinstance(value, str) else bool(value)


def _event_id(args: dict) -> str:
    """The id as calendar_events printed it, without what surrounds it there.
    Measured 2026-11-24 (RV-038): the listing shows "- [cal_…] Sat 28 Nov …"
    and the model passed "[cal_…", which matched nothing."""
    return str(args.get("event_id") or "").strip().strip("[]()<>'\"`,. ")


def _which(args: dict) -> "tuple[str, dict | None]":
    """The id of the event that is meant, or what to answer instead. By its name when it is not an id: one that fits is it,
    and with two the model is shown both and decides."""
    said = _event_id(args)
    refused = _read_only(said)
    if refused or service.get(said) is not None:
        return said, refused
    fit = service.called(str(args.get("event_id") or ""))
    if len(fit) == 1:
        return fit[0]["id"], None
    if fit:
        return said, {"status": "error", "summary": f"{len(fit)} events could be meant",
                      "output": "More than one fits. Decide which from what was said and pass its id, or ask the user:\n"
                                + "\n".join(_fmt(e) for e in fit[:10])}
    now = service.local_now()
    near = service.in_range(now - timedelta(days=1), now + timedelta(days=14))
    return said, {"status": "error", "summary": f"no event {said!r}",
                  "output": f"No Primnox calendar event is {said!r}, so nothing was changed. "
                            + ("What is there in the next two weeks:\n" + "\n".join(_fmt(e) for e in near[:15]) if near
                               else "Nothing is there in the next two weeks. calendar_events with a query looks further.")}


def _read_only(event_id: str) -> dict | None:
    if str(event_id).startswith("google:"):
        return {"status": "error", "summary": "Google events are read-only here",
                "output": "That event is in Google Calendar, which Primnox can read but not change. Tell the user to "
                          "change it in Google Calendar."}
    if str(event_id).startswith("link:"):
        return {"status": "error", "summary": "that calendar is read-only here",
                "output": "That event is in a calendar Primnox only reads. Tell the user to change it where they keep it."}
    return None


ALL = {"type": "boolean", "required": False, "description": "For one that repeats: every one of them, not only this one."}


def _update(args: dict, ctx: ToolContext) -> dict:
    event_id, refused = _which(args)
    if refused:
        return refused
    try:
        event = service.update(event_id, **{k: args.get(k) for k in ("title", "start", "end", "location", "notes", *RULE_ARGS)},
                               all_day=None if args.get("all_day") in (None, "") else _yes(args["all_day"]),
                               all=_yes(args.get("all")))
    except service.EventError as exc:
        return {"status": "error", "summary": str(exc), "output": f"{exc} Nothing was changed."}
    return {"status": "success", "summary": f"updated {event['title']}", "said": plain.event(event, "Changed in your calendar"),
            "output": "Updated:\n" + _fmt(event, full=True)}


register(ToolSpec(
    name="calendar_update", danger=LOW, persistent=True, handler=_update,
    description=("Change a Primnox calendar event — only the fields you pass change. Moving the start keeps its length. "
                 "One that repeats has an id for each day: only that day changes, unless you pass all."),
    parameters={
        "event_id": {"type": "string", "required": True, "description": "Its id, or its name, with the day if several have it."},
        "all": ALL,
        "title": {"type": "string", "required": False},
        # RG-051 (2026-11-24): "change the deadline to 5 december at 6pm" reached
        # the model with the date as a placeholder; with nothing here saying
        # that works, it asked "update it to 18:00 on the same day?" and moved nothing.
        "start": {"type": "string", "required": False,
                  "description": ("New start, like calendar_add's: ISO, or the user's own words "
                                  "('5 december 6pm'), placeholders included, passed as written. "
                                  "It is read on this computer, so a placeholder date works.")},
        "end": {"type": "string", "required": False},
        "all_day": {"type": "boolean", "required": False},
        "location": {"type": "string", "required": False},
        "notes": {"type": "string", "required": False},
        **RULE_PARAMETERS,
    },
))


def _delete(args: dict, ctx: ToolContext) -> dict:
    event_id, refused = _which(args)
    if refused:
        return refused
    try:
        event = service.delete(event_id, all=_yes(args.get("all")))
    except service.EventError as exc:
        return {"status": "error", "summary": str(exc), "output": str(exc)}
    return {"status": "success", "summary": f"deleted {event['title']}", "said": plain.event(event, "Taken off your calendar", reminds=False),
            "output": "Deleted:\n" + _fmt(event)}


def _delete_prompt(args: dict) -> str:
    event = service.get(_which(args)[0])
    if event is None:
        return f"Delete calendar event {args.get('event_id')!r}? (It doesn't seem to exist.)"
    which = "this event" if not event["repeat"] else "every one of these" if _yes(args.get("all")) or "@" not in event["id"] else "this one (the others stay)"
    return f"Delete {which} from the Primnox calendar?\n\n{_fmt(event)[2:]}"


register(ToolSpec(
    name="calendar_delete", danger=MEDIUM, persistent=True, handler=_delete, prompt=_delete_prompt,
    description="Delete a Primnox calendar event. Asks the user first. Of one that repeats, only the day its id names, unless you pass all.",
    parameters={"event_id": {"type": "string", "required": True, "description": "Its id, or its name, with the day if several have it."}, "all": ALL},
))
