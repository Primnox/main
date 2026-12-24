"""What was done to the calendar or the to-do list, said to the person by Primnox itself.

The model says it as a rule. It doesn't always: on 2026-12-24 a real one answered "dinner with meera friday 8pm" with the
app's own note to it, three times of three ("Tool calendar_add completed successfully. Summary: … send the next"), and one
that ran into its provider's limit after the event was made left an error where the answer goes, with a Retry that would
have made the event twice. What a tool returns as `said` is shown then (kernel/scheduler.py)."""
from __future__ import annotations

from datetime import datetime, timedelta

from . import rules


def clock(at: datetime) -> str:
    return f"{at.hour % 12 or 12}:{at:%M} {'AM' if at.hour < 12 else 'PM'}"


def day(at: datetime) -> str:
    year = "" if abs((at.date() - datetime.now().date()).days) < 300 else f" {at.year}"
    return f"{at:%A} {at.day} {at:%B}{year}"


def _reminder(event: dict) -> str:
    before = event.get("remind_minutes")
    if before is None or event.get("ask"):
        return ""
    if event["all_day"]:
        days = before // 1440
        return " I'll remind you " + ("that morning." if not days else "the day before." if days == 1 else f"{days} days before.")
    if before == 0:
        return " I'll remind you then."
    n, what = (before // 1440, "day") if before % 1440 == 0 else (before // 60, "hour") if before % 60 == 0 else (before, "minute")
    return f" I'll remind you {n} {what}{'' if n == 1 else 's'} before."


def event(e: dict, verb: str, *, reminds: bool = True) -> str:
    """"Added to your calendar: Dinner with Meera, Friday 25 December, 8:00 PM, at Ritz. I'll remind you 1 hour before.\""""
    start, end = datetime.fromisoformat(e["start"]), datetime.fromisoformat(e["end"])
    when = day(start)
    if e["all_day"]:
        when += f" to {day(end)}" if end.date() != start.date() else ""
    else:
        when += f", {clock(start)}"
        # An hour is what it lasts when nobody said, so it isn't said back.
        if end - start != timedelta(hours=1) and not e.get("ask"):
            when += f" to {clock(end)}" + (f" on {day(end)}" if end.date() != start.date() else "")
    if e.get("repeat"):
        when += f", {rules.REPEATS[e['repeat']]}"
    where = f", at {e['location']}" if e.get("location") else ""
    return f"{verb}: {e['title']}, {when}{where}.{_reminder(e) if reminds else ''}"


def todos(changed: list[dict], added: set[int]) -> str:
    """"Added to your to-do list: Buy boxes; Return the keys, by Wednesday 30 December.\""""
    def one(t: dict) -> str:
        if t.get("due") is None or t["state"] != "open":
            return t["text"]
        at = rules.local(t["due"])
        return f"{t['text']}, by {day(at)}" + ("" if t["all_day"] else f", {clock(at)}")

    kinds = (("Added to your to-do list", [t for t in changed if t["id"] in added]),
             ("Changed on your to-do list", [t for t in changed if t["state"] == "open" and t["id"] not in added]),
             ("Done", [t for t in changed if t["state"] == "done"]),
             ("Taken off your to-do list", [t for t in changed if t["state"] == "dropped"]))
    return "\n\n".join(f"{verb}: {'; '.join(one(t) for t in some)}." for verb, some in kinds if some)
