"""Writes the reference pages that come from the backend's own code, so they cannot say
something the code doesn't. Run from anywhere:  python documentation/reference.py

Pages written: tools, tuning, http-api, environment, skills. build.mjs writes the ones
that come from the frontend (commands, shortcuts, settings).
"""
from __future__ import annotations

import ast
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent / "backend"
OUT = HERE / "pages"
sys.path[:0] = [str(BACKEND), str(HERE)]
os.environ.setdefault("PRIMNOX2_HOME", tempfile.mkdtemp(prefix="primnox-docs-"))   # never the person's own data

NOTE = "<!-- Written by documentation/reference.py from the code. Change the code, not this page. -->\n"


def cell(text: object) -> str:
    return " ".join(str(text).split()).replace("|", "\\|").replace("<", "&lt;")


def first_sentence(text: str, limit: int = 220) -> str:
    text = " ".join((text or "").split())
    m = re.match(r"(.+?[.!?])(?:\s|$)", text)
    said = m.group(1) if m else text
    return said if len(said) <= limit else said[:limit].rsplit(" ", 1)[0] + "…"


def write(name: str, title: str, lead: str, body: str) -> None:
    (OUT / f"{name}.md").write_text(f"---\ntitle: {title}\nlead: {lead}\n---\n{NOTE}\n{body.strip()}\n",
                                    encoding="utf-8", newline="\n")
    print("wrote", name)


def tools() -> None:
    import primnox2.app  # noqa: F401 - registers every tool
    from primnox2.tools.registry import all_specs
    from tool_words import TOOLS
    specs = {s.name: s for s in all_specs()}
    said = {n for rows in TOOLS.values() for n in rows}
    if said != set(specs):
        raise SystemExit(f"tool_words.py: needs words for {sorted(set(specs) - said)}; gone: {sorted(said - set(specs))}")
    total = len(specs)
    parts: list[str] = []
    for title, rows in TOOLS.items():
        parts.append(f"## {title}\n\n| Tool | What it does | Takes | Asks |\n|---|---|---|---|")
        for name, words in rows.items():
            s = specs[name]
            takes = ", ".join(f"`{k}`" + ("" if v.get("required") else "?") for k, v in s.parameters.items()) or "nothing"
            asks = "every time" if s.always_ask else "on some sites" if s.asks is not None else "when set to" if s.danger != "low" or s.manifest is not None else "no"
            parts.append(f"| `{name}` | {words} | {takes} | {asks} |")
        parts.append("")
    body = (f"Primnox has {total} tools on Windows. The model asks for one, the app checks the request, asks you if it has "
            "to, runs it and hands back the result.\n\nUnder **Takes**, a `?` marks what can be left out. Under **Asks**: "
            "*every time* can't be switched off in Settings; *when set to* follows **Settings › Advanced › Permissions**; *on some sites* asks "
            "[where the page isn't on your computer](code-permissions.html), and can't be switched off either; *no* "
            "only reads, or changes something inside Primnox that you can undo.\n\n:::note\nIn a "
            "[Code session](code-permissions.html) the session's mode and the project's rules decide for the `code_` tools. "
            "Tools an [MCP server](mcp.html) adds are named `mcp__server__tool`.\n:::\n\n" + "\n".join(parts))
    write("tools", "Tools", "Everything the model can ask Primnox to do, and which of it asks you first.", body)


def tuning() -> None:
    from primnox2.settings.tunables import REGISTRY
    groups: dict[str, list] = {}
    for t in REGISTRY.values():
        groups.setdefault(t.key.split(".")[0], []).append(t)
    parts = [f"There are {len(REGISTRY)}. Change them in **Settings › Advanced › Tuning**, or with an environment variable, "
             "which wins over what is set in the app. The variable's name is the key in capitals with `PRIMNOX2_` in front: "
             "`context.compact_at` is `PRIMNOX2_CONTEXT_COMPACT_AT`.\n"]
    for name, rows in groups.items():
        parts.append(f"## {name}\n\n| Key | Default | Range | What it is, and what moving it costs |\n|---|---|---|---|")
        for t in rows:
            parts.append(f"| `{t.key}` | {t.default} | {t.minimum} to {t.maximum} | **{cell(t.summary)}** {cell(t.cost)} |")
        parts.append("")
    write("tuning", "Tuning", "Every number in Primnox you can change, with what it costs to move it.", "\n".join(parts))


def http_api() -> None:
    rows: dict[str, list[tuple[str, str, str]]] = {}
    for file in sorted(BACKEND.glob("primnox2/**/*.py")):
        tree = ast.parse(file.read_text(encoding="utf-8-sig"))
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for d in fn.decorator_list:
                if (isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.args
                        and d.func.attr in {"get", "post", "put", "patch", "delete", "websocket"}
                        and isinstance(d.func.value, ast.Name) and d.func.value.id in {"app", "router"}
                        and isinstance(d.args[0], ast.Constant)):
                    path = str(d.args[0].value)
                    group = path.strip("/").split("/")[0] or "root"
                    method = "WS" if d.func.attr == "websocket" else d.func.attr.upper()
                    said = first_sentence(ast.get_docstring(fn) or fn.name.replace("_", " ").capitalize() + ".", 200)
                    rows.setdefault(group, []).append((path, method, said))
    total = sum(len(v) for v in rows.values())
    parts = [f"The backend answers on `http://127.0.0.1:4109` and nowhere else. These are its {total} routes, read from the "
             "source.\n\n:::warning\nThis is how the app talks to its own engine, not a public API: routes change between "
             "versions without notice. The installed app's engine answers only a request that carries "
             "the key the app made when it started, in `X-Primnox-Key`; `/health` is open to all. One you started with "
             "`python run.py` has no key, and then a request that changes something must come from an origin Primnox knows, "
             "or with none at all.\n:::\n\nErrors come back as `{\"detail\": \"a sentence "
             "for a person\"}`. Replies stream over the socket at `/ws`: see [How a reply is made](architecture.html).\n"]
    for group in sorted(rows):
        parts.append(f"## {group}\n\n| Route | What it does |\n|---|---|")
        for path, method, said in sorted(rows[group]):
            parts.append(f"| `{method}` `{path}` | {cell(said)} |")
        parts.append("")
    write("http-api", "HTTP API", "Every route the local engine answers.", "\n".join(parts))


# The variables worth setting, in words; the check below makes sure each is still read.
ENV = [
    ("Where things are", [
        ("PRIMNOX2_HOME", "The data folder. Default: `Documents/Primnox2` in your user folder."),
        ("PRIMNOX2_MODELS", "Where the models that search memory and hear videos are kept. Default: `Primnox2\\models` in your local app data."),
        ("PRIMNOX2_PORT", "The port of the installed app's engine. The app itself expects 4109."),
        ("PRIMNOX_URL", "Where the [terminal client](cli.html) looks for the engine."),
        ("PRIMNOX_SAVE_DIR", "Where the terminal client saves files Primnox makes."),
    ]),
    ("The model", [
        ("PRIMNOX_PROVIDER", "`echo` answers with a built-in stand-in: no network, no key."),
        ("PRIMNOX_BASE_URL", "The address of the model service. Together with `PRIMNOX_MODEL` it wins over Settings."),
        ("PRIMNOX_MODEL", "The model's name."),
        ("PRIMNOX_API_KEY", "The key for that service."),
        ("PRIMNOX_API_TYPE", "`openai` (the default) or `anthropic`."),
        ("PRIMNOX_REPLY_TIMEOUT_S", "How long to wait for a model to start answering."),
        ("PRIMNOX2_CHAT_EFFORT", "How hard the model thinks in chats."),
    ]),
    ("Safety", [
        ("PRIMNOX2_AUTO_APPROVE", "What runs without asking: `all`, `safe` or `off`. Tools that always ask still ask."),
        ("PRIMNOX2_ALLOW_UNSANDBOXED", "`1` lets code run where no sandbox is available. Off, it is refused."),
        ("PRIMNOX2_PRIVACY_MIRROR", "Whether personal details are swapped out before a request leaves: `on` or `off`, which it is by itself."),
    ]),
    ("For finding faults", [
        ("PRIMNOX2_TRACE", "`1` keeps a trace of every turn on disk, with what was sent to the model."),
        ("PRIMNOX_COMPUTER_BACKEND", "Which way desktop control reads windows."),
    ]),
    ("Remote control", [
        ("PRIMNOX2_REMOTE_SERVER", "The Primnox Web server whose relay remote control connects to. For testing a relay of your own."),
        ("PRIMNOX2_REMOTE_LOCAL", "Where the relayed requests are sent on this PC. Default: `http://127.0.0.1:4109`."),
    ]),
    ("Set by Primnox for hooks and plugins", [
        ("PRIMNOX_PROJECT_DIR", "The session's folder. `CLAUDE_PROJECT_DIR` holds the same."),
        ("PRIMNOX_PLUGIN_ROOT", "The plugin's folder, in its hooks and servers."),
    ]),
]


def environment() -> None:
    source = "\n".join(p.read_text(encoding="utf-8-sig", errors="replace") for p in BACKEND.glob("**/*.py")
                       if "tests" not in p.parts and "venv" not in p.parts)
    parts = ["Set these before Primnox starts. Every [tuning](tuning.html) number can be set this way as well.\n"]
    for title, rows in ENV:
        parts.append(f"## {title}\n\n| Variable | What it does |\n|---|---|")
        for name, said in rows:
            key = name.removeprefix("PRIMNOX2_").lower().replace("_", ".", 1)
            if name not in source and key not in source:
                raise SystemExit(f"{name} is documented but nothing reads it any more.")
            parts.append(f"| `{name}` | {said} |")
        parts.append("")
    write("environment", "Environment variables", "What you can set outside the app.", "\n".join(parts))


def looks() -> str:
    """The cards of the standout-looks skill, each with the words that bring it in."""
    rows = []
    for file in sorted((BACKEND / "primnox2/skills/standout-looks/cards").glob("*.md")):
        _, head, body = file.read_text(encoding="utf-8").split("---", 2)
        title = re.search(r"^# [\w/-]+: (.+)$", body, re.M)[1]
        said = re.search(r"^triggers:\s*(.+)$", head, re.M)[1].split(",")
        repo = re.search(r"github\.com/([\w.-]+/[\w.-]*\w)", body)[1]
        rows.append(f"| `{file.stem}` | {cell(title[:1].upper() + title[1:])} | {cell(', '.join(f'“{t.strip()}”' for t in said[:3]))} | [{repo}](https://github.com/{repo}) |")
    return "\n".join(["| Look | What it is | Say things like | Built on the ideas of |", "|---|---|---|---|"] + rows)


def skills() -> None:
    rows = []
    for file in sorted((BACKEND / "primnox2/skills").glob("*/SKILL.md")):
        head = file.read_text(encoding="utf-8-sig").split("---")[1]
        get = lambda k: (re.search(rf"^{k}:\s*(.+)$", head, re.M) or [None, ""])[1].strip()
        said = get("description")
        triggers = ", ".join(f"“{t.strip()}”" for t in get("triggers").split(",")[:3])
        rows.append(f"| `{get('name')}` | {cell(said[:1].upper() + said[1:])} | {cell(triggers)} |")
    others = json.loads((BACKEND / "primnox2/skills/others/index.json").read_text(encoding="utf-8"))["collections"]
    count = sum(len(c["skills"]) for c in others)
    body = f"""A skill is a page of instructions Primnox reads when a task needs it: how to make a deck that looks right,
how to draw a lesson, what the sandbox can't reach. Only the ones your message calls for are read, so the rest cost nothing.

## Make your own

Open **Library › Skills** and say what Primnox should be good at, like "write my captions the way I talk". The model you
have chosen writes the skill. Read it, change any of it, or ask for a change in your own words, then **Save**. Nothing is
kept before that.

You can ask in a chat too: "make a skill for how I like my invoices". Primnox shows you the whole skill and asks first.

A skill you made works together with the ones below: yours says how you like an invoice, Primnox's says how to make a PDF.

Every skill has a switch and, on its tile, something to try. One that is off is never read.

## The {len(rows)} that come with Primnox

| Skill | What it's for | Read when you say things like |
|---|---|---|
""" + "\n".join(rows) + """

## Looks people remember

`standout-looks` is one skill with a card for each look. Ask for a page, an app or a poster and name the look in your own words:
"a page for my tea shop that looks drawn by hand". Primnox adds the card for it to its design rules, uses the look in one place, and
keeps the words readable, the page usable without it, and still for people who asked their computer for less motion.

In a chat everything is drawn by the page itself, with a kit Primnox writes into it. So it works offline, and in the file you get from
**Download as HTML**. The model only says what to draw, which a small one on your own PC can do too. In a Code session Primnox can install the real library, and
says whose it is and under which licence before it does. Primnox Web draws them the same way as a chat.

Some things are drawn and ready, so they come out well with any model:

- **By hand:** 66 pictures, from a loaf of bread to a bicycle. In a scroll story each line gets one, which draws itself as you scroll.
- **Pixel art:** a shop with your sign, a house, a camp, the sea, a room or a city, by day, in the evening or at night, with rain or snow.
- **Thin lines, seen from above:** a library, a house, an office, a city or a warehouse. Point at a part and it lifts and says what it is.
- **Cut open and running:** a coffee machine, an engine, a door lock, a fridge or a water tank, with a control to move and real numbers.
- **3D:** a mug, teapot, vase, bowl, bottle, candle, lamp, chair, table, camera, speaker, house, lighthouse, ring or mushroom to turn round.

A model that can't read much at once gets a shorter card: name one look, not three.

""" + looks() + """

## Skills by other people

""" + f"""{count} skills that other people wrote come with Primnox, as their authors wrote them. Most are for code: reviews, plans, refactoring, security checks,
fuzzing, smart contracts. There is nothing to download, and they work offline.

- **By themselves** when their subject comes up ("audit this Solidity contract", "there's a merge conflict"), or when Primnox looks for one that fits.
- **By name:** "use the grill-me skill on my plan".
- **To look through them:** Library › Skills, **By other people**. Type what you need, open one, read it, try it or switch it off.

Where Primnox has a skill of its own for something, that one goes first. A script that came with one runs only in a Code session, and Primnox asks each time,
in Auto mode too.

| By | Skills |
|---|---|
""" + "\n".join(f"| [{c['by']}](https://github.com/{c['repo']}) | {', '.join(s['name'] for s in c['skills'])} |" for c in others) + """

Their licences are on the [Credits](credits.html) page.

## Add one somebody else wrote

**Find more**, at the foot of Library › Skills, looks for newer or other skills in the same collections on GitHub. Have a link to another one? Paste it there, or send it in a chat: "add the skill from github.com/…".
A link counts only when it comes from you, never one from a page or a file Primnox reads. You see the whole skill before you add it, and **Remove** takes it away again.

Most are written for Claude Code. They work as they are: Primnox tells the model what each of that assistant's tools is called here, so
"the Bash tool" becomes a command and "a sub-agent" becomes a [helper](agents.html).

**Scripts.** Some skills bring small programs, for example one that recalculates a spreadsheet. You see their text before you add the skill, and adding
runs nothing. Primnox runs one only in a Code session, and asks every time, in Auto mode too. In a chat it reads the script and does the same work in its sandbox.

**What it doesn't take:** a skill with a packed file inside, which nobody can read first, and one that needs the rest of its plugin.
[Add the plugin](plugins.html) for that one.

In a Code session, a project's own skills work as commands: see [Commands and skills](code-customise.html).

## Write one by hand

A skill is a folder with a `SKILL.md`:

```markdown title="SKILL.md"
---
name: release-notes
description: writing release notes in our style
triggers: release notes, changelog entry, what's new
---

Write for someone who uses the app, not someone who builds it.
One line for each change, starting with what they can now do.
```

`triggers` are the words that bring it in. Keep them specific: a trigger as common as "write" would read the skill in
chats that have nothing to do with it.
"""
    write("skills", "Skills", "Instructions Primnox reads when a task needs them.", body)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    tools(); tuning(); http_api(); environment(); skills()
