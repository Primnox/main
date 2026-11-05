"""PrimnoxCore — the orchestrator.

One turn:  understand → recall context → learn → decide → act → reply.

    understand   nlu.parse: intent, entities, emotion
    context      context.from_history: what the last turns imply
    learn        extract.extract → memory (silently — it never announces it)
    decide       one handler per intent, chosen by score, overridden by a
                 pending follow-up question when the message answers it
    act          an Action for the host to run (calendar, web, memory) when
                 the host has that tool; otherwise done locally
    reply        persona-voiced text, adapted to mood and stated preferences,
                 with at most one proactive nudge

No model, no weights, no network: every step is a rule in this package.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, Iterable

from . import context as ctxmod
from . import creative, nlu, persona, planner, reasoning
from .extract import EXPLICIT, Learned, extract, is_instruction
from .lexicon import GENERIC_ACTIVITIES, INTERESTS
from .memory import MemoryStore, parse_ts
from .text import clean_phrase, content_words, flip_person, keyset, normalize
from .timeparse import describe, parse_when, strip_when

ENGINE_NAME = "primnox-core"

# Similarity floors for associative recall (assoc.py). Asking about yourself
# can take a looser match than an aside in conversation, where a wrong
# "that ties in with…" is worse than saying nothing.
RECALL_MIN = 0.25
RELATED_MIN = 0.42
_CONTINUE_WORDS = frozenset("""continue resume carry pick back where left off last time were was
working doing thing stuff project from before yesterday get got start started let us lets""".split())


@dataclass
class Action:
    """A tool the host should run before the engine finishes its reply."""
    name: str
    args: dict


@dataclass
class ToolResult:
    name: str
    ok: bool
    output: str = ""
    summary: str = ""


@dataclass
class Reply:
    text: str
    intent: str
    action: Action | None = None
    trace: list[str] = field(default_factory=list)
    learned: list[str] = field(default_factory=list)


@dataclass
class _Turn:
    message: str
    p: nlu.Parse
    ctx: ctxmod.Context
    now: datetime
    seed: int
    tools: frozenset[str]
    done_tools: dict[str, ToolResult]
    learned: list[Learned]
    trace: list[str]

    def can(self, tool: str) -> bool:
        return tool in self.tools and tool not in self.done_tools


Out = tuple[str, "Action | None"]

_OPINION_STRIP = re.compile(r"\b(?:what do you think(?: about| of)?|your (?:honest )?(?:opinion|take|thoughts|view)"
                            r"(?: on| about)?|do you think|honestly|thoughts|is it (?:a )?(?:good|bad|smart|dumb)"
                            r" idea(?: to)?|would you)\b")
_REMIND_STRIP = re.compile(r"^(?:hey |please |can you |could you )*(?:remind me|set (?:a |an )?(?:reminder|alarm|timer)"
                           r"|do not let me forget|ping me)(?: to| about| that| for)?\s*")
_TASK_STRIP = re.compile(r"^(?:please )?(?:add|put|create|make|new) (?:a |an )?(?:task|todo|to-do|to do)"
                         r"(?: to| for| that)?[:\s]*|^(?:todo|to do|task)\s*[:\-]\s*|\s+to my (?:list|tasks|todo|"
                         r"to do list)\b|^(?:please )?(?:add|put) (?=.+\bto my (?:list|tasks|todo|to do list)\b)")
_DONE_STRIP = re.compile(r"^(?:mark |i (?:finished|completed|did) |done\s*[:\-]\s*|finished\s*[:\-]\s*|"
                         r"cross off |tick off )|\s+(?:as )?(?:done|complete|finished)$|\bthe task\b|\bmy task\b")
_FORGET_STRIP = re.compile(r"^(?:please )?(?:forget|delete|remove|erase)(?: that| about| what i said about)?\s*")
_URGENT = re.compile(r"\b(?:urgent|asap|important|high priority|critical)\b")
_SEARCH_STRIP = re.compile(r"^(?:search(?: the web| online)?(?: for)?|google|look up|lookup|find)\s+|"
                           r"\b(?:look it up|search online)\b")
_SNIPPET = re.compile(r"^\s*\d+\.\s+(.+)\n\s+(\S+)\n\s+(.*)$", re.M)


class PrimnoxCore:
    """The engine. Thread-safe enough for one store: callers serialise turns."""

    def __init__(self, memory: MemoryStore | None = None, *,
                 clock: Callable[[], datetime] = datetime.now,
                 tools: Iterable[str] = ()) -> None:
        self.memory = memory or MemoryStore()
        self.clock = clock
        self.tools = frozenset(tools)

    # ── public ───────────────────────────────────────────────────────────
    def respond(self, message: str, history: Iterable[tuple[str, str]] = (), *,
                tool_results: Iterable[ToolResult] = (), tools: Iterable[str] | None = None,
                learn: bool = True) -> Reply:
        now = self.clock()
        history = list(history)
        ctx = ctxmod.from_history(history, now)
        p = nlu.parse(message, now)
        if p.fixes:
            # Everything downstream — facts, reminders, task text — works from
            # what was meant, so a typo never ends up saved as "remnd you to…".
            message = p.raw
        done = {r.name: r for r in tool_results}
        t = _Turn(message=message, p=p, ctx=ctx, now=now,
                  seed=persona.seed_for(message, ctx.turn_index, self.memory.turns),
                  tools=frozenset(tools) if tools is not None else self.tools,
                  done_tools=done, learned=[], trace=[])
        t.trace.append(f"intent: {p.intent} ({p.score:.2f})"
                       + (f", also {', '.join(f'{i} {s:.2f}' for i, s in p.alternatives)}" if p.alternatives else ""))
        if p.affect.primary:
            t.trace.append(f"emotion: {p.affect.primary} {p.affect.intensity:.1f} (valence {p.affect.valence:+.1f})")
        if ctx.awaiting:
            t.trace.append(f"context: answering my question about {ctx.awaiting}")
        if p.fixes:
            t.trace.append("spelling: " + ", ".join(f"{a} → {b}" for a, b in p.fixes))
        if p.source != "rules":
            top = p.network[0] if p.network else None
            t.trace.append(f"read by: {p.source}" + (f" — nearest prototype “{top[2]}” ({top[1]:.2f})" if top else ""))

        if learn and not done:
            t.learned = self._learn(t)
            if p.affect.primary and p.affect.intensity >= 0.9:
                self.memory.log_mood(p.affect.primary, p.affect.intensity, now=now)
        elif done:
            # The second pass of a tool turn: the facts were filed on the first
            # pass, but the reply still has to know what they were.
            t.learned = extract(message)

        intent = self._route(t)
        t.trace.append(f"handler: {intent}")
        if done:
            text, action = self._after_tool(t, intent)
        else:
            handler = getattr(self, f"_h_{intent}", self._h_chat)
            text, action = handler(t)
        if action is not None and action.name in done:
            action = None                       # never loop on a tool already run this turn
        if action is None:
            text = self._finish(t, intent, text)
            if learn:
                self.memory.log_episode(now=now, intent=intent, topic=" ".join(p.words[:6]), text=message)
        if learn:
            self.memory.save()
        return Reply(text=text, intent=intent, action=action, trace=t.trace,
                     learned=[f"{l.relation} {l.key + ' ' if l.key else ''}{l.value}".strip() for l in t.learned])

    # ── learning ─────────────────────────────────────────────────────────
    def _learn(self, t: _Turn) -> list[Learned]:
        mem, now = self.memory, t.now
        if t.p.intent in ("recall", "forget", "knowledge", "search", "opinion", "decide") and t.p.is_question:
            return []
        new: list[Learned] = []
        for l in extract(t.message):
            changed = True
            if l.kind == "profile":
                changed = mem.set_profile(l.relation, l.value)
            elif l.kind in ("fact", "goal", "note"):
                _, changed = mem.add_fact(l.relation, l.value, key=l.key, text=t.message,
                                          now=now, explicit=l.explicit)
            elif l.kind == "project":
                existed = mem.find_project(l.value) is not None
                mem.touch_project(l.value, now=now, description=t.message)
                changed = not existed
            elif l.kind == "progress":
                project = self._project_mentioned(t.message) or (mem.active_projects() or [None])[0]
                if project:
                    mem.touch_project(project["name"], now=now, note=l.value,
                                      status="stuck" if l.relation == "stuck" else "active")
                else:
                    changed = False
            elif l.kind == "style":
                changed = mem.set_profile(l.relation, l.value)
            if changed:
                new.append(l)
                t.trace.append(f"learned: {l.relation} {l.key + ' = ' if l.key else ''}{l.value}")
        return new

    def _project_mentioned(self, text: str) -> dict | None:
        keys = keyset(text)
        for proj in self.memory.active_projects():
            if keyset(proj["name"]) and keyset(proj["name"]) <= keys:
                return proj
        return None

    # ── routing ──────────────────────────────────────────────────────────
    def _route(self, t: _Turn) -> str:
        p, ctx = t.p, t.ctx
        slot = ctx.awaiting
        if slot and slot.startswith("confirm_"):
            if p.intent == "affirm":
                return f"slot_{slot}"
            if p.intent == "deny":
                return "slot_declined"
        elif slot == "reminder_time":
            if p.when and p.intent in ("chat", "reminder", "knowledge"):
                return "slot_reminder_time"
        elif slot in ("next_step", "project") and t.learned:
            pass                # "I finished X", "I'm allergic to Y": news, not the answer
        elif slot:
            # An open question is answered by a plain statement — not by
            # "thanks", not by a new request. Stress is allowed through for the
            # task list, because "I've got X and Y and I'm stressed" is an answer.
            if p.intent == "chat" or (slot == "tasks" and p.intent == "mood") \
                    or (slot == "name" and p.intent == "greet" and len(p.words) == 1):
                return f"slot_{slot}"
        if p.intent == "bored" and ctx.prev and ctx.prev.affect.negative \
                and re.match(r"^what (?:should|can|could) i do\W*$", p.text):
            return "advice"
        if p.intent == "chat" and not t.learned and p.is_question:
            return "knowledge"
        return p.intent

    # ── finishing touches ────────────────────────────────────────────────
    def _finish(self, t: _Turn, intent: str, text: str) -> str:
        if t.ctx.last_assistant and any(r.split("{")[0][:24] in t.ctx.last_assistant
                                        for r in persona.ROASTS) and intent not in ("insult",):
            text = persona.APOLOGY_AFTER_ROAST + text
        if intent in ("greet", "how_are_you", "plan_day", "continue", "farewell", "slot_name"):
            nudge = self._nudge(t, intent)
            if nudge:
                text = f"{text}\n\n{nudge}"
        if self.memory.profile.get("length") == "short":
            text = _shorten(text)
        return text

    def _nudge(self, t: _Turn, intent: str) -> str | None:
        now, mem = t.now, self.memory
        overdue, soon = [], []
        for task in mem.open_tasks():
            due = parse_ts(task.get("due"))
            if not due:
                continue
            if due < now - timedelta(minutes=5):
                overdue.append((due, task))
            elif due <= now + timedelta(hours=3):
                soon.append((due, task))
        if overdue:
            due, task = min(overdue, key=lambda x: x[0])
            return f"Heads up: **{task['text']}** was due {describe(due, now).replace('today at', 'at')}. Still on?"
        if soon and intent != "plan_day":
            due, task = min(soon, key=lambda x: x[0])
            return f"Coming up: **{task['text']}** {describe(due, now)}."
        if intent in ("greet", "how_are_you"):
            rough = [m for m in mem.recent_moods(now) if m["emotion"] in
                     ("sadness", "stress", "anxiety", "tired", "loneliness")]
            if len(rough) >= 3:
                return "You've had a few rough moments lately — want me to keep today light?"
        if intent in ("greet", "continue", "how_are_you"):
            for proj in mem.active_projects():
                touched = parse_ts(proj["last_touched"])
                if touched and (now - touched).days >= 3:
                    return f"Haven't heard about **{proj['name']}** in {(now - touched).days} days — still on it?"
        return None

    # ── tool continuations ───────────────────────────────────────────────
    def _after_tool(self, t: _Turn, intent: str) -> Out:
        if "calendar_events" in t.done_tools:
            r = t.done_tools["calendar_events"]
            events = planner.parse_calendar_output(r.output, t.now) if r.ok else []
            note = "" if r.ok else f"(I couldn't read your calendar — {r.summary or 'unknown error'} — so this ignores it.)"
            if intent == "calendar_list":
                return self._calendar_listing(t, events, note), None
            return self._day_plan(t, events, note), None
        if "calendar_add" in t.done_tools:
            r = t.done_tools["calendar_add"]
            what, when = self._reminder_parts(t)
            if r.ok:
                return f"Done — **{what}**, {describe(when, t.now)}. It's on your calendar and your task list.", None
            return (f"Couldn't put it on the calendar ({r.summary or 'error'}), but it's saved on your task list: "
                    f"**{what}**, {describe(when, t.now)}."), None
        if "web_search" in t.done_tools:
            return self._search_summary(t, t.done_tools["web_search"]), None
        if "remember" in t.done_tools:
            text, _ = self._h_remember(t)
            return text, None
        r = next(iter(t.done_tools.values()))
        return (f"Done: {r.summary}." if r.ok else f"That didn't work: {r.summary}."), None

    # ── handlers: social ─────────────────────────────────────────────────
    def _h_greet(self, t: _Turn) -> Out:
        name = self.memory.name
        text = persona.greeting(name, t.now, t.seed)
        if not name and self.memory.turns < 3:
            return (f"{text} I'm Primnox — I live on your device and I remember things. "
                    f"{ctxmod.MARKERS['name']}"), None
        if t.p.affect.negative:
            return f"{text} {persona.pick(persona.EMPATHY[t.p.affect.primary], t.seed)}", None
        return text, None

    def _h_how_are_you(self, t: _Turn) -> Out:
        return persona.pick([
            "Running great — zero cloud, zero lag, full memory. How about you?",
            "Honestly? Thriving. I don't sleep, so I'm always caught up. You?",
            "Good! Nothing's on fire on my side. What's going on with you?",
        ], t.seed), None

    def _h_thanks(self, t: _Turn) -> Out:
        return persona.pick(["Anytime.", "Got you.", "Happy to help — that's literally my whole thing.",
                             "Any time. What's next?"], t.seed), None

    def _h_apology(self, t: _Turn) -> Out:
        return persona.pick(["All good, no stress.", "Don't worry about it.",
                             "We're good. What do you need?"], t.seed), None

    def _h_farewell(self, t: _Turn) -> Out:
        name = f" {self.memory.name}" if self.memory.name else ""
        pod = persona.part_of_day(t.now)
        bye = "Night" if pod == "night" else "Later"
        return persona.pick([f"{bye}{name}! I'll remember where we got to.", f"Catch you later{name}.",
                             f"{bye}{name} — go do something good."], t.seed), None

    def _h_insult(self, t: _Turn) -> Out:
        if self.memory.profile.get("humour") == "off":
            return "Noted. Let's keep going — what do you need?", None
        when = "at " + t.now.strftime("%H:%M") if t.now.hour >= 23 or t.now.hour < 5 else "on a weekday"
        return persona.pick(persona.ROASTS, t.seed).format(when=when) + " Anyway — what's actually going on?", None

    def _h_compliment(self, t: _Turn) -> Out:
        return persona.pick(["Stop, I'll overclock.", "Appreciate it. You're not so bad yourself.",
                             "Thanks! I'm putting that in long-term memory."], t.seed), None

    def _h_identity(self, t: _Turn) -> Out:
        return persona.IDENTITY, None

    def _h_capabilities(self, t: _Turn) -> Out:
        return persona.CAPABILITIES, None

    def _h_affirm(self, t: _Turn) -> Out:
        return persona.pick(["Cool.", "👍", "Nice. What next?"], t.seed), None

    def _h_deny(self, t: _Turn) -> Out:
        return persona.pick(["No worries.", "All good.", "Fair enough."], t.seed), None

    # ── handlers: utility ────────────────────────────────────────────────
    def _h_time(self, t: _Turn) -> Out:
        return f"It's **{t.now:%H:%M}** on {t.now:%A}, {t.now.day} {t.now:%B %Y}.", None

    def _h_math(self, t: _Turn) -> Out:
        expr = reasoning.extract_expression(t.message)
        if not expr:
            return "Give me the numbers and the operation and I'll crunch it.", None
        try:
            value = reasoning.safe_eval(expr)
        except reasoning.MathError as exc:
            return f"Can't do that one: {exc}.", None
        asked = re.sub(r"^(?:what is|what are|how much is|calculate|compute|evaluate|solve)\s+", "",
                       normalize(t.message)).strip(" ?=.")
        shown = asked if len(asked) <= 48 else re.sub(r"\s+", " ", expr).replace("**", "^").replace("*", "×")
        return f"{shown} = **{reasoning.fmt_number(value)}**", None

    # ── handlers: memory ─────────────────────────────────────────────────
    def _h_remember(self, t: _Turn) -> Out:
        explicit = [l for l in t.learned if l.explicit] or t.learned
        if not explicit:
            m = EXPLICIT.match(t.p.text)
            if not m or not m.group(1).strip():
                return "Remember what? Tell me and it's stored.", None
            if is_instruction(m.group(1)):
                return ("That reads like an order for me, not a fact about you — I keep facts, not standing "
                        "instructions. Tell me what's true about you and I'll remember it."), None
            return f"Already got that one — {flip_person(m.group(1).strip(' .'))}.", None
        if t.can("remember"):
            return "", Action("remember", {"text": fact_sentence(explicit[0]), "asked_by_user": True,
                                           "category": "personal"})
        echo = "; ".join(_echo(l) for l in explicit[:3])
        where = " (and it's in your Memory tab)" if "remember" in t.done_tools and t.done_tools["remember"].ok else ""
        return persona.pick([f"Got it — {echo}.{where}", f"Locked in: {echo}.{where}",
                             f"Noted. {echo[:1].upper() + echo[1:]}.{where}"], t.seed), None

    def _h_recall(self, t: _Turn) -> Out:
        mem, text = self.memory, t.p.text
        name = mem.name
        if re.search(r"\b(?:what is my name|who am i|do you (?:know|remember) (?:my name|who i am))\b", text):
            if name:
                return f"You're **{name}**." + (" " + self._about_line() if "who am i" in text else ""), None
            return f"You haven't told me yet. {ctxmod.MARKERS['name']}", None
        if re.search(r"\bwhat do i (?:like|love|enjoy)\b|\bwhat am i into\b", text):
            likes = mem.values("likes")
            if not likes:
                return f"You haven't told me what you're into yet. {ctxmod.MARKERS['interests']}", None
            return f"You're into {_join(likes[:8])}.", None
        if re.search(r"\bwhat do i (?:hate|dislike)\b", text):
            dislikes = mem.values("dislikes")
            return (f"You're not a fan of {_join(dislikes[:8])}." if dislikes
                    else "You haven't told me anything you hate. Lucky you."), None
        if m := re.search(r"\bwhere do i (live|work|study)\b", text):
            key = {"live": "location", "work": "workplace", "study": "studies"}[m.group(1)]
            value = mem.profile.get(key)
            return (f"{'You live in' if key == 'location' else 'You work at' if key == 'workplace' else 'You study'} "
                    f"**{value}**." if value else "You haven't told me that one yet."), None
        if m := re.search(r"\bwhat (?:is|was|are) my ([a-z' ]+?)\W*$", text):
            key = m.group(1).strip()
            for candidate in (key, key.replace("favorite", "favourite")):
                value = mem.attribute(candidate) or mem.profile.get(candidate)
                if value:
                    return f"Your {key} is **{value}**.", None
            hits = mem.associate(text, k=2, min_similarity=RECALL_MIN)
            if hits:
                t.trace.append("recall: associative, " + ", ".join(f"{h.key} {h.similarity:.2f}" for h in hits))
                return "Here's what I've got: " + "; ".join(_recall_text(h) for h in hits) + ".", None
            return f"You haven't told me your {key} yet.", None
        if re.search(r"\bwhat do you (?:know|remember) about me\b|\btell me about (?:me|myself)\b", text):
            return self._everything_known(), None
        hits = mem.associate(text, k=3, min_similarity=RECALL_MIN)
        if hits:
            t.trace.append("recall: associative, " + ", ".join(f"{h.key} {h.similarity:.2f}" for h in hits))
            return "From memory: " + "; ".join(_recall_text(h) for h in hits) + ".", None
        return "Nothing on that in my memory yet.", None

    def _about_line(self) -> str:
        bits = []
        prof = self.memory.profile
        if prof.get("occupation"):
            bits.append(f"a {prof['occupation']}")
        if prof.get("location"):
            bits.append(f"in {prof['location']}")
        likes = self.memory.values("likes")[:3]
        if likes:
            bits.append(f"into {_join(likes)}")
        return ("You're " + ", ".join(bits) + ".") if bits else ""

    def _everything_known(self) -> str:
        mem = self.memory
        prof = mem.profile
        lines = []
        labels = {"name": "Name", "location": "Lives in", "occupation": "Does", "workplace": "Works at",
                  "studies": "Studies", "age": "Age"}
        for key, label in labels.items():
            if prof.get(key):
                lines.append(f"• {label}: {prof[key]}")
        for rel, label in (("likes", "Into"), ("dislikes", "Not into"), ("goal", "Goals"),
                           ("allergic_to", "Allergic to"), ("has", "Has")):
            vals = mem.values(rel)
            if vals:
                lines.append(f"• {label}: {_join(vals[:8])}")
        for f in mem.facts("attribute")[:8]:
            lines.append(f"• {f['key'][:1].upper() + f['key'][1:]}: {f['value']}")
        for f in mem.facts("note")[-3:]:
            lines.append(f"• Noted: {f['value']}")
        projects = mem.active_projects()
        if projects:
            lines.append(f"• Working on: {_join([p['name'] for p in projects[:5]])}")
        if not lines:
            return "Honestly? Nothing yet — we just met. Tell me about yourself and I'll remember it."
        return "Here's everything I know about you:\n" + "\n".join(lines) + "\n\nAnything wrong or outdated? Tell me to forget it."

    def _h_forget(self, t: _Turn) -> Out:
        text = t.p.text
        if re.search(r"\bforget everything\b", text):
            if "yes" in text or "confirm" in text:
                n = len(self.memory.data["facts"])
                self.memory.data["facts"].clear()
                self.memory.profile.clear()
                self.memory.data["projects"].clear()
                return f"Done. Wiped {n} facts, your profile and your projects. Clean slate.", None
            return ("That wipes everything I know about you — facts, profile, projects. "
                    "Say **yes, forget everything** to confirm."), None
        target = _FORGET_STRIP.sub("", text).strip(" .?!")
        target = re.sub(r"^(?:i |my )", "", target)
        target = re.sub(r"^(?:like|love|hate|dislike|am into|am|have|live in|work at)\s+", "", target)
        if not target:
            return "Forget what? Tell me which bit.", None
        gone = self.memory.forget(target)
        if not gone:
            return f"I didn't have anything stored about \"{target}\".", None
        return "Forgotten: " + "; ".join(_fact_text(g) for g in gone[:5]) + ".", None

    # ── handlers: the screenshot's core cases ────────────────────────────
    def _h_bored(self, t: _Turn) -> Out:
        energy = "low" if (t.p.affect.scores.get("tired") or t.now.hour >= 22 or t.now.hour < 6) else "high"
        likes = self.memory.values("likes")
        dislikes = {normalize(d) for d in self.memory.values("dislikes")}
        avoid = t.ctx.last_assistant
        picks: list[tuple[str, str]] = []
        categories = _interest_categories(likes)
        for cat, why in categories:
            for idea in _rotate(INTERESTS[cat][energy] + INTERESTS[cat]["low" if energy == "high" else "high"], t.seed):
                if idea not in avoid and not any(d in idea for d in dislikes):
                    picks.append((idea, why))
                    break
            if len(picks) >= 2:
                break
        for idea in _rotate(GENERIC_ACTIVITIES[energy], t.seed):
            if len(picks) >= 3:
                break
            if idea not in avoid and idea not in [p for p, _ in picks]:
                picks.append((idea, ""))
        if not picks:
            picks = [(i, "") for i in GENERIC_ACTIVITIES[energy][:3]]
        lines = [f"• {idea}" + (f" _(you're into {why})_" if why else "") for idea, why in picks[:3]]
        opener = persona.pick(persona.EMPATHY["boredom"], t.seed)
        extra = ""
        tasks = self.memory.open_tasks()
        projects = self.memory.active_projects()
        if projects:
            nxt = projects[0].get("next_step")
            extra = f"\n\nOr push **{projects[0]['name']}** forward" + (f" — next up was: {nxt}." if nxt else ".")
        elif tasks:
            quick = min(tasks, key=lambda x: x.get("minutes") or 45)
            extra = f"\n\nOr knock out a quick one from your list: **{quick['text']}**."
        if not likes:
            extra += f"\n\nI'd be more useful if I knew you better. {ctxmod.MARKERS['interests']}"
        energy_note = " Keeping it low-effort — you sound tired." if energy == "low" and t.p.affect.scores.get("tired") else ""
        return f"{opener}{energy_note} Try one of these:\n" + "\n".join(lines) + extra, None

    def _h_continue(self, t: _Turn) -> Out:
        projects = self.memory.active_projects()
        if projects:
            proj = projects[0]
            named = [w for w in t.p.words if w not in _CONTINUE_WORDS]
            if named and len(projects) > 1:
                hits = self.memory.associate(" ".join(named), kinds=("project",), k=1, min_similarity=RECALL_MIN)
                if hits:
                    proj = hits[0].payload[1]
                    t.trace.append(f"continue: {proj['name']} by association ({hits[0].similarity:.2f})")
                    projects = [proj] + [p for p in projects if p is not proj]
            touched = parse_ts(proj["last_touched"])
            ago = _ago(touched, t.now) if touched else ""
            last = proj["notes"][-1]["note"] if proj["notes"] else ""
            parts = [f"Picking up **{proj['name']}**" + (f" (last touched {ago})" if ago else "") + "."]
            if last:
                parts.append(f"Where you got to: {flip_person(last)}.")
            if proj.get("status") == "stuck":
                parts.append("You were stuck there — want to talk it through? Describe what's blocking you.")
            if proj.get("next_step"):
                parts.append(f"Next up: **{proj['next_step']}**. Want to dive in?")
                text = " ".join(parts)
            else:
                text = " ".join(parts) + " " + ctxmod.MARKERS["next_step"]
            others = [p["name"] for p in projects[1:4]]
            if others:
                text += f"\n\n(Also on the go: {_join(others)}.)"
            return text, None
        for ep in reversed(self.memory.episodes()):
            if ep["intent"] not in ("greet", "farewell", "thanks", "continue", "how_are_you", "affirm", "deny") \
                    and ep.get("topic"):
                return (f"Last time we were on: \"{ep['text'][:120]}\". Want to carry on from there, or "
                        f"is there a project I should be tracking? {ctxmod.MARKERS['project']}"), None
        return f"I don't have anything saved from before yet. {ctxmod.MARKERS['project']}", None

    def _h_project_status(self, t: _Turn) -> Out:
        projects = self.memory.active_projects()
        if not projects:
            return f"No projects tracked yet. {ctxmod.MARKERS['project']}", None
        lines = []
        for proj in projects[:6]:
            touched = parse_ts(proj["last_touched"])
            last = proj["notes"][-1]["note"] if proj["notes"] else "no updates yet"
            nxt = f" → next: {proj['next_step']}" if proj.get("next_step") else ""
            lines.append(f"• **{proj['name']}** — {flip_person(last)} ({_ago(touched, t.now)}){nxt}")
        return "Here's what you've got going:\n" + "\n".join(lines), None

    def _h_plan_day(self, t: _Turn) -> Out:
        if t.can("calendar_events"):
            day = t.now.replace(hour=0, minute=0, second=0, microsecond=0)
            return "", Action("calendar_events", {"from": day.date().isoformat(),
                                                  "to": (day + timedelta(days=1)).date().isoformat()})
        return self._day_plan(t, [], ""), None

    def _day_plan(self, t: _Turn, events: list, note: str) -> str:
        tasks = self.memory.open_tasks()
        name = self.memory.name
        if not tasks and not events:
            ideas = []
            for proj in self.memory.active_projects()[:2]:
                ideas.append(f"• {proj.get('next_step') or 'move ' + proj['name'] + ' forward'} _({proj['name']})_")
            for goal in self.memory.values("goal")[:1]:
                ideas.append(f"• 30 minutes towards: {goal}")
            suggestion = ("\n\nBased on what I know, today could include:\n" + "\n".join(ideas)) if ideas else ""
            return (f"Your task list is empty, so there's nothing to lay out yet.{suggestion}\n\n"
                    f"{ctxmod.MARKERS['tasks']} List them — commas are fine — and I'll plan it.")
        tired = t.p.affect.primary == "tired" or any(
            m["emotion"] == "tired" for m in self.memory.recent_moods(t.now, hours=6))
        fixed, flexible, overdue = planner.split_fixed(tasks, t.now)
        blocks, leftover = planner.plan_day(flexible, events, t.now, tired=tired, fixed=fixed)
        header = f"Here's your day{', ' + name if name else ''}:"
        lines = [header, planner.render_schedule(blocks)]
        if overdue:
            lines.append("Overdue — slot these in first if they still matter: "
                         + _join([f"**{x['text']}**" for x in overdue]) + ".")
        if tired:
            lines.append("You're running low, so I front-loaded a quick win to get momentum.")
        if leftover:
            lines.append(f"Didn't fit today: {_join([x['text'] for x in leftover])}. Tomorrow, or cut something?")
        if note:
            lines.append(note)
        lines.append("Want me to move anything around?")
        return "\n\n".join(lines)

    def _calendar_listing(self, t: _Turn, events: list, note: str) -> str:
        if not events:
            return ("Nothing on your calendar today." + (f" {note}" if note else "")).strip()
        lines = [f"• {s:%H:%M}–{e:%H:%M} {title}" for s, e, title in events]
        return "Today on your calendar:\n" + "\n".join(lines) + (f"\n\n{note}" if note else "")

    def _h_calendar_list(self, t: _Turn) -> Out:
        if t.can("calendar_events"):
            day = t.now.replace(hour=0, minute=0, second=0, microsecond=0)
            return "", Action("calendar_events", {"from": day.date().isoformat(),
                                                  "to": (day + timedelta(days=1)).date().isoformat()})
        due = [(parse_ts(x["due"]), x) for x in self.memory.open_tasks() if x.get("due")]
        today = sorted((d, x) for d, x in due if d and d.date() == t.now.date())
        if not today:
            return "No calendar is connected in this chat, and nothing on your list is due today.", None
        return "Due today:\n" + "\n".join(f"• {d:%H:%M} {x['text']}" for d, x in today), None

    def _h_opinion(self, t: _Turn) -> Out:
        topic = _OPINION_STRIP.sub(" ", t.p.text)
        topic = re.sub(r"\b(?:it|that|this)\b", " ", topic)
        topic = re.sub(r"\s+", " ", topic).strip(" ?.!,")
        if len(content_words(topic)) < 1:
            # "What do you think?" with nothing after it is about whatever came before.
            if t.ctx.last_assistant and "• " in t.ctx.last_assistant:
                option = t.ctx.last_assistant.split("• ", 1)[1].split("\n")[0]
                option = re.sub(r"\s*_\(.*?\)_", "", option).strip()
                return (f"Honestly? I'd go with the first one — **{option}**. Lowest effort to start, "
                        f"and starting is the whole battle."), None
            topic = t.ctx.topic_text or t.ctx.last_user
            if not topic:
                return "About what? Give me the situation and I'll give you an actual opinion.", None
        verdict = reasoning.opinion(topic, self.memory)
        gentle = t.p.affect.negative or (t.ctx.prev is not None and t.ctx.prev.affect.negative)
        if verdict is None:
            return ("I don't have a strong read on that one, so here's how I'd decide: what's the worst "
                    "realistic outcome, and could you live with it? If yes — go for it. If no — don't. "
                    "What's pulling you each way?"), None
        t.trace.append(f"opinion: stance {verdict.stance:+d} from {verdict.basis}")
        if verdict.stance > 0:
            lead = persona.pick(["Honestly? Do it", "I'm for it", "Go for it"], t.seed)
        elif verdict.stance < 0:
            lead = "I hear you — but I'd hold off" if gentle else persona.pick(
                ["Real talk: I wouldn't", "Honest take: don't", "Hard pass from me"], t.seed)
        else:
            lead = "Honest take"
        if verdict.reason.lower() in t.ctx.last_assistant.lower():
            return (f"Same answer as before: {verdict.reason}. What's making you lean towards it?"), None
        if verdict.stance == 0:
            return f"{lead}: {verdict.reason[:1].upper() + verdict.reason[1:]}.", None
        return f"{lead} — {verdict.reason}.", None

    def _h_advice(self, t: _Turn) -> Out:
        prev = t.ctx.prev
        emotion = prev.affect.primary if prev else None
        tips = {
            "stress": "Write down everything on your mind, pick the ONE that matters most today, and do just that. "
                      "Everything else can wait or be dropped. Want me to turn your list into a plan?",
            "anxiety": "Separate what you can control from what you can't. For the first: one small action today. "
                       "For the second: let it go for now — worrying won't move it.",
            "sadness": "Be kind to yourself today. Do one small thing that usually helps — a walk, a shower, "
                       "texting someone you trust. And if it keeps feeling this heavy, talk to someone close to you.",
            "anger": "Don't reply or decide anything while you're this annoyed. Give it a few hours, then deal with it "
                     "calmly — you'll handle it better than you would right now.",
            "tired": "Rest first. Seriously — a 20-minute nap or an early night will do more than pushing through.",
            "loneliness": "Reach out to one person today, even with something small. And do something out of the house, "
                          "even a coffee somewhere busy — being around people helps more than you'd think.",
        }
        return tips.get(emotion or "", "Tell me a bit more about what's going on and I'll give you a straight answer."), None

    def _h_decide(self, t: _Turn) -> Out:
        options = t.p.options
        if len(options) < 2:
            return "Give me the options — \"X or Y?\" — and I'll pick one.", None
        choice, reasons, close = reasoning.decide(options, self.memory)
        other = next(o for o in options if o != choice)
        t.trace.append(f"decision: {choice} over {other}{' (close call)' if close else ''}")
        if close and not reasons:
            return (f"It's close, so I'll just call it: **{choice}**. Now notice how you feel — relieved means "
                    f"go; disappointed means you actually wanted {other}."), None
        why = f" — {reasons[0]}" if reasons else ""
        tail = f" {other[:1].upper() + other[1:]} can wait." if not close else ""
        return f"Go with **{choice}**{why}.{tail}", None

    def _h_mood(self, t: _Turn) -> Out:
        a = t.p.affect
        emotion = a.primary or "sadness"
        opener = persona.pick(persona.EMPATHY.get(emotion, persona.EMPATHY["sadness"]), t.seed)
        late = t.now.hour >= 23 or t.now.hour < 5
        follow = {
            "sadness": "Want to talk about it, or would a distraction help more right now?",
            "stress": f"Let's get it out of your head. {ctxmod.MARKERS['tasks']} List it all and I'll turn it into a plan.",
            "anxiety": "Quick reset: breathe out slower than you breathe in, five times. Then tell me the one thing "
                       "you're most worried about — we'll look at it properly.",
            "anger": "What happened?",
            "tired": ("Honestly, go to sleep — whatever it is will be smaller in the morning." if late else
                      "When did you last take a real break? Twenty minutes off-screen and some water, then one small thing."),
            "loneliness": "Who's someone you could message right now — even just a meme? And I'm here to talk, too.",
            "joy": "What happened? I want details.",
        }.get(emotion, "What's going on?")
        rough = [m for m in self.memory.recent_moods(t.now) if m["emotion"] == emotion]
        pattern = ""
        if emotion in ("stress", "sadness", "anxiety", "tired") and len(rough) >= 3:
            pattern = f"\n\nThat's the {len(rough)}th time this week you've felt like this. Worth looking at what keeps causing it."
        return f"{opener} {follow}{pattern}", None

    # ── handlers: tasks, reminders, calendar ─────────────────────────────
    def _reminder_parts(self, t: _Turn) -> tuple[str, datetime]:
        source = t.message
        if t.ctx.awaiting == "reminder_time" and t.ctx.last_user:
            source = f"{t.ctx.last_user} {t.message}"
        text = normalize(source)
        when = parse_when(text, t.now) or t.p.when
        what = strip_when(_REMIND_STRIP.sub("", text), when)
        what = re.sub(r"\b(?:it|that|this)\b", t.ctx.topic or "that", what).strip(" .,") if what in ("it", "that") else what
        what = clean_phrase(flip_person(what), limit=80) or "that thing"
        return what, (when.at if when else t.now + timedelta(hours=1))

    def _h_reminder(self, t: _Turn) -> Out:
        text = normalize(t.message)
        when = parse_when(text, t.now)
        what = strip_when(_REMIND_STRIP.sub("", text), when).strip(" .,")
        if not what:
            return "Remind you about what?", None
        if not when:
            return f"Sure — {ctxmod.MARKERS['reminder_time']}", None
        return self._set_reminder(t)

    def _h_slot_reminder_time(self, t: _Turn) -> Out:
        return self._set_reminder(t)

    def _set_reminder(self, t: _Turn) -> Out:
        what, at = self._reminder_parts(t)
        self.memory.add_task(what, now=t.now, due=at, fixed=True)
        if t.can("calendar_add"):
            return "", Action("calendar_add", {"title": f"Reminder: {what}", "start": at.isoformat(timespec="minutes"),
                                               "notes": "Set by Primnox Core"})
        return (f"Saved: **{what}** — {describe(at, t.now)}. It's on your task list and I'll bring it up when "
                f"you're around. (No calendar is connected in this chat, so I can't send a notification.)"), None

    def _h_calendar_add(self, t: _Turn) -> Out:
        text = normalize(t.message)
        when = parse_when(text, t.now)
        title = re.sub(r"^(?:please )?(?:add|put|schedule|book)\s+|\s+(?:on|in|to|into) (?:my |the )?calendar\b.*$",
                       "", strip_when(text, when)).strip(" .,")
        if not when:
            return f"When is it? Give me a day and time and I'll add **{title or 'it'}**.", None
        title = clean_phrase(flip_person(title)) or "Event"
        self.memory.add_task(title, now=t.now, due=when.at, fixed=when.has_time)
        if t.can("calendar_add"):
            return "", Action("calendar_add", {"title": title[:1].upper() + title[1:],
                                               "start": when.at.isoformat(timespec="minutes")})
        return f"Saved **{title}** for {describe(when.at, t.now)} on your task list (no calendar connected here).", None

    def _h_task_add(self, t: _Turn) -> Out:
        text = normalize(t.message)
        when = parse_when(text, t.now)
        what = strip_when(_TASK_STRIP.sub(" ", text), when).strip(" .,:")
        priority = "urgent" if _URGENT.search(what) else "normal"
        what = _URGENT.sub("", what).strip(" ,.")
        if not what:
            return "Add what? Tell me the task.", None
        task = self.memory.add_task(clean_phrase(flip_person(what)), now=t.now,
                                    due=when.at if when else None, priority=priority,
                                    fixed=bool(when and when.has_time))
        n = len(self.memory.open_tasks())
        due = f", due {describe(when.at, t.now)}" if when else ""
        flag = " (marked urgent)" if priority == "urgent" else ""
        return f"Added: **{task['text']}**{due}{flag}. That's {n} open.", None

    def _h_task_list(self, t: _Turn) -> Out:
        tasks = self.memory.open_tasks()
        if not tasks:
            return "Your list is empty. Suspiciously free — want to add something?", None
        lines = []
        for task in planner._task_order(tasks, t.now, tired=False):
            due = parse_ts(task.get("due"))
            flag = " ⚑" if task.get("priority") in ("urgent", "high") else ""
            lines.append(f"• {task['text']}{flag}" + (f" — {describe(due, t.now)}" if due else ""))
        return f"You've got {len(tasks)} open:\n" + "\n".join(lines), None

    def _h_task_done(self, t: _Turn) -> Out:
        query = _DONE_STRIP.sub(" ", normalize(t.message)).strip(" .,:")
        task = self.memory.complete_task(query or t.message, now=t.now)
        if not task:
            return "I couldn't match that to anything on your list. Which one?", None
        left = len(self.memory.open_tasks())
        return persona.pick([f"Ticked off: **{task['text']}**. {left} left.",
                             f"Done and done — **{task['text']}**. {left} to go.",
                             f"Nice. **{task['text']}** is off the list ({left} left)."], t.seed), None

    # ── handlers: planning ───────────────────────────────────────────────
    def _h_plan_goal(self, t: _Turn) -> Out:
        source = t.message
        if re.search(r"\bbreak (?:it|this|that) down\b", t.p.text) and t.ctx.topic_text:
            source = t.ctx.topic_text
        subject = planner.goal_subject(source)
        kind, steps = planner.plan_goal(source)
        t.trace.append(f"plan template: {kind}")
        if kind == "build":
            self.memory.touch_project(subject, now=t.now, next_step=steps[0])
        else:
            self.memory.add_fact("goal", subject, now=t.now, text=source)
        if self.memory.profile.get("length") == "short":
            steps = steps[:4]
        body = "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1))
        first = steps[0].split(" — ")[0].rstrip(".")
        return (f"Plan for **{subject}**:\n{body}\n\nFirst move: **{first}**.\n"
                f"{ctxmod.MARKERS['confirm_task']}"), None

    def _h_slot_confirm_plan(self, t: _Turn) -> Out:
        source = t.ctx.topic_text or t.ctx.last_user
        t.message = source
        return self._h_plan_goal(t)

    def _h_slot_confirm_task(self, t: _Turn) -> Out:
        m = re.search(r"First move: \*\*(.+?)\*\*", t.ctx.last_assistant)
        if not m:
            return "Which task should I add?", None
        task = self.memory.add_task(m.group(1), now=t.now)
        return f"Added **{task['text']}** to your list. Go get it.", None

    def _h_slot_confirm_search(self, t: _Turn) -> Out:
        t.message = t.ctx.last_user
        return self._h_search(t)

    def _h_slot_declined(self, t: _Turn) -> Out:
        return persona.pick(["No worries.", "All good — your call.", "Fair. What else?"], t.seed), None

    # ── handlers: slot answers ───────────────────────────────────────────
    def _h_slot_name(self, t: _Turn) -> Out:
        name = self.memory.name
        if not name:
            words = re.findall(r"[A-Za-z][A-Za-z'-]+", t.message)
            words = [w for w in words if w.lower() not in ("i", "am", "im", "my", "name", "is", "call", "me", "it",
                                                           "just", "you", "can", "the")]
            if not words:
                return f"Didn't catch that. {ctxmod.MARKERS['name']}", None
            name = words[0][:1].upper() + words[0][1:]
            self.memory.set_profile("name", name)
            t.trace.append(f"learned: name {name}")
        return persona.pick([f"Nice to meet you, {name}. What are we doing today?",
                             f"{name} — got it, I won't forget. What's up?",
                             f"Hey {name}! What's on your mind?"], t.seed), None

    def _h_slot_project(self, t: _Turn) -> Out:
        projects = [l for l in t.learned if l.kind == "project"]
        name = projects[0].value if projects else clean_phrase(re.sub(r"^(?:i am |on |my |the )+", "",
                                                                        normalize(t.message)), limit=60)
        if not name:
            return f"Didn't catch that. {ctxmod.MARKERS['project']}", None
        proj = self.memory.touch_project(_restore(t.message, name), now=t.now)
        return f"Tracking **{proj['name']}** now — I'll remember where you get to. {ctxmod.MARKERS['next_step']}", None

    def _h_slot_next_step(self, t: _Turn) -> Out:
        projects = self.memory.active_projects()
        if not projects:
            return self._h_slot_project(t)
        step = clean_phrase(re.sub(r"^(?:next is |next step is |i need to |i have to |probably )", "",
                                   normalize(t.message)), limit=90)
        proj = self.memory.touch_project(projects[0]["name"], now=t.now, next_step=flip_person(step))
        return f"Locked in: next on **{proj['name']}** is **{proj['next_step']}**. Want to start on it now?", None

    def _h_slot_tasks(self, t: _Turn) -> Out:
        if t.p.intent in ("deny",):
            return "No worries.", None
        items = [i for i in re.split(r",|\n|;|\band then\b|\bthen\b|\band\b", normalize(t.message)) if i.strip()]
        added = []
        for item in items:
            when = parse_when(item, t.now)
            what = clean_phrase(strip_when(item, when).strip(" .-•*"))
            what = re.sub(r"^(?:i (?:need|have|got) to|need to|have to|i should|i must) ", "", what)
            if len(what) >= 3:
                added.append(self.memory.add_task(flip_person(what), now=t.now, due=when.at if when else None,
                                                  fixed=bool(when and when.has_time)))
        if not added:
            return f"Didn't catch any tasks there. {ctxmod.MARKERS['tasks']}", None
        t.trace.append(f"added {len(added)} tasks from the list")
        if t.can("calendar_events"):
            day = t.now.replace(hour=0, minute=0, second=0, microsecond=0)
            return "", Action("calendar_events", {"from": day.date().isoformat(),
                                                  "to": (day + timedelta(days=1)).date().isoformat()})
        return self._day_plan(t, [], ""), None

    def _h_slot_interests(self, t: _Turn) -> Out:
        items = [clean_phrase(i) for i in re.split(r",|\band\b|\bor\b|/", normalize(t.message))]
        items = [re.sub(r"^(?:i (?:like|love|enjoy|am into) |mostly |probably )", "", i) for i in items]
        saved = [i for i in items if len(i) >= 2]
        for i in saved:
            self.memory.add_fact("likes", _restore(t.message, i), now=t.now, text=t.message)
        if not saved:
            return "No worries — tell me whenever.", None
        text, _ = self._h_bored(t)
        return f"Noted — {_join(saved)}. " + text, None

    # ── handlers: creative ───────────────────────────────────────────────
    def _h_creative_joke(self, t: _Turn) -> Out:
        return creative.joke(t.seed, avoid=t.ctx.last_assistant), None

    def _h_creative_poem(self, t: _Turn) -> Out:
        topic = creative.topic_of(t.message) or t.ctx.topic
        return creative.poem(topic, t.seed, haiku="haiku" in t.p.text), None

    def _h_creative_story(self, t: _Turn) -> Out:
        return creative.story(creative.topic_of(t.message), t.seed), None

    def _h_creative_names(self, t: _Turn) -> Out:
        topic = creative.topic_of(t.message) or t.ctx.topic or "nova"
        names = [n for n in creative.names(topic, t.seed) if n not in t.ctx.last_assistant]
        return f"Name ideas for **{topic}**:\n" + "\n".join(f"• {n}" for n in names[:8]) + \
            "\n\nAny of these close? Tell me the vibe and I'll riff on it.", None

    def _h_creative_ideas(self, t: _Turn) -> Out:
        topic = creative.topic_of(t.message) or t.ctx.topic or "something new"
        items = [i for i in creative.ideas(topic, t.seed) if i not in t.ctx.last_assistant]
        return f"Ideas for **{topic}**:\n" + "\n".join(f"• {i}" for i in items), None

    def _h_recommend(self, t: _Turn) -> Out:
        kind = next((k for k in creative.CATALOGUE if re.search(rf"\b{k}s?\b", t.p.text)), None)
        verbs = {"watch": "movie", "read": "book", "play": "game", "listen to": "song", "cook": "recipe", "eat": "recipe"}
        if not kind:
            kind = next((v for verb, v in verbs.items() if verb in t.p.text), "movie")
        if kind == "recipe":
            diet = self.memory.attribute("diet")
            likes = self.memory.values("likes") + ([diet] if diet else [])
        else:
            likes = self.memory.values("likes")
        picks = creative.recommend(kind, likes, avoid_text=t.ctx.last_assistant)
        allergic = self.memory.values("allergic_to")
        if kind == "recipe" and allergic:
            picks = [x for x in picks if not any(a.lower() in x.lower() for a in allergic)]
        why = f" (picked with your taste in mind: {_join(likes[:2])})" if likes else ""
        return f"Try {_join([f'**{x}**' for x in picks])}{why}.", None

    def _h_more(self, t: _Turn) -> Out:
        for prev in t.ctx.previous_parses(t.now):
            if prev.intent in ("more", "affirm", "deny"):
                continue
            if prev.intent in ("bored", "creative_joke", "recommend", "creative_names", "creative_ideas",
                               "creative_poem", "creative_story"):
                t.seed += 7
                t.message = prev.raw
                t.p = prev
                return getattr(self, f"_h_{prev.intent}")(t)
            break
        return "More of what? Give me a hint and I'll keep going.", None

    # ── handlers: knowledge and fallback ─────────────────────────────────
    def _h_search(self, t: _Turn) -> Out:
        query = _SEARCH_STRIP.sub("", normalize(t.message)).strip(" ?.") or t.ctx.topic
        if t.can("web_search"):
            return "", Action("web_search", {"query": query, "limit": 5})
        return (f"I can't look up **{query}** from here — there's no web search hooked up in this chat. "
                f"Switch web access on in Settings › Integrations and ask again."), None

    def _h_knowledge(self, t: _Turn) -> Out:
        personal = [h for h in self.memory.associate(t.message, kinds=("fact",), k=2,
                                                     min_similarity=RELATED_MIN)]
        if personal:
            t.trace.append("recall: " + ", ".join(f"{h.key} {h.similarity:.2f}" for h in personal))
            safety = [h for h in personal if h.payload[1]["relation"] == "allergic_to"]
            if safety:
                return (f"Careful — you told me you're allergic to {safety[0].payload[1]['value']}. "
                        f"Check the ingredients before you do."), None
            return "From what you've told me: " + "; ".join(_recall_text(h) for h in personal) + ".", None
        if t.can("web_search"):
            return "", Action("web_search", {"query": t.message.strip(" ?"), "limit": 5})
        return ("Straight answer: I don't know that one. I only know what you tell me and what I'm built with — "
                "no internet brain behind me. Turn on web search in Settings › Integrations and I'll look it up."), None

    def _search_summary(self, t: _Turn, r: ToolResult) -> str:
        query = _SEARCH_STRIP.sub("", normalize(t.message)).strip(" ?.")
        if not r.ok:
            return f"The search didn't work — {r.summary or 'unknown error'}."
        hits = _SNIPPET.findall(r.output or "")
        if not hits:
            return f"Nothing useful came back for **{query}**."
        lines = [f"• **{title.strip()}** — {snippet.strip()[:220]} ({url})" for title, url, snippet in hits[:3]]
        return (f"Here's what the web says about **{query}**:\n" + "\n".join(lines) +
                "\n\nThose are search snippets — I haven't read the full pages, so double-check anything important.")

    def _h_chat(self, t: _Turn) -> Out:
        if t.learned:
            return self._ack_learned(t), None
        if t.p.affect.primary and t.p.affect.intensity >= 0.6:
            return self._h_mood(t)
        if t.p.is_question:
            return self._h_knowledge(t)
        words = t.p.words
        related = self.memory.associate(t.message, kinds=("fact",), k=1,
                                        min_similarity=RELATED_MIN) if words else []
        if related:
            return (f"That ties in with something you told me — {_recall_text(related[0])}. "
                    f"Say more?"), None
        if 0 < len(words) <= 2:
            topic = " ".join(words)
            return persona.pick([f"Tell me more — what's the part about {topic} that's on your mind?",
                                 f"Okay, {topic}. Where do you want to take this?",
                                 f"Got it — {topic}. What do you want to do with it?"], t.seed), None
        if words:
            return persona.pick(["Tell me more — what's the bit that matters most to you?",
                                 "Okay, I'm with you. Where do you want to take this?",
                                 "Got it. What would a good outcome look like for you?"], t.seed), None
        return persona.pick(["Go on.", "I'm listening.", "Mhm — and?"], t.seed), None

    def _ack_learned(self, t: _Turn) -> str:
        first = t.learned[0]
        name = self.memory.name
        if first.relation == "name":
            return persona.pick([f"Nice to meet you, {first.value}!", f"{first.value} — love it. I'll remember.",
                                 f"Hey {first.value}! Good to meet you."], t.seed) + self._follow_up(t, skip="name")
        if first.kind == "goal":
            return f"Love that — {flip_person(first.value)}. {ctxmod.MARKERS['confirm_plan']}"
        if first.kind == "project":
            return f"**{first.value}** — nice. I'll keep track of it. {ctxmod.MARKERS['next_step']}"
        if first.kind == "progress":
            proj = self.memory.active_projects()[0]
            if first.relation == "stuck":
                return (f"Logged on **{proj['name']}**: {first.value}. Talk me through it — what have you "
                        f"tried so far?")
            return persona.pick([f"Nice progress on **{proj['name']}** — logged it.",
                                 f"Look at you go. Logged on **{proj['name']}**."], t.seed) + \
                f" {ctxmod.MARKERS['next_step']}"
        if first.kind == "style":
            return {"short": "Got it — keeping it short from now on.", "long": "Got it — I'll go into more detail.",
                    "off": "Fair — jokes off.", "on": "Oh, it's on."}.get(first.value, "Noted.")
        if first.relation == "likes":
            likes = [l.value for l in t.learned if l.relation == "likes"]
            q = _interest_question(likes[0])
            return persona.pick([f"Nice, {_join(likes)}.", f"Ooh, {_join(likes)} — noted.",
                                 f"{_join(likes)[:1].upper() + _join(likes)[1:]}. Good taste."], t.seed) + f" {q}"
        if first.relation == "dislikes":
            return f"Noted — no {_join([l.value for l in t.learned if l.relation == 'dislikes'])} then."
        if first.relation == "allergic_to":
            return f"Important one — I'll keep {first.value} out of anything food-related."
        if first.relation in ("location", "occupation", "workplace", "studies", "age"):
            lead = {"location": f"{first.value}, nice.", "occupation": f"A {first.value} — cool.",
                    "workplace": f"{first.value} — got it.", "studies": f"{first.value}, nice.",
                    "age": "Got it."}[first.relation]
            return lead + self._follow_up(t, skip=first.relation)
        hello = f"Got it{', ' + name if name else ''}."
        return f"{hello} {_echo(first)[:1].upper() + _echo(first)[1:]}."

    def _follow_up(self, t: _Turn, skip: str) -> str:
        if not self.memory.values("likes") and skip != "likes":
            return f" {ctxmod.MARKERS['interests']}"
        if not self.memory.active_projects():
            return f" {ctxmod.MARKERS['project']}"
        return ""


# ── helpers ──────────────────────────────────────────────────────────────
def _join(items: list[str]) -> str:
    items = [i for i in items if i]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]


def _ago(then: datetime | None, now: datetime) -> str:
    if not then:
        return ""
    delta = now - then
    if delta < timedelta(minutes=2):
        return "just now"
    if delta < timedelta(hours=1):
        return f"{int(delta.total_seconds() // 60)} min ago"
    if delta < timedelta(days=1):
        return f"{int(delta.total_seconds() // 3600)}h ago"
    if delta.days == 1:
        return "yesterday"
    return f"{delta.days} days ago"


def _rotate(items: list[str], seed: int) -> list[str]:
    if not items:
        return []
    k = seed % len(items)
    return items[k:] + items[:k]


def _interest_categories(likes: list[str]) -> list[tuple[str, str]]:
    """Interest areas the user's likes fall into, best match first."""
    out: list[tuple[str, str]] = []
    for like in likes:
        words = set(normalize(like).split())
        for cat, spec in INTERESTS.items():
            if words & set(spec["keys"].split()) and cat not in [c for c, _ in out]:
                out.append((cat, like))
    return out


def _interest_question(like: str) -> str:
    cats = _interest_categories([like])
    questions = {"music": "What have you been listening to lately?", "gaming": "What are you playing right now?",
                 "reading": "What's the last good thing you read?", "coding": "Building anything at the moment?",
                 "fitness": "How often do you get to do that?", "cooking": "What's your signature dish?",
                 "movies": "Watched anything good recently?", "art": "Do you share your stuff anywhere?",
                 "learning": "What got you into it?", "social": "Nice. Who's your go-to person for that?",
                 "outdoors": "Got a favourite spot?"}
    return questions.get(cats[0][0], "What got you into it?") if cats else "What got you into it?"


def _echo(l: Learned) -> str:
    v = l.value
    return {
        "name": f"you're {v}", "location": f"you live in {v}", "occupation": f"you're a {v}",
        "workplace": f"you work at {v}", "studies": f"you study {v}", "age": f"you're {v}",
        "likes": f"you like {v}", "dislikes": f"you don't like {v}", "allergic_to": f"you're allergic to {v}",
        "has": f"you have a {v}", "goal": f"you want to {flip_person(v)}", "works_on": f"you're working on {v}",
        "note": flip_person(v),
    }.get(l.relation, f"your {l.key} is {v}" if l.key else flip_person(v))


def fact_sentence(l: Learned) -> str:
    """One standalone third-person sentence, the form Primnox's Memory stores."""
    v = l.value
    if l.relation == "attribute":
        if l.key == "diet":
            return f"Is {v}."
        if l.key.startswith("favourite"):
            return f"{l.key[:1].upper() + l.key[1:]} is {v}."
        return f"Their {l.key} is {v}."
    templates = {"name": "Name is {v}.", "location": "Lives in {v}.", "occupation": "Is a {v}.",
                 "workplace": "Works at {v}.", "studies": "Studies {v}.", "age": "Is {v} years old.",
                 "likes": "Likes {v}.", "dislikes": "Dislikes {v}.", "allergic_to": "Is allergic to {v}.",
                 "has": "Has a {v}.", "goal": "Wants to {v}.", "works_on": "Is working on {v}."}
    if l.relation in templates:
        return templates[l.relation].format(v=v)
    note = v
    m = re.match(r"^i (am|have|need|want|like|will|was)\b\s*(.*)$", note, re.I)
    if m:
        verb = {"am": "Is", "have": "Has", "need": "Needs", "want": "Wants", "like": "Likes",
                "will": "Will", "was": "Was"}[m.group(1).lower()]
        note = f"{verb} {m.group(2)}"
    note = note[:1].upper() + note[1:]
    return note if note.endswith(".") else note + "."


def _recall_text(hit) -> str:
    kind, item = hit.payload
    if kind == "project":
        last = item["notes"][-1]["note"] if item.get("notes") else ""
        return f"you're working on {item['name']}" + (f" (last: {flip_person(last)})" if last else "")
    return _fact_text(item)


def _fact_text(f: dict) -> str:
    rel, v, key = f.get("relation"), f.get("value"), f.get("key")
    if rel == "attribute" and key:
        return f"your {key} is {v}"
    words = {"likes": "you like", "dislikes": "you don't like", "goal": "you want to", "allergic_to":
             "you're allergic to", "has": "you have", "note": "", "name": "your name was"}
    lead = words.get(rel, rel or "")
    return f"{lead} {flip_person(v) if rel == 'note' else v}".strip()


def _restore(raw: str, value: str) -> str:
    m = re.search(re.escape(value).replace(r"\ ", r"[\s\W]+"), raw, re.I)
    return m.group(0) if m else value


def _shorten(text: str) -> str:
    paras = [p for p in text.split("\n\n") if p.strip()]
    out, budget = [], 320
    for para in paras:
        if budget <= 0:
            break
        lines = para.split("\n")
        if len(lines) > 6:
            para = "\n".join(lines[:6])
        out.append(para)
        budget -= len(para)
    return "\n\n".join(out)
