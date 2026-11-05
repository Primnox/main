"""Creative assistance from templates and word banks.

No generation model: a poem is a template with the topic woven through it, a
name is a stem plus a suffix that sounds like a product, a story is three
acts drawn from banks. Small, original, and never the same twice in a row.
"""
from __future__ import annotations

import re

from .text import content_words, normalize

JOKES = [
    "I tried to organise a hide-and-seek tournament. Good players are really hard to find.",
    "My calendar and I have an understanding: it plans, I ignore it, we both feel bad.",
    "I told my to-do list a joke. It didn't laugh — it just got longer.",
    "Parallel lines have so much in common. Shame they'll never meet.",
    "I'd tell you a UDP joke, but you might not get it.",
    "Why did the scarecrow get promoted? He was outstanding in his field.",
    "I never forget a fact. Faces are harder — I don't have eyes.",
    "I asked the gym instructor for the splits. He asked how flexible I was. I said I can't do Tuesdays.",
    "Productivity tip: if you never start, you never have to finish.",
    "I'm reading a book about anti-gravity. Impossible to put down.",
    "There are 10 kinds of people: those who understand binary and those who don't.",
    "I planned to procrastinate today, but I keep putting it off.",
    "My plants and I have a lot in common. We both need water, sunlight and someone to remind us.",
    "I'm on a seafood diet. I see food, I eat it.",
    "Time flies like an arrow. Fruit flies like a banana.",
]

_POEMS = [
    "{T}, you show up unannounced,\nand somehow the whole day rearranges.\n"
    "I say I'm busy, I say I'm fine —\nbut I keep making room for {t}.",
    "Some days are loud and some are slow,\nsome days I don't know where to go.\n"
    "But {t} stays steady, like a tune\nI hum at midnight, hum at noon.",
    "Not much to say and too much to feel,\n{t} is the one thing that feels real.\n"
    "So here's a poem, short and true:\nthe best of today was {t}, and you.",
    "Write it down before it fades —\n{t} in all its light and shades.\n"
    "The world can wait a minute more;\nthis is what the moment's for.",
]
_HAIKU = [
    "{T} at the window —\nthe whole afternoon slows down\nto the speed of thought.",
    "Quiet hum of {t},\neverything else can wait now.\nOne breath. Then the next.",
    "Late night, only {t}:\na small light in a big dark,\nstill enough to see.",
]

_CHARACTERS = ["a sleep-deprived student", "a retired astronaut", "a cat who can read",
               "a delivery driver with a secret", "a robot learning to lie", "a girl who collects maps",
               "an AI that wanted a day off", "a chef who lost his sense of taste"]
_PLACES = ["a city where it never stops raining", "the last train of the night", "a library open only at 3am",
           "a tiny island with one phone signal", "an abandoned arcade", "a rooftop above a sleeping city"]
_TWISTS = ["it had been the narrator all along", "the map was a map of their own memories",
           "the stranger was them, ten years older", "the message had been sent from tomorrow",
           "nobody else could see the door", "the whole thing had been a test — and they'd passed"]

_SUFFIXES = ["ly", "ify", "io", "hub", "nest", "forge", "loop", "verse", "lab", "kit", "flow", "base",
             "nova", "mint", "wave", "spark"]
_PREFIXES = ["get", "try", "neo", "omni", "hyper", "go", "mega", "true", "next", "bright"]
_FILLER = frozenset("name names idea ideas suggest suggestions help come call should what give for my "
                    "new some good cool app project startup brand company title titles write".split())

_IDEA_TEMPLATES = [
    "Do a 7-day {t} challenge — one tiny thing a day, posted somewhere public.",
    "Mix {t} with something you already love and see what falls out.",
    "Teach {t} to someone in five minutes — explaining it is the fastest way to learn it.",
    "Make the smallest possible {t} thing in one hour. Ugly is allowed.",
    "Find the most annoying part of {t} and build or write a fix for it.",
    "{T}, but for a completely different audience — kids, grandparents, gamers.",
    "Collect ten examples of great {t} and steal one trick from each.",
    "Turn {t} into a game with points, a timer, or a rival.",
]

# A modest built-in catalogue. Each item: (title, tags). Picked by overlap with
# what the user likes; falls back to well-loved picks.
CATALOGUE: dict[str, list[tuple[str, tuple[str, ...]]]] = {
    "movie": [("Interstellar", ("space", "science", "sci-fi", "emotional")),
              ("Spirited Away", ("anime", "fantasy", "art")),
              ("The Social Network", ("coding", "startup", "tech", "drama")),
              ("Whiplash", ("music", "drums", "intense")),
              ("Inception", ("sci-fi", "puzzle", "action")),
              ("Ratatouille", ("cooking", "food", "feel-good", "animation")),
              ("The Martian", ("space", "science", "funny")),
              ("Into the Spider-Verse", ("animation", "art", "action", "comics")),
              ("Free Solo", ("outdoors", "climbing", "documentary", "fitness")),
              ("The Grand Budapest Hotel", ("funny", "art", "quirky"))],
    "book": [("Atomic Habits", ("productivity", "habits", "self-improvement")),
             ("Project Hail Mary", ("space", "science", "sci-fi", "funny")),
             ("The Hobbit", ("fantasy", "adventure")),
             ("Sapiens", ("history", "science")),
             ("Deep Work", ("productivity", "focus", "work")),
             ("The Pragmatic Programmer", ("coding", "programming")),
             ("Born a Crime", ("funny", "memoir")),
             ("Dune", ("sci-fi", "epic"))],
    "game": [("Hades", ("action", "roguelike", "gaming")),
             ("Stardew Valley", ("cosy", "farming", "chill")),
             ("Celeste", ("platformer", "hard", "music")),
             ("Portal 2", ("puzzle", "funny", "co-op")),
             ("Outer Wilds", ("space", "mystery", "exploration")),
             ("Minecraft", ("building", "creative", "co-op")),
             ("Chess (on lichess)", ("chess", "strategy", "free"))],
    "show": [("Breaking Bad", ("drama", "crime", "chemistry")),
             ("The Office", ("funny", "comedy", "chill")),
             ("Arcane", ("animation", "gaming", "art", "action")),
             ("Planet Earth", ("nature", "documentary", "outdoors")),
             ("Silicon Valley", ("coding", "startup", "funny")),
             ("Dark", ("sci-fi", "mystery", "time travel"))],
    "anime": [("Fullmetal Alchemist: Brotherhood", ("action", "story")),
              ("Haikyuu!!", ("sports", "fitness", "feel-good")),
              ("Your Name", ("romance", "emotional", "art")),
              ("Death Note", ("mystery", "psychological")),
              ("Mob Psycho 100", ("funny", "action"))],
    "podcast": [("Lex Fridman Podcast", ("tech", "science", "long")),
                ("Huberman Lab", ("fitness", "science", "health")),
                ("Darknet Diaries", ("coding", "security", "stories")),
                ("Song Exploder", ("music", "stories"))],
    "recipe": [("a proper omelette — 3 eggs, butter, low heat, don't rush it", ("cooking", "quick")),
               ("one-pan garlic pasta", ("cooking", "quick", "vegetarian")),
               ("chickpea curry with rice", ("cooking", "vegetarian", "vegan")),
               ("loaded nachos for one", ("cooking", "snack"))],
}
CATALOGUE["film"] = CATALOGUE["movie"]
CATALOGUE["series"] = CATALOGUE["show"]
CATALOGUE["song"] = [("Bohemian Rhapsody — Queen", ("rock", "classic")),
                     ("Blinding Lights — The Weeknd", ("pop",)),
                     ("Clair de Lune — Debussy", ("classical", "calm", "focus")),
                     ("Lose Yourself — Eminem", ("rap", "motivation", "gym"))]
CATALOGUE["album"] = [("Random Access Memories — Daft Punk", ("electronic",)),
                      ("To Pimp a Butterfly — Kendrick Lamar", ("rap",)),
                      ("Rumours — Fleetwood Mac", ("rock", "classic"))]


def topic_of(text: str, drop: frozenset[str] = _FILLER) -> str:
    m = re.search(r"\b(?:about|on|for|called|named|of)\s+(.+?)[.?!]*$", normalize(text))
    if m:
        topic = re.sub(r"^(?:a |an |the |my )", "", m.group(1)).strip()
        if topic:
            return topic
    words = [w for w in content_words(text) if w not in drop]
    return " ".join(words[-3:]) if words else ""


def joke(seed: int, avoid: str = "") -> str:
    for i in range(len(JOKES)):
        j = JOKES[(seed + i) % len(JOKES)]
        if j[:30] not in avoid:
            return j
    return JOKES[seed % len(JOKES)]


def poem(topic: str, seed: int, haiku: bool = False) -> str:
    t = topic or "this moment"
    bank = _HAIKU if haiku else _POEMS
    tpl = bank[seed % len(bank)]
    return tpl.format(t=t, T=t[:1].upper() + t[1:])


def story(topic: str, seed: int) -> str:
    who = _CHARACTERS[seed % len(_CHARACTERS)]
    where = _PLACES[(seed // 3) % len(_PLACES)]
    twist = _TWISTS[(seed // 7) % len(_TWISTS)]
    thing = topic or "a message nobody else could read"
    return (f"There once was {who}, stuck in {where}. Every night they noticed {thing} — "
            f"small at first, then impossible to ignore.\n\n"
            f"They tried to explain it to people. Nobody believed them, so they followed it alone, "
            f"past the point where turning back was easy.\n\n"
            f"At the end, it all clicked: {twist}. They laughed, for the first time in a long time, "
            f"and went home a different person.")


def names(topic: str, seed: int, count: int = 8) -> list[str]:
    words = [w for w in content_words(topic) if w not in _FILLER] or ["nova"]
    stems = [re.sub(r"(?:ing|er|s)$", "", w) or w for w in words][:3]
    out: list[str] = []
    i = seed
    while len(out) < count and i < seed + 200:
        stem_ = stems[i % len(stems)]
        if i % 3 == 0:
            cand = _PREFIXES[(i // 3) % len(_PREFIXES)] + stem_
        else:
            suffix = _SUFFIXES[i % len(_SUFFIXES)]
            cand = stem_ + suffix if not stem_.endswith(suffix[0]) else stem_ + suffix[1:]
        cand = cand[:1].upper() + cand[1:]
        if cand not in out and 3 < len(cand) <= 14:
            out.append(cand)
        i += 1
    return out


def ideas(topic: str, seed: int, count: int = 5) -> list[str]:
    t = topic or "something new"
    picks = [_IDEA_TEMPLATES[(seed + k) % len(_IDEA_TEMPLATES)] for k in range(count)]
    return [p.format(t=t, T=t[:1].upper() + t[1:]) for p in picks]


def recommend(kind: str, likes: list[str], avoid_text: str = "", count: int = 3) -> list[str]:
    items = CATALOGUE.get(kind) or CATALOGUE["movie"]
    like_words = {w for v in likes for w in normalize(v).split()}

    def score(item):
        title, tags = item
        tag_words = {w for t in tags for w in t.split()}
        return (-len(tag_words & like_words), items.index(item))

    ranked = [t for t, _ in sorted(items, key=score) if t not in avoid_text]
    return ranked[:count] or [t for t, _ in items[:count]]
