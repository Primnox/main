"""Skills the user makes: they say what they want, the model writes it, they decide.

A skill is text the model will follow from then on, so the model only ever
returns a draft. `design` saves nothing; `save` is called with what the person
read (and perhaps changed), from the Skills page or after an approval card.

Kept beside the downloaded ones (finder.user_dir()), told apart by having no
`source`. Which skills are switched off is one small file there too, so
Primnox's own can be off without touching the files they ship in.
"""
from __future__ import annotations

import json
import re
import shutil
import time

from . import elsewhere, finder, loader

MAX_ASK = 4_000
MAX_BODY = 12_000
MAX_TRIGGERS = 12
# What every request says. One of these alone would bring the skill to every message.
_TOO_COMMON = {
    "a", "an", "and", "app", "answer", "ask", "can", "chat", "create", "do", "file", "for", "give", "good", "help",
    "how", "i", "it", "make", "me", "my", "need", "new", "please", "primnox", "question", "reply", "show", "some",
    "tell", "that", "the", "thing", "this", "to", "use", "want", "what", "why", "with", "work", "write", "you",
}

DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "description": {"type": "string"},
        "triggers": {"type": "array", "items": {"type": "string"}},
        "example": {"type": "string"},
        "instructions": {"type": "string"},
    },
    "required": ["title", "description", "triggers", "example", "instructions"],
}

SYSTEM = """You design skills for Primnox, an AI app. A skill is a page of instructions the app's model reads only \
when a message needs them. The person tells you what they want it to be good at; you write the skill.

Return one JSON object:
- title: 1 to 4 plain words, as a person would name it. No emoji.
- description: one line, under 90 characters, saying what it does for them.
- triggers: 4 to 10 short phrases people really type when they want this ("instagram caption", "caption for"). \
Lower case. Two or more words when one word would also fit other requests. In the person's own language.
- example: one message they could send to try it, with real details, not placeholders.
- instructions: the skill itself, in Markdown, 150 to 500 words.

What makes instructions good:
- Write to the model that will do the work: what to do first, what to decide, what the finished reply looks like.
- Be concrete. Numbers, order, length, tone, and one short before-and-after where taste matters.
- Keep everything the person told you about themselves and their taste, in their words. Do not invent facts about them; \
where something is missing, say what to assume and when to ask one short question.
- Say what to avoid, including what makes this kind of work look machine-made.
- Finish with two or three checks to make before replying.
- Only use what a chat can do: write, make documents, sheets, slides, pages and pictures, search the web. No scripts, \
no tools you made up, and nothing that sends data anywhere.

Write in the person's language. Plain words."""


def _line(text: object, limit: int) -> str:
    """One line, so nothing typed into a field can become another field of the file's head."""
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit].strip()


def slug(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:48].strip("-")
    # A title in Devanagari or Kannada has no letters for a file name.
    return s or f"skill-{int(time.time()) % 1_000_000}"


def clean_triggers(raw: object) -> list[str]:
    out: list[str] = []
    for t in raw if isinstance(raw, (list, tuple)) else str(raw or "").split(","):
        t = _line(str(t).replace(",", " "), 40).lower().strip(" .!?\"'")
        if len(t) >= 3 and t not in out and not all(w in _TOO_COMMON for w in t.split()):
            out.append(t)
    return out[:MAX_TRIGGERS]


def tidy(draft: dict) -> dict:
    """A draft as it would be kept. Raises ValueError with a sentence for the person."""
    body = str(draft.get("body") or draft.get("instructions") or "").replace("\r\n", "\n").strip()
    title = _line(draft.get("title"), 60)
    if not title:
        raise ValueError("Give the skill a name first.")
    if len(body) < 40:
        raise ValueError("The skill has almost no instructions yet. Say what Primnox should do, and how.")
    if len(body) > MAX_BODY:
        raise ValueError(f"The instructions are too long. Keep them under {MAX_BODY:,} characters.")
    triggers = clean_triggers(draft.get("triggers"))
    if not triggers:
        raise ValueError("Add a few words that should bring this skill in, like “caption for”.")
    return {"title": title, "description": _line(draft.get("description"), 160) or title, "triggers": triggers,
            "example": _line(draft.get("example"), 300), "body": body}


def design(ask: str, current: dict | None = None) -> dict:
    """A draft for what the person asked, or `current` changed the way they asked. Saves nothing."""
    from ..models import oneshot

    ask = (ask or "").strip()[:MAX_ASK]
    if not ask:
        raise ValueError("Say what you want Primnox to be good at.")
    messages = [{"role": "system", "content": SYSTEM}]
    if current:
        had = {k: current.get(k) for k in ("title", "description", "triggers", "example")}
        had["instructions"] = str(current.get("body") or "")[:MAX_BODY]
        messages.append({"role": "user", "content": "This is the skill so far:\n" + json.dumps(had, ensure_ascii=False)
                         + "\n\nChange it like this, and keep the rest as it is:\n" + ask})
    else:
        messages.append({"role": "user", "content": ask})
    result = oneshot.complete_json_any(messages, DRAFT_SCHEMA, max_tokens=2400)
    if not result.ok:
        if result.error in oneshot.SETUP_ERRORS:
            raise ValueError("Choose a model in Settings › Models first, then ask again.")
        raise ValueError("The model didn't manage to write that skill. Try again, or say it in a different way.")
    try:
        return tidy(result.data or {})
    except ValueError:
        raise ValueError("The model's draft came back unfinished. Try again, or say a little more about what you want.")


def _path(name: str):
    return finder.user_dir() / name / "SKILL.md"


def save(draft: dict, name: str | None = None) -> dict:
    """Keep a skill: a new one, or changes to the one called `name`."""
    d = tidy(draft)
    known = loader.all_skills(refresh=True)
    if name:
        had = known.get(name)
        if not had or not had.made:
            raise ValueError("Only skills you made can be changed.")
    else:
        base = name = slug(d["title"])
        n = 2
        # One that failed to load has a folder all the same.
        while name in known or (finder.user_dir() / name).exists():
            name = f"{base}-{n}"
            n += 1
    head = "\n".join(["---", f"name: {name}", f"title: {d['title']}", f"description: {d['description']}",
                      f"triggers: {', '.join(d['triggers'])}", f"example: {d['example']}",
                      f"made: {time.strftime('%Y-%m-%d')}", "---"])
    target = _path(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".part")
    tmp.write_text(f"{head}\n\n{d['body']}\n", encoding="utf-8")
    tmp.replace(target)
    loader.all_skills(refresh=True)
    return {"name": name, **d}


def remove(name: str) -> bool:
    had = loader.all_skills(refresh=True).get(name)
    if not had or not had.made:
        return False
    shutil.rmtree(_path(name).parent)
    switch(name, True)
    return True


def switch(name: str, on: bool) -> None:
    """Off: Primnox neither sees it in its list nor reads it. The file stays."""
    off = loader.switched_off()
    (off.discard if on else off.add)(name)
    target = finder.user_dir() / loader.OFF_FILE
    tmp = target.with_suffix(".part")
    tmp.write_text(json.dumps(sorted(off)), encoding="utf-8")
    tmp.replace(target)
    loader.all_skills(refresh=True)


# What a name made of small letters is called on the screen: "cvss-scoring" is CVSS scoring.
_CAPITALS = {w.lower().replace("-", ""): w for w in ("PR", "TDD", "API", "CI", "CD", "UI", "ADRs", "CVSS", "SARIF", "MCP", "GIF", "CLI", "YARA", "AFL++", "C++", "TON", "APK", "FP", "DWARF", "GitHub", "OSS-Fuzz", "CodeQL", "LibAFL", "libFuzzer", "ProVerif", "Python", "Lean")}


def _title(name: str) -> str:
    words = [_CAPITALS.get(w, w) for w in name.replace("aflpp", "afl++").replace("-cpp", "-c++").replace("gh-", "GitHub-").split("-")]
    return " ".join([words[0] if words[0] != words[0].lower() else words[0].capitalize(), *words[1:]])


def view(skill: loader.Skill) -> dict:
    kind = "yours" if skill.made else "others" if skill.by else "added" if skill.source else "primnox"
    return {"name": skill.name, "title": skill.title or _title(skill.name.removesuffix(f"-{skill.root.parent.name}") if skill.by and skill.root else skill.name),
            "description": skill.description, "example": skill.example, "kind": kind, "everyday": skill.quiet and not skill.code and not skill.topic, "topic": skill.topic,
            "by": skill.by, "licence": skill.licence, "on": skill.name not in loader.switched_off()}


def detail(name: str) -> dict | None:
    skill = loader.all_skills(refresh=True).get(name)
    if not skill:
        return None
    return {**view(skill), "triggers": skill.triggers, "body": skill.body, "source": skill.source or "",
            "scripts": len(elsewhere.scripts(skill.assets())) if skill.source else 0}
