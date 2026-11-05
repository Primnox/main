"""Primnox's voice — casual, honest, a bit cracked, never corporate.

Variety without randomness: every choice is seeded from the message, so the
same conversation replays identically (testable), while different messages
get different phrasings.
"""
from __future__ import annotations

import zlib
from datetime import datetime


def seed_for(*parts: object) -> int:
    return zlib.crc32("\x1f".join(str(p) for p in parts).encode("utf-8"))


def pick(options: list[str] | tuple[str, ...], seed: int) -> str:
    return options[seed % len(options)]


def part_of_day(now: datetime) -> str:
    h = now.hour
    if 5 <= h < 12:
        return "morning"
    if 12 <= h < 17:
        return "afternoon"
    if 17 <= h < 22:
        return "evening"
    return "night"


def greeting(name: str | None, now: datetime, seed: int) -> str:
    who = f" {name}" if name else ""
    pod = part_of_day(now)
    if pod == "night":
        options = [f"Hey{who} — up late, huh?", f"Night owl mode{who}. What's up?",
                   f"Hey{who}. Couldn't sleep or don't want to?"]
    else:
        options = [f"Good {pod}{who}!", f"Hey{who}, good {pod}.", f"Yo{who}! What's the plan this {pod}?",
                   f"Hey{who} — what are we getting into?"]
    return pick(options, seed)


EMPATHY = {
    "sadness": ["That sounds rough. I'm here.", "Ah, I'm sorry. That's a heavy one.",
                "That really sucks — and it's okay that it does."],
    "stress": ["Okay, that's a lot.", "Deep breath — we'll make it manageable.",
               "Yeah, that's a pile. Let's shrink it."],
    "anxiety": ["That worry makes sense.", "Okay — anxious brain is loud right now. Let's slow it down.",
                "That's a lot of what-ifs. Let's deal with the real ones."],
    "anger": ["Fair enough to be annoyed.", "Yeah, I'd be fuming too.", "Okay, vent away — I'm listening."],
    "tired": ["You sound wiped.", "Low battery mode, got it.", "Running on fumes, huh."],
    "loneliness": ["I'm glad you said something.", "That's a hard feeling. You're not talking to a wall, at least.",
                   "Feeling alone is rough — I'm here, and I'm listening."],
    "joy": ["Love that!", "Let's go!", "That's genuinely great to hear."],
    "boredom": ["Boredom detected.", "Ah, the void.", "Okay, let's fix that."],
}

ROASTS = [
    "Bold words from someone who asked a chatbot for help {when}.",
    "I'd roast you back, but I'm made of rules and even my rules have standards.",
    "Wow. Okay. I'll remember that — I literally have long-term memory.",
    "Says the person talking to me {when}.",
    "Hurtful. Accurate maybe, but hurtful.",
]
APOLOGY_AFTER_ROAST = "(Also, sorry if that came out spicy — I'm on your side.) "

CAPABILITIES = (
    "Here's what I can actually do — all of it on this device, no cloud model behind me:\n"
    "• **Talk** — properly, with opinions, not corporate mush.\n"
    "• **Remember** — your name, what you like, your projects, your goals. Tell me once.\n"
    "• **Pick up where we left off** — I track what you're working on and where you got to.\n"
    "• **Plan** — lay out your day in time blocks, or break a goal into steps.\n"
    "• **Tasks & reminders** — \"remind me to call mom at 6\", \"add a task…\", \"what's on my list?\"\n"
    "• **Decide** — \"should I X or Y?\" and I'll pick one and tell you why.\n"
    "• **Little stuff** — maths, the date, jokes, short poems, name ideas, recommendations.\n"
    "Where Primnox has tools hooked up (calendar, web search), I use them."
)

IDENTITY = (
    "I'm **Primnox Core** — Primnox's own built-in brain. No neural network, no training data, no "
    "other AI under the hood: I'm hand-written rules for understanding, memory, planning and "
    "reasoning, so I run instantly and entirely on your device. I'm not as broad as a giant cloud "
    "model, but I remember you, and I'm honest about what I don't know."
)
