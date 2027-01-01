"""What the screen says: a tool's work in words (as packages/ui toolWords.ts does in the window), modes, commands."""
from __future__ import annotations

import re
from pathlib import PureWindowsPath
from urllib.parse import urlparse

from ..said_safely import clean

MODES = {"ask": ("Asks first", "Every change to a file is shown and approved first."),
         "edits": ("Edits by itself", "Edits apply straight away. Commands still ask."),
         "auto": ("Works by itself", "Edits, commands and downloads go ahead. It still asks before deleting, sending anything out or changing things outside the project."),
         "plan": ("Only plans", "Reads the project and proposes a plan before anything changes.")}

# What it does, what it did. {x} is that argument.
_WORDS = {
    "web_search": ("Searching the web for “{query}”", "Searched the web for “{query}”"), "fetch_url": ("Reading {url}", "Read {url}"), "look_at_page": ("Looking at {url}", "Looked at {url}"),
    "run_python": ("Running Python", "Ran Python"), "run_node": ("Running JavaScript", "Ran JavaScript"), "run_shell": ("Running a command", "Ran a command"),
    "read_file": ("Reading {path}", "Read {path}"), "read_asset": ("Reading a file", "Read a file"), "search_files": ("Searching your files", "Searched your files"),
    "search_assets": ("Searching your files", "Searched your files"), "list_folder": ("Looking in {path}", "Looked in {path}"), "change_files": ("Changing files", "Changed files"),
    "remember": ("Saving to memory", "Saved to memory"), "recall_memory": ("Checking memory", "Checked memory"), "forget_memory": ("Removing a memory", "Removed a memory"),
    "recall_conversation": ("Searching this chat", "Searched this chat"), "search_past_chats": ("Searching past chats", "Searched past chats"), "session_note": ("Taking a note", "Took a note"),
    "read_skill": ("Reading the {name} skill", "Read the {name} skill"), "find_skill": ("Looking for a skill", "Looked for a skill"), "create_workspace": ("Saving “{title}”", "Saved “{title}”"),
    "update_workspace": ("Changing the document", "Changed the document"), "render_slide_json": ("Making the slides", "Made the slides"), "system_info": ("Checking this computer", "Checked this computer"),
    "ask_user": ("Waiting for your answer", "Asked you a question"), "schedule_task": ("Scheduling “{title}”", "Scheduled “{title}”"), "calendar_events": ("Checking your calendar", "Checked your calendar"),
    "gmail_search": ("Searching your email", "Searched your email"), "gmail_read": ("Reading an email", "Read an email"), "todo": ("Changing your to-dos", "Changed your to-dos"),
    "code_read": ("Reading {path}", "Read {path}"), "code_edit": ("Editing {path}", "Edited {path}"), "code_write": ("Writing {path}", "Wrote {path}"), "code_run": ("Running {command}", "Ran {command}"),
    "code_search": ("Searching the project for “{query}”", "Searched the project for “{query}”"), "code_list": ("Looking in {path}", "Looked in {path}"), "code_map": ("Getting to know the project", "Got to know the project"),
    "code_agent": ("Handing over a part of the work", "Handed over a part of the work"), "code_plan": ("Writing a plan", "Wrote a plan"), "code_check": ("Checking the project", "Checked the project"),
    "code_output": ("Reading a command’s output", "Read a command’s output"), "code_stop": ("Stopping a command", "Stopped a command"), "code_page": ("Looking at the page", "Looked at the page"),
    "code_browser": ("Using the page", "Used the page"), "code_batch": ("Doing several things at once", "Did several things at once"),
}


def one_line(text: object, longest: int) -> str:
    said = re.sub(r"\s+", " ", clean(text)).strip()
    return said if len(said) <= longest else said[: max(1, longest - 1)].rstrip() + "…"


def did(name: str, arguments: "dict | None", done: bool) -> str:
    """A step in words. One nobody has written words for is called by its name."""
    words = _WORDS.get(name)
    if words is None:
        plain = clean(name).replace("_", " ").strip().capitalize() or "Working"
        return plain
    said = words[1 if done else 0]
    for key in re.findall(r"\{(\w+)\}", said):
        value = (arguments or {}).get(key)
        if key == "query":
            value = value or (arguments or {}).get("pattern")
        if not isinstance(value, str) or not value.strip():
            # "Read {path}" with no path said: as much of the sentence as is true.
            return {"Reading ": "Reading", "Read ": "Read"}.get(said.split("{")[0], said.split("{")[0]).rstrip(" “") .removesuffix(" for").removesuffix(" the").strip() or "Working"
        if key == "url":
            value = urlparse(value).hostname or value
        elif key == "path" and len(value) > 60:
            value = PureWindowsPath(value).name
        said = said.replace("{" + key + "}", one_line(value, 72))
    return said


def expand(body: str, args: str) -> str:
    """A project's own command, filled in as the app does (frontend customCommands.ts)."""
    given = [a or b or c for a, b, c in re.findall(r"\"([^\"]*)\"|'([^']*)'|(\S+)", args)]
    used = False

    def take(m: "re.Match[str]") -> str:
        nonlocal used
        used = True
        at = m.group(1) or m.group(2)
        return args.strip() if at is None else (given[int(at)] if int(at) < len(given) else "")
    out = re.sub(r"\$ARGUMENTS\[(\d+)\]|\$(\d+)\b|\$ARGUMENTS\b", take, body)
    return f"{out}\n\nARGUMENTS: {args.strip()}" if not used and args.strip() else out


# Shown by "/" and by F1. (name, what follows it, what it does)
COMMANDS = [
    ("new", "", "Start a new chat"), ("incognito", "", "A chat that is never saved"), ("chats", "", "Go to another chat"), ("code", "folder", "Work on a project"),
    ("model", "name", "Choose the model"), ("mode", "ask, edits, auto, plan", "What a Code session does without asking"), ("changes", "", "What has changed in the project"),
    ("retry", "", "Ask the last message again"), ("copy", "code", "Copy the last reply, or its code"), ("rename", "title", "Give this chat a name"),
    ("export", "file", "Save this chat as Markdown"), ("files", "", "Files this chat has made"), ("search", "words", "Search in all chats"),
    ("memory", "words", "What Primnox remembers"), ("usage", "", "Tokens and cost of this chat"), ("permission", "all, safe, off", "What runs without asking in chats"),
    ("status", "", "The engine, the model and the sandbox"), ("doctor", "", "Check that everything works"), ("theme", "name", "Colours"), ("think", "", "Show or hide the thinking"),
    ("sidebar", "", "Show or hide the list of chats"), ("help", "", "Keys and commands"), ("exit", "", "Leave"),
]
ALIASES = {"quit": "exit", "q": "exit", "sessions": "chats", "session": "chats", "resume": "chats", "models": "model", "diff": "changes", "clear": "new", "cost": "usage",
           "approvals": "permission", "themes": "theme", "thinking": "think", "?": "help", "h": "help"}

KEYS = [("Enter", "Send"), ("Ctrl+J", "New line"), ("Esc", "Stop the reply"), ("Tab", "Move to the list, the steps or a question"), ("Up, Down", "What you wrote before"),
        ("Ctrl+K", "Find anything: a chat, a model, a command"), ("Ctrl+N", "New chat"), ("Ctrl+O", "Go to another chat"), ("Ctrl+L", "Choose the model"), ("Ctrl+B", "Show or hide the list"),
        ("Shift+Tab", "In Code: how much it does without asking"), ("Ctrl+G", "In Code: what has changed"), ("Ctrl+Y", "Copy the last reply"), ("Ctrl+Q", "Leave")]
