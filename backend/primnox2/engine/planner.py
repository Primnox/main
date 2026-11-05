"""Planning and organising — a day laid out in time blocks, and a goal broken
into steps.

The day planner is a small greedy scheduler: fixed events are walls, tasks
are packed between them in priority order, with breaks and lunch. Energy
matters: a tired user starts with a quick win instead of the hardest thing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from .memory import PRIORITIES, parse_ts
from .text import keyset, normalize

DEFAULT_BLOCK_MIN = 45
BREAK_MIN = 10
DAY_END_HOUR = 22
LUNCH = (13, 0, 45)          # hour, minute, length


@dataclass
class Block:
    start: datetime
    end: datetime
    title: str
    kind: str                # task | event | break | lunch


_EVENT_LINE = re.compile(r"(\d{2}:\d{2})[–-](\d{2}:\d{2})\s*·\s*(.+?)(?:\s*\((?:Primnox|Google)[^)]*\))?$")


def parse_calendar_output(output: str, now: datetime) -> list[tuple[datetime, datetime, str]]:
    """Today's timed events out of the calendar tool's listing."""
    events = []
    today = now.strftime("%d %b")
    for line in (output or "").splitlines():
        if "all day" in line or (today not in line and re.search(r"\b\d{2} [A-Z][a-z]{2}\b", line)):
            continue
        m = _EVENT_LINE.search(line.strip())
        if not m:
            continue
        sh, sm = map(int, m.group(1).split(":"))
        eh, em = map(int, m.group(2).split(":"))
        start = now.replace(hour=sh, minute=sm, second=0, microsecond=0)
        end = now.replace(hour=eh, minute=em, second=0, microsecond=0)
        if end > start:
            events.append((start, end, m.group(3).strip()))
    return sorted(events)


FIXED_BLOCK_MIN = 15


def split_fixed(tasks: list[dict], now: datetime) -> tuple[list[tuple[datetime, datetime, str]], list[dict], list[dict]]:
    """(fixed-time items today as events, flexible tasks, overdue fixed items).

    A reminder at 10:26 happens at 10:26 — it is a wall in the day, not a
    block to be moved wherever there is room.
    """
    fixed, flexible, overdue = [], [], []
    for t in tasks:
        due = parse_ts(t.get("due"))
        if t.get("fixed") and due:
            if due < now:
                overdue.append(t)
            elif due.date() == now.date():
                fixed.append((due, due + timedelta(minutes=t.get("minutes") or FIXED_BLOCK_MIN), t["text"]))
            continue
        flexible.append(t)
    return fixed, flexible, overdue


def _task_order(tasks: list[dict], now: datetime, tired: bool) -> list[dict]:
    def due_rank(t):
        due = parse_ts(t.get("due"))
        if not due:
            return 2
        return 0 if due.date() <= now.date() else 1

    ranked = sorted(tasks, key=lambda t: (PRIORITIES.index(t.get("priority", "normal"))
                                          if t.get("priority") in PRIORITIES else 2,
                                          due_rank(t), t.get("created", "")))
    if tired and len(ranked) > 1:
        quick = min(ranked, key=lambda t: t.get("minutes") or DEFAULT_BLOCK_MIN)
        ranked.remove(quick)
        ranked.insert(0, quick)
    return ranked


def plan_day(tasks: list[dict], events: list[tuple[datetime, datetime, str]], now: datetime,
             *, tired: bool = False, fixed: list[tuple[datetime, datetime, str]] = ()) -> tuple[list[Block], list[dict]]:
    """Returns (schedule, tasks that did not fit)."""
    cursor = now.replace(second=0, microsecond=0)
    # Start on the next quarter hour, so the plan reads like a plan.
    cursor += timedelta(minutes=(15 - cursor.minute % 15) % 15)
    end_of_day = now.replace(hour=DAY_END_HOUR, minute=0, second=0, microsecond=0)
    walls = [Block(s, e, t, "event") for s, e, t in sorted(events) if e > cursor]
    walls += [Block(s, e, t, "fixed") for s, e, t in sorted(fixed) if e > cursor]
    lunch_start = now.replace(hour=LUNCH[0], minute=LUNCH[1], second=0, microsecond=0)
    if cursor < lunch_start and not any(w.start < lunch_start + timedelta(minutes=LUNCH[2])
                                        and w.end > lunch_start for w in walls):
        walls.append(Block(lunch_start, lunch_start + timedelta(minutes=LUNCH[2]), "Lunch", "lunch"))
    walls.sort(key=lambda b: b.start)

    schedule: list[Block] = []
    leftover: list[dict] = []
    for task in _task_order(tasks, now, tired):
        length = timedelta(minutes=task.get("minutes") or DEFAULT_BLOCK_MIN)
        placed = False
        while cursor + length <= end_of_day:
            clash = next((w for w in walls if w.start < cursor + length and w.end > cursor), None)
            if clash is None:
                schedule.append(Block(cursor, cursor + length, task["text"], "task"))
                cursor += length
                schedule.append(Block(cursor, cursor + timedelta(minutes=BREAK_MIN), "Break", "break"))
                cursor += timedelta(minutes=BREAK_MIN)
                placed = True
                break
            cursor = max(cursor, clash.end)
        if not placed:
            leftover.append(task)
    if schedule and schedule[-1].kind == "break":
        schedule.pop()
    last = schedule[-1].end if schedule else cursor
    full = schedule + [w for w in walls if w.start < max(last, cursor) or w.kind in ("event", "fixed")]
    full.sort(key=lambda b: b.start)
    return full, leftover


def render_schedule(blocks: list[Block]) -> str:
    icons = {"task": "▸", "event": "◆", "fixed": "⏰", "break": "·", "lunch": "·"}
    lines = []
    for b in blocks:
        label = b.title if b.kind != "event" else f"{b.title} (calendar)"
        lines.append(f"{icons[b.kind]} {b.start:%H:%M}–{b.end:%H:%M}  {label}")
    return "\n".join(lines)


# ── goals ────────────────────────────────────────────────────────────────
_TEMPLATES: list[tuple[str, tuple[str, ...], list[str]]] = [
    ("study", ("exam", "exams", "test", "midterm", "finals", "quiz", "revise", "revision", "study"), [
        "List every topic that can come up — all of them, on one page.",
        "Mark each one green / amber / red for how well you know it.",
        "Spend most of your time on red and amber; green only gets a quick review.",
        "Study in 45-minute blocks with 10-minute breaks — active recall, not re-reading.",
        "Do at least two past papers under timed conditions before the day.",
        "The night before: light review only, and a full night's sleep.",
    ]),
    ("trip", ("trip", "travel", "vacation", "holiday", "visit", "journey", "tour"), [
        "Lock the dates and a total budget first — everything else depends on them.",
        "Book transport, then a place to stay close to what you want to see.",
        "Pick three must-dos; leave the rest of the time loose.",
        "Sort documents: ID, tickets, bookings, and offline copies on your phone.",
        "Make a packing list two days before, pack the night before.",
    ]),
    ("fitness", ("fit", "fitness", "gym", "workout", "lose weight", "weight", "muscle", "run",
                 "marathon", "5k", "exercise", "strength"), [
        "Pick one measurable target and a date — '5k under 30 minutes by March'.",
        "Start with three sessions a week; consistency beats intensity early on.",
        "Write the sessions into your calendar like meetings.",
        "Track every session — a tick on a list is enough.",
        "Sleep and protein do half the work; don't skip them.",
        "Re-check the target after four weeks and adjust.",
    ]),
    ("build", ("build", "launch", "app", "startup", "website", "product", "ship", "project",
               "saas", "side project", "mvp"), [
        "Write what it does in one sentence. If you can't, that's step one.",
        "List the three features it can't live without; cut everything else for now.",
        "Build the ugliest version that actually works, end to end.",
        "Put it in front of three real people and watch them use it.",
        "Fix the thing they all tripped on, then ship again.",
        "Set a launch date and tell someone — public deadlines get met.",
    ]),
    ("job", ("job", "internship", "interview", "career", "hired", "resume", "cv", "apply"), [
        "Pick the roles you actually want — a short list beats spraying applications.",
        "Tailor your CV to each one: mirror their words, lead with results.",
        "Prepare five stories (a win, a failure, a conflict, leadership, a hard problem).",
        "Practise out loud — once with a friend, once recorded.",
        "Research the company and bring two real questions.",
        "Follow up within 24 hours with a short thank-you.",
    ]),
    ("learn", ("learn", "learning", "get better", "master", "improve", "skill", "language",
               "guitar", "piano", "code", "coding", "drawing", "cooking"), [
        "Define what 'good enough' looks like in 30 days — something you could show someone.",
        "Pick ONE resource (a course, a book, a teacher) and ignore the other ten.",
        "Practise daily in short sessions — 25 minutes a day beats 3 hours on Sunday.",
        "Week 1 fundamentals · week 2 a tiny project · week 3 a harder one · week 4 show it off.",
        "Keep a streak: one tick per day you practised.",
        "When you get stuck, get feedback from someone better than you — fast.",
    ]),
    ("event", ("party", "birthday", "wedding", "event", "celebration", "dinner", "hangout"), [
        "Set the date, the place and a rough headcount.",
        "Send invites with a reply-by date.",
        "Sort food and drinks — order or assign, not both.",
        "Plan one thing that makes it memorable (a game, a playlist, a theme).",
        "Day before: confirm everything, charge everything.",
    ]),
    ("move", ("move", "moving", "relocate", "new flat", "new apartment", "new house"), [
        "Set the move date and a budget.",
        "Declutter first — every box you don't pack is a box you don't carry.",
        "Book movers or a van two weeks out.",
        "Pack one room at a time and label boxes by room.",
        "Update your address, utilities and subscriptions.",
        "Keep a first-night box: charger, toiletries, a change of clothes, snacks.",
    ]),
]
_GENERIC = [
    "Write down what 'done' looks like, in one sentence.",
    "Break it into three milestones you could each finish in a week.",
    "Pick the very first action — something you can do in 25 minutes.",
    "Put that first action in your calendar today.",
    "Review progress at the end of each week and adjust the next milestone.",
]
_GOAL_LEAD = re.compile(r"^(?:help me |can you |please |i want to |i need to |how do i |how can i |"
                        r"how should i |make (?:me )?a plan (?:for|to) |plan (?:for )?|"
                        r"give me a (?:plan|roadmap) (?:for|to) |get ready for |prepare for |"
                        r"start |begin |get started (?:with|on) )+")


def goal_subject(text: str) -> str:
    s = normalize(text).rstrip("?.! ")
    s = _GOAL_LEAD.sub("", s)
    s = re.sub(r"^(?:a |an |the |my |to )", "", s)
    return s.strip() or "this"


def plan_goal(text: str) -> tuple[str, list[str]]:
    """(kind, steps) for a goal stated in plain words."""
    t = normalize(text)
    keys = keyset(t)
    best, best_hits = "generic", 0
    for kind, words, _ in _TEMPLATES:
        hits = sum(1 for w in words if (" " in w and w in t) or w in keys or w in t.split())
        if hits > best_hits:
            best, best_hits = kind, hits
    steps = next((s for k, _, s in _TEMPLATES if k == best), _GENERIC)
    return best, list(steps)
