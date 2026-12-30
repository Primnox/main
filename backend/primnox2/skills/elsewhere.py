"""Skills written for another assistant, made to work in Primnox.

Of the 214 skills in the six best-known collections (2026-12-30), Primnox refused 92: 61 for having scripts, 24 only for
naming sub-agents, which Code sessions have had all along, the rest for tool names. None of that is a reason. The author's text
stays as it is, and what its words are called here is said above it, for the chat or the Code session it is read in, since
the two have different tools. `reason()` is what is left that can't work.
"""
from __future__ import annotations

import re
from pathlib import Path

CODE_SUFFIXES = {".py", ".js", ".ts", ".mjs", ".cjs", ".sh", ".ps1", ".bat", ".rb", ".go", ".rs", ".tsx", ".jsx", ".pl", ".lua"}
# What nobody can read before saying yes to it.
PACKED = {".gz", ".tgz", ".zip", ".tar", ".7z", ".rar", ".xz", ".bz2", ".exe", ".dll", ".so", ".dylib", ".msi", ".whl", ".jar", ".pyc", ".pyd",
          ".node", ".wasm", ".bin", ".class", ".com", ".scr", ".lnk"}

CONNECTOR = "a connector Primnox doesn't have"
ITS_PLUGIN = "files from the plugin it is a part of (in a Code session, /plugins adds the whole plugin)"
UNREADABLE = "a packed file, which nobody can read before adding it"


def _named(*names: str) -> re.Pattern:
    """A tool by a name that is also an ordinary word: `Read`, the Read tool, Task(…)."""
    one = "|".join(names)
    return re.compile(rf"`(?:{one})`|\b(?:{one})(?=\s+tools?\b)|\b(?:{one})\((?=[\w\"'{{])")


# What it is called there; where the text says so; what does that in a Code session; what does it in a chat.
_WORDS: list[tuple[str, re.Pattern, str, str]] = [
    ("Bash", re.compile(r"\bBash\b|```(?:bash|sh|shell|zsh)\b"), "code_run, which is PowerShell: write its commands that way",
     "run_python, or run_shell. Both are a sandbox: no internet, and none of the user's files"),
    ("Read", _named("Read"), "code_read", "read_asset for what the user attached, read_file for their folders"),
    ("Write", _named("Write"), "code_write", "artifact_create for a page or document, or a file written by run_python"),
    ("Edit", re.compile(_named("Edit").pattern + r"|\bMultiEdit\b|\bNotebookEdit\b"), "code_edit", "artifact_update"),
    ("Glob", _named("Glob", "LS"), "code_list", "list_folder or search_files"),
    ("Grep", _named("Grep"), "code_search", "search_files"),
    ("TodoWrite", re.compile(r"\bTodo(?:Write|Read)\b|\bTask(?:Create|Update|List)\b"), "code_plan", "a short list in your reply"),
    ("WebFetch", re.compile(r"\bWebFetch\b"), "fetch_url", "fetch_url"),
    ("WebSearch", re.compile(r"\bWebSearch\b"), "web_search", "web_search"),
    ("AskUserQuestion", re.compile(r"\bAskUserQuestion\b"), "ask_user", "ask_user"),
    ("a skill of its collection", re.compile(_named("Skill").pattern + r"|\b[a-z][\w-]{2,40}:[a-z][\w-]{2,60}\s+skill\b|\bsuperpowers:[a-z]"),
     "read_skill, if Primnox has it; without it, go on", "read_skill, if Primnox has it; without it, go on"),
    ("a sub-agent (Task, Agent)", re.compile(r"\bsub-?agents?\b|" + _named("Task", "Agent").pattern, re.I),
     "code_agent, up to three at once. They look and report; what changes files you do yourself, one part after another",
     "you, one part after another: a chat has no helpers"),
]
# Where the author's text says "this skill's folder".
_FOLDER = re.compile(r"\$\{?CLAUDE_SKILL_DIR\}?|\{baseDir\}|<(?:absolute-)?skill[-_ ](?:directory|dir|path|folder)>", re.I)
_PLUGIN = re.compile(r"\$\{?CLAUDE_PLUGIN_ROOT\}?(?P<rest>(?:/[\w.-]+)*)")
_UP = re.compile(r"(?<![\w.])(?:\{baseDir\}/)?(?:\.\./){1,4}[\w./-]{1,120}\.(?:py|sh|js|ts|mjs)\b")


def scripts(files: "list[str] | None") -> list[str]:
    return [f for f in files or [] if Path(f).suffix.lower() in CODE_SUFFIXES]


def _in_the_plugin(body: str, folder: str) -> bool:
    """Its text sends the reader to files beside or above its own folder."""
    own = f"/skills/{folder.rsplit('/', 1)[-1]}"
    return bool(_UP.search(body)) or any(m["rest"] and m["rest"] != own and not m["rest"].startswith(own + "/") for m in _PLUGIN.finditer(body))


def reason(body: str, files: "list[str] | None" = None, folder: str = "") -> list[str]:
    """Why this skill can't work in Primnox; empty when it can. `files` are its folder's other files."""
    body, why = body or "", []
    if re.search(r"\bmcp__\w+", body):
        why.append(CONNECTOR)
    if _in_the_plugin(body, folder):
        why.append(ITS_PLUGIN)
    if any(Path(f).suffix.lower() in PACKED for f in files or []):
        why.append(UNREADABLE)
    return why


def note(body: str, files: "list[str]", *, code: bool, folder: "Path | None" = None) -> str:
    """What the other assistant's words in `body` are called here. Empty when it has none."""
    lines = [f"- {name}: {here if code else there}." for name, said, here, there in _WORDS if said.search(body or "")]
    own = scripts(files)
    if own and code and folder is not None:
        lines.append(f"- its scripts: they are in {folder}. Run one from there with code_run (the user is asked), and write results into the project, never beside it.")
    elif own:
        lines.append("- its scripts: they run only in a Code session. Here, read the one you need with read_skill and do the same work with "
                     "run_python. If that can't be done, say that it needs a Code session.")
    return "[Written for another assistant. What it calls each thing, and what that is here:\n" + "\n".join(lines) + "]\n\n" if lines else ""


def placed(body: str, folder: "Path | None") -> str:
    """`body` with the real folder where it says "this skill's folder"."""
    if folder is None:
        return body
    body = _FOLDER.sub(lambda _m: str(folder), body)
    own = f"/skills/{folder.name}"
    return _PLUGIN.sub(lambda m: str(folder) + m["rest"][len(own):] if m["rest"].startswith(own) else m[0], body)
