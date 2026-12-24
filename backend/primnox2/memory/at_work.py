"""What a Code session gets to see of what is remembered.

A chat goes to a hosted model through the Privacy Mirror. A Code session doesn't: it was slow there, and took words of code
for people (the owner's decision, 2026-12-22). Its prompt held the same memory as a chat's all the same, so "fix the bug in
f()" sent the break-up, the allergy, the weight and "evenings are hard" along, as they were written (2026-12-24). None of
that helps with a bug.

So there: how they work and what with, and whoever or whatever their own message is about. The rest is one call of
`recall_memory` away, and the prompt says that it is there.
"""
from __future__ import annotations

import re

from ..cognition import side_by_side, topics
from . import kept_out, leave_alone, never_save

# ── what it is about ─────────────────────────────────────────────────────────
_TOPICS = frozenset({"language", "editor", "database", "queue", "project", "theme", "notes", "standup"})
_ABOUT_CODE = re.compile(
    r"\b(?:javascript|typescript|golang|kotlin|php|haskell|clojure|sql|html|css|sass|react|vue|svelte|angular|next\.?js|node(?:\.?js)?|deno|npm|pnpm|yarn|pip|poetry|cargo|tailwind|django|flask|fastapi|laravel|"
    r"git|github|gitlab|bitbucket|commit messages?|commits|pull requests?|rebas\w+|feature branch\w*|branch names?|docker|kubernetes|k8s|aws|azure|gcp|vercel|netlify|supabase|firebase|"
    r"postgres(?:ql)?|mysql|sqlite|mongo(?:db)?|redis|linux|ubuntu|debian|fedora|mac ?os|macbook|wsl|powershell|bash|zsh|gpu|rtx|cuda|vs ?code|neovim|vim|emacs|intellij|pycharm|"
    r"cod(?:e|es|ing|er)|program(?:s|mer|ming)|software|front-?end|back-?end|full-?stack|devops|sysadmin|developer|machine learning|apis?|repos?(?:itory|itories)?|codebase|refactor\w*|debug\w*|type hints?|docstrings?|"
    r"camel ?case|snake_?case|semicolons?|indent\w*|lint\w*|eslint|prettier|ruff|unit tests?|tdd|pytest|jest|vitest|dark mode|light mode|side project|fonts?|colou?r (?:scheme|palette)s?)\b"
    r"|\bwindows (?:\d+|pc|laptop|machine)\b|\b(?:uses?|on|runs?|prefers?|switched to) (?-i:Windows)\b|\btabs (?:over|not|instead of|for)\b|\bspaces (?:over|not|instead of)\b|\btests? (?:first|before)\b|\b(?:home|web|dev|own|linux) servers?\b"
    r"|\b(?:builds?|building|writes?|writing|develops?|developing|makes?|making|maintains?|runs?|working on|works on|ships?|shipping) (?:[\w-]+ ){0,4}?(?:apps?|websites?|sites?|bots?|librar(?:y|ies)|extensions?|plugins?|tools?|games?)\b"
    r"|\b(?:ui|ux|web|product) designer\b", re.I)
# How they want to be worked with.
_ANSWERS = re.compile(
    r"\b(?:prefers?|wants?|likes?|hates?|dislikes?|asks?|asked|does(?:n['’]?t| not) (?:want|like|need)|never|always)\b.*\b(?:answers?|repl(?:y|ies)|respon(?:se|ses|d)|explanations?|explain\w*|examples?|summar(?:y|ies)|step by step|bullet\w*|"
    r"emojis?|comments?|detail(?:s|ed)?|plan first|asked (?:before|first)|(?:before|without) (?:changing|editing|running|deleting|committing|pushing|asking)|spelling|naming|in english)\b", re.I)
# Theirs, and nobody's business at work.
_LIFE = re.compile(
    rf"\b(?:{'|'.join(sorted(leave_alone.KIN, key=len, reverse=True))}|parents?|(?<!font )family|friends?|spouse|girl|guy|married|marriage|wedding|engaged|(?:is|still|newly|now) single|divorc\w*|dating|relationship|broke up|pregnan\w*|baby|"
    r"died|death|funeral|allerg\w*|diabet\w*|asthma\w*|doctor|hospital|therap\w*|medic\w*|surger\w*|sick\w*|ill|illness|cancer|depress\w*|anxi\w*|weighs?|(?<!font )weight|\d+ ?(?:kg|kilos|lbs|pounds)|salary|earns?|rent|loans?|debts?|"
    r"owes?|savings|religio\w*|church|mosque|temple|hindu|muslim|christian|sikh|jewish|pray\w*|votes?|(?:home|postal|street) address|phone number|birthday|born|years? old|lives? (?:in|at|with|alone)|laid off|fired|resign\w*|interview)\b", re.I)


def bears_on_work(fact: str) -> bool:
    """Has this to do with how they work at a computer? In doubt it hasn't."""
    if _LIFE.search(fact) or side_by_side.somebody(fact) or topics.is_safety(fact) or never_save.sensitive_topic(fact):
        return False
    return topics.topic_of(fact) in _TOPICS or _ABOUT_CODE.search(fact) is not None or _ANSWERS.search(fact) is not None


# ── what the message is about ────────────────────────────────────────────────
_MY = re.compile(r"\bmy ((?:[^\W\d_]+['’]?s? ){0,2}?[^\W\d_]+)", re.I)
_MY_NAME = re.compile(r"\b(?:my (?:own |full |first |last )?name|who (?:am i|i am)|copyright|licen[cs]e|author)\b", re.I)
# Words of the work itself: "my app crashes" is not about the dating app they met on.
_THE_WORK = frozenset("""app apps page pages site sites website code project projects file files folder function repo branch test tests build server laptop pc computer phone screen button form table database query script bot game tool tools class
    component api key keys token password account email user users team client customer data model image images font text list menu link url version package module library terminal editor browser""".split())
# Names that are also something one types all day. "Swift build fails" had brought up the red Swift, and "start the dev server"
# the roommate Dev. These count where somebody is spoken of: "dev's birthday".
_CODE_TOO = frozenset("""dev ram max min mark page art kit jade pip dart jasmine mocha chai cypress ash swift ruby python java rust scala julia crystal perl pascal ada elixir cursor helix zed sublime notion atlas go node react vue angular sass flask rails
    spring express docker git bun lynx opera safari chrome edge windows apple orange amazon meta alexa siri claude gemini mercury apollo hermes juno iris luna nova echo falcon phoenix raven maria sage bill rob pat sam tab bug pixel sky star angel
    chance grant will hope grace mint fedora arch storm robin jay jack buddy lucky shadow sunny amber pearl ivy penny basil heath cliff miles rich""".split())
_AS_SOMEBODY = r"\bmy \w+ %s\b|\b%s(?:['’]s (?:birthday|name|wedding|number|house|flat|mom|mum|dad|party|exam|present|gift)| (?:said|told|called|texted|asked|is my|was my))\b"
# Then what keeps them safe has to be there, whatever else is on the table. Not for cookies.
_COULD_HARM = re.compile(r"\b(?:eat(?:s|ing|en)?|ate|foods?|meals?|recipes?|cook(?:s|ed|ing|book)?|diets?|restaurants?|snacks?|lunch|dinner|breakfast|allerg\w*|medicines?|medication\w*|pills?|dos(?:e|age)|antibiotics?|painkillers?|ibuprofen|paracetamol|aspirin|"
                         r"\w+cillin|pharmacy|swollen|stung|peanuts?|vitamins?|supplements?|vaccin\w*|(?:can|should|could|may|what do) i (?:take|drink|have for))\b", re.I)


def bears_on_message(facts: "list[str]", said: str) -> "set[str]":
    """Of these the ones their own words are about: "put Asha's birthday on the page", "my wife's name", "my weight"."""
    if not (said or "").strip() or not facts:
        return set()
    names = {n for n in kept_out.names_in(facts) & kept_out._words(said) if n not in _CODE_TOO or re.search(_AS_SOMEBODY % (re.escape(n), re.escape(n)), said, re.I)}
    people = {w for key in leave_alone.relatives(said) for w in leave_alone.words_for(key) | leave_alone.names_of(key, facts)}
    things = {key for m in _MY.finditer(said) if (key := leave_alone.topic(m.group(1))) and not set(key[1:].split()) & _THE_WORK}
    about = {w for w in names | people if len(w) > 1} | things
    return {f for f in facts if about and kept_out.about(f, about) or topics.is_safety(f) and _COULD_HARM.search(said) or _MY_NAME.search(said) and kept_out.is_their_name(f)}


MORE = ("There is more in memory about their life (people, health, home, plans). It isn't shown, as it has nothing to do with the work. "
        "Call recall_memory when they ask about themselves or somebody close to them, and before any word on food or medicine.")


def shown(rows: "list[dict]", said: str) -> "tuple[list[dict], bool]":
    """(the memories a Code session's prompt gets, is there more that it doesn't)."""
    meant = bears_on_message([r["text"] for r in rows], said)
    kept = [r for r in rows if r["text"] in meant or bears_on_work(r["text"])]
    return kept, len(kept) < len(rows)
