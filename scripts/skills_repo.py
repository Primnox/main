"""Writes Primnox's public skill collection: the skills made from other people's, in the form any assistant reads.

    python scripts/skills_repo.py <folder>

The skills live in `backend/primnox2/skills` and come with the app. Anthropic keeps its own in a public repository besides,
where people read them, take them and mend them; this writes ours the same way. Change a skill here in the app's folder and run
this again: the collection is never edited by hand.

Only the ones in `SHARED` go. The rest of the app is under another licence, and these eight are under the one they came with.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
SKILLS = HERE / "backend/primnox2/skills"
SHARED = {"find-the-cause": "MIT", "tests-first": "MIT", "make-it-faster": "MIT", "accessibility-check": "MIT", "question-my-plan": "MIT",
          "write-an-article": "MIT", "try-the-app": "Apache-2.0", "mcp-server": "Apache-2.0"}

# What Primnox's tools are elsewhere, said only in a skill that names one.
ELSEWHERE = {
    "code_browser": "`code_browser` and `code_page` open a page and use it: take your own browser tool, or Playwright",
    "code_run": "`code_run`, `code_output` and `code_stop` start a command, read it and stop it: take your shell",
    "ask_user": "`ask_user` asks one question with choices: take your own question tool, or ask in the chat",
    "run_python": "`run_python` runs Python in a sandbox",
    "/mcp": "`/mcp` is where Primnox shows its servers",
}


def read(name: str) -> tuple[dict[str, str], str]:
    head, body = re.match(r"---\n(.*?)\n---\n(.*)", (SKILLS / name / "SKILL.md").read_text(encoding="utf-8"), re.S).groups()
    return dict((k.strip(), v.strip()) for k, _, v in (line.partition(":") for line in head.splitlines())), body.strip()


def shared(name: str) -> str:
    """One SKILL.md with the fields the open format has. The words that bring it in go into the description: other
    assistants choose by that alone, and Primnox takes them from there too."""
    fields, body = read(name)
    words = [w.strip() for w in fields["triggers"].split(",")][:8]
    said = fields["description"].rstrip(".")
    description = f"{said[:1].upper()}{said[1:]}. Use when the user says something like " + ", ".join(f"'{w}'" for w in words) + "."
    named = [say for tool, say in ELSEWHERE.items() if f"`{tool}`" in body]
    if named:
        *text, credit = body.split("\n\n")
        body = "\n\n".join([*text, "**Not in Primnox?** " + ". ".join(named) + ".", credit])
    return f"---\nname: {name}\ndescription: {json.dumps(description, ensure_ascii=False)}\nlicense: {SHARED[name]}, in LICENSE.txt\n---\n\n{body}\n"


def readme() -> str:
    rows = "\n".join(f"| [`{n}`](skills/{n}/SKILL.md) | {(d := read(n)[0]['description'].rstrip('.'))[:1].upper() + d[1:]} | {read(n)[1].splitlines()[-1].strip('*').removeprefix('Built on ')} |"
                     for n in SHARED)
    return f"""# Primnox skills

Skills for AI assistants: short pages of instructions that are read when a task needs them.

They began as good skills by other people. We put together what several of them said about the same thing, took out what repeats,
wrote it in plain words, and kept each under two pages, so that a small model on your own computer can follow it too.

| Skill | For | Built on |
|---|---|---|
{rows}

## Use them

**In Primnox** they are built in. Ask for what you want, and the one that fits is read.

**In Claude Code:**

```
/plugin marketplace add Primnox/skills
/plugin install primnox-skills@primnox
```

**Anywhere else** that reads `SKILL.md`: copy the folder you want into its skills folder.

There are no scripts in them. Nothing runs by being added.

## Licences

Each folder has its own `LICENSE.txt`, the one the original came with: MIT for six, Apache 2.0 for `try-the-app` and `mcp-server`. Our changes are
under the same one. The names of the people whose work it was stand at the end of each skill.

## Something wrong or missing?

Open an issue and say what you asked, what the assistant did and what it should have done. That helps more than a rewrite.

The files here are written from [Primnox](https://github.com/Primnox/main) by `scripts/skills_repo.py`.
"""


def write(out: Path) -> list[str]:
    for name in SHARED:
        folder = out / "skills" / name
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(shared(name), encoding="utf-8", newline="\n")
        (folder / "LICENSE.txt").write_text((SKILLS / name / "LICENSE").read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    (out / "README.md").write_text(readme(), encoding="utf-8", newline="\n")
    (out / ".claude-plugin").mkdir(exist_ok=True)
    market = {"name": "primnox", "owner": {"name": "Primnox"}, "metadata": {"description": "Skills from Primnox, built on other people's best"},
              "plugins": [{"name": "primnox-skills", "description": "Finding a bug's cause, tests first, speed, accessibility, trying an app, "
                           "questioning a plan, articles, and MCP servers", "source": "./", "strict": False, "skills": [f"./skills/{n}" for n in SHARED]}]}
    (out / ".claude-plugin/marketplace.json").write_text(json.dumps(market, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return list(SHARED)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Which folder? python scripts/skills_repo.py ../skills")
    print("wrote", ", ".join(write(Path(sys.argv[1]).resolve())))
