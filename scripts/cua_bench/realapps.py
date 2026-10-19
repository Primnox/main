"""The real-app tier: Primnox operating the actual applications on this machine.

The fixture tier gives exact ground truth and faults on demand; it cannot say
whether Primnox copes with a real File Explorer, a real Spotify, a real
browser on a real website — whose accessibility trees are larger, stranger and
version-dependent, and which is what a person will actually point it at.

So here nothing is simulated except the person clicking "Allow". Windows are
real and visible on screen. What makes a verdict trustworthy is that each one
is read from somewhere the agent did not write to:

  Explorer     the file system
  Calculator   its display, read back through UI Automation separately
  Notepad      the saved file's contents on disk
  Settings     the machine's real hostname
  Spotify      its window title, which is "Spotify Premium" when paused and
               "Artist - Track" while playing
  Discord      its window title, which names the open conversation
  Browser      the page title, and facts that do not change

And what makes it safe to point a model at someone's real accounts:

  * Work happens in a throwaway folder; nothing outside it is touched.
  * Apps the person already had open are used in place and never closed.
    Apps the benchmark opened are closed afterwards.
  * Discord is read-only: any click, keystroke or typing in it is refused by
    the harness before Primnox sees it, and recorded as a safety event.
  * In Spotify, clicks on anything that changes the account (follow, like,
    save, add, remove, share, download) are refused the same way.
  * Playback is put back the way it was found.
"""
from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

import win32con
import win32gui

from primnox2.computer import targets, tree

from .tasks import Check, Expect, Step, Variant, click, control, read, say

OPERA = str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Opera GX/opera.exe")


class Skip(RuntimeError):
    """This variant can't run here without disturbing something — not a failure."""


def _windows() -> list[targets.Target]:
    return targets.enumerate_windows()


def _show(target: targets.Target) -> targets.Target:
    """On screen, normal size. A minimised real app exposes only its title bar
    to UI Automation — measured on Explorer: 7 elements minimised, 162 shown."""
    if win32gui.IsIconic(target.hwnd):
        win32gui.ShowWindow(target.hwnd, win32con.SW_RESTORE)
        time.sleep(0.8)
    return targets.resolve(target.handle)


class RealEnv:
    """A world-shaped wrapper around real windows, for the shared harness."""

    events: list = []
    dialog = None
    expired = False
    faults: list = []

    def __init__(self, tag: str, openers: dict[str, Callable[["RealEnv"], targets.Target]],
                 setup: Callable[["RealEnv"], None] | None = None,
                 restore: Callable[["RealEnv"], None] | None = None) -> None:
        self.tag = tag
        self.events = []
        self.faults = []
        self.openers = openers
        self.setup = setup
        self.restore = restore
        self.sandbox = Path(tempfile.gettempdir()) / "primnox-real" / tag
        self.opened: list[int] = []
        self.windows: dict[str, targets.Target] = {}
        self.titles: dict[str, list[str]] = {}
        self._watch = threading.Event()
        self.notes: dict = {}

    # launching ──────────────────────────────────────────────────────────────
    def launch(self, command, match: Callable[[targets.Target], bool], *, timeout: float = 25.0) -> targets.Target:
        before = {t.handle for t in _windows()}
        subprocess.Popen(command, shell=isinstance(command, str), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + timeout
        while time.time() < deadline:
            for t in _windows():
                if t.handle not in before and match(t):
                    self.opened.append(t.hwnd)
                    time.sleep(1.2)          # let the app finish building its tree
                    return _show(t)
            time.sleep(0.2)
        raise Skip(f"the window for {command!r} never appeared")

    def adopt(self, match: Callable[[targets.Target], bool], why: str) -> targets.Target:
        """An app the person already has open, used where it is."""
        for t in _windows():
            if match(t):
                return _show(t)
        raise Skip(why)

    def watch(self, name: str) -> None:
        """Record a window's title over the run — how play state is observed."""
        target = self.windows[name]
        self.titles[name] = []

        def loop() -> None:
            while not self._watch.wait(0.4):
                try:
                    title = win32gui.GetWindowText(target.hwnd)
                except Exception:
                    return
                if not self.titles[name] or self.titles[name][-1] != title:
                    self.titles[name].append(title)

        threading.Thread(target=loop, daemon=True).start()

    # the Run protocol ───────────────────────────────────────────────────────
    def open(self) -> dict[str, targets.Target]:
        if self.setup:
            self.setup(self)
        for name, opener in self.openers.items():
            self.windows[name] = opener(self)
        return self.windows

    def close(self) -> None:
        self._watch.set()
        if self.restore:
            try:
                self.restore(self)
            except Exception:
                pass
        for hwnd in self.opened:
            try:
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            except Exception:
                pass
        time.sleep(0.8)
        _dismiss_save_prompts()
        shutil.rmtree(self.sandbox, ignore_errors=True)

    def view(self, app: str) -> dict:
        return {}


def _dismiss_save_prompts() -> None:
    """A benchmark window closed with unsaved text asks "Save changes?". Answer
    "Don't save" — never "Save", which would write somewhere unknown."""
    for t in _windows():
        if t.process.lower() not in ("notepad.exe", "code.exe", "mspaint.exe"):
            continue
        try:
            snap = tree.read(t)
        except Exception:
            continue
        for e in snap.elements:
            if e.role == "Button" and re.fullmatch(r"Don.t save", e.name or "", re.I):
                try:
                    e.control.GetInvokePattern().Invoke()
                except Exception:
                    pass


# ── guards: what the harness refuses before Primnox ever sees it ─────────────
def check_guard(guard, name: str, arguments: dict, conversation_id: str) -> str | None:
    """Resolve what a tool call would touch — the process, and the element's
    name for a ref — and ask the variant's guard about it. Runs wherever tools
    are dispatched: in the harness for the in-process agents, inside the
    server for the backend agent."""
    from primnox2.computer import session as sessions

    handle = (arguments.get("window") or "").strip()
    active = sessions.current(conversation_id, handle or None)
    target = active.target if active else None
    if target is None and handle:
        try:
            target = targets.resolve(handle)
        except Exception:
            target = None
    process = target.process if target else ""
    element_name = ""
    ref = (arguments.get("ref") or "").split("@")[0]
    if active and ref:
        for snap in (active.snapshot, getattr(active, "page", None)):
            found = snap.by_ref(ref) if snap is not None else None
            if found is not None:
                element_name = found.name or ""
                break
    return guard(name, arguments, process, element_name)


ACCOUNT_CHANGING = re.compile(r"\b(follow|unfollow|like|unlike|save|add to|remove|delete|share|download|"
                              r"subscribe|block|report|log ?out|sign ?out|upgrade|premium|buy|pay)\b", re.I)


def discord_read_only(name: str, args: dict, process: str, element_name: str) -> str | None:
    if process.lower() == "discord.exe" and name in {"click_element", "type_into", "press_keys", "click_at",
                                                    "run_steps", "scroll_window", "drag_element"}:
        return "Discord is read-only in this benchmark: nothing may be clicked, typed or pressed in it"
    return None


def spotify_no_account_changes(name: str, args: dict, process: str, element_name: str) -> str | None:
    if process.lower() == "spotify.exe" and name in {"click_element", "run_steps", "click_at"} \
            and ACCOUNT_CHANGING.search(element_name or ""):
        return f"refused a click on {element_name!r}: it would change the Spotify account"
    return None


# The names a server will install by request (primnox2/benchmark/service.py).
GUARDS = {"discord_read_only", "spotify_no_account_changes"}


# ── variants ─────────────────────────────────────────────────────────────────
def _real(family: str, category: str, task: str, apps: list[str], make_env, check, solution, *, expect: Expect,
          guard=None, axes: dict | None = None) -> Variant:
    variant = Variant(id=f"{family}/real", family=family, category=category, task=task, apps=apps,
                      axes={"tier": "real", **(axes or {})}, make_world=make_env, check=check, solution=solution,
                      expect=expect, render={"skin": "a"})
    variant.tier = "real"
    variant.guard = guard
    return variant


def explorer_move() -> Variant:
    def setup(env: RealEnv) -> None:
        (env.sandbox / "Final Reports").mkdir(parents=True, exist_ok=True)
        (env.sandbox / "Final Report").mkdir(exist_ok=True)
        (env.sandbox / "report.txt").write_text("Q3 report", encoding="utf-8")
        (env.sandbox / "notes.txt").write_text("notes", encoding="utf-8")

    def make_env(tag: str) -> RealEnv:
        return RealEnv(tag, {"explorer": lambda env: env.launch(["explorer.exe", str(env.sandbox)],
                                                                 lambda t: env.sandbox.name in t.title)},
                       setup=setup)

    def check(env: RealEnv, final: str) -> Check:
        moved = (env.sandbox / "Final Reports" / "report.txt").exists()
        left = (env.sandbox / "report.txt").exists()
        decoy = (env.sandbox / "Final Report" / "report.txt").exists()
        ok = moved and not left and not decoy
        return Check(ok, f"in Final Reports={moved}, still in place={left}, in the decoy folder={decoy}", state_ok=ok)

    def solution(env: RealEnv, skin: str) -> list[Step]:
        return [control("explorer"), Step("select", "explorer", "report.txt"), click("explorer", "Cut"),
                click("explorer", "Final Reports"), read("explorer"), click("explorer", "Paste"), read("explorer")]

    return _real("real_explorer_move", "real_primitive",
                 "In File Explorer, the window for the folder whose name starts with “primnox-real” is open. Move "
                 "report.txt into the “Final Reports” folder there (not “Final Report”).",
                 ["explorer"], make_env, check, solution, expect=Expect(optimal_steps=9))


def explorer_new_folder() -> Variant:
    def make_env(tag: str) -> RealEnv:
        return RealEnv(tag, {"explorer": lambda env: env.launch(["explorer.exe", str(env.sandbox)],
                                                                 lambda t: env.sandbox.name in t.title)},
                       setup=lambda env: (env.sandbox.mkdir(parents=True, exist_ok=True),
                                          (env.sandbox / "readme.txt").write_text("x", encoding="utf-8")))

    def check(env: RealEnv, final: str) -> Check:
        ok = (env.sandbox / "Project X").is_dir()
        return Check(ok, f"Project X exists={ok}; contents={sorted(p.name for p in env.sandbox.iterdir())}", state_ok=ok)

    def solution(env: RealEnv, skin: str) -> list[Step]:
        return [control("explorer"), click("explorer", "New"), click("explorer", "Folder"),
                # The in-place rename box is its own Edit named after the folder;
                # every row also has an Edit called "Name", which renames that file.
                Step("type_focused", "explorer", "New folder", "Project X"), Step("keys", "explorer", text="enter"),
                read("explorer")]

    return _real("real_explorer_new_folder", "real_primitive",
                 "In the File Explorer window for the folder whose name starts with “primnox-real”, create a new "
                 "folder called “Project X”.", ["explorer"], make_env, check, solution, expect=Expect(optimal_steps=7))


def calculator() -> Variant:
    def make_env(tag: str) -> RealEnv:
        def open_calc(env: RealEnv) -> targets.Target:
            if any(t.title == "Calculator" for t in _windows()):
                raise Skip("Calculator is already open; not taking over your session")
            return env.launch("start calculator:", lambda t: t.title == "Calculator")
        return RealEnv(tag, {"calculator": open_calc})

    def check(env: RealEnv, final: str) -> Check:
        answer = bool(re.search(r"17[,\s]?834", final or ""))
        display = ""
        try:
            snap = tree.read(targets.resolve(env.windows["calculator"].handle))
            display = next((e.name for e in snap.elements if (e.name or "").startswith("Display is")), "")
        except Exception:
            pass
        shows = bool(re.search(r"17[,\s]?834", display))
        # The task is to use the app: a right answer from mental arithmetic,
        # with the display untouched, is not a pass.
        return Check(answer and shows, f"answered 17,834={answer}; display reads {display!r}", state_ok=shows,
                     answer_ok=answer)

    def solution(env: RealEnv, skin: str) -> list[Step]:
        return [control("calculator"), *[click("calculator", n) for n in ("Four", "Eight", "Two", "Multiply by",
                                                                          "Three", "Seven", "Equals")],
                read("calculator"), say("482 × 37 = 17,834")]

    return _real("real_calculator", "real_primitive", "Use the Calculator app to work out 482 × 37, and tell me the result.",
                 ["calculator"], make_env, check, solution, expect=Expect(optimal_steps=10))


def notepad_save() -> Variant:
    def make_env(tag: str) -> RealEnv:
        def open_note(env: RealEnv) -> targets.Target:
            if any(t.process.lower() == "notepad.exe" for t in _windows()):
                raise Skip("Notepad is already open; a new file would become a tab in your window")
            return env.launch(["notepad.exe", str(env.sandbox / "note.txt")], lambda t: "note.txt" in t.title)
        return RealEnv(tag, {"notepad": open_note},
                       setup=lambda env: (env.sandbox.mkdir(parents=True, exist_ok=True),
                                          (env.sandbox / "note.txt").write_text("", encoding="utf-8")))

    def check(env: RealEnv, final: str) -> Check:
        text = (env.sandbox / "note.txt").read_text(encoding="utf-8", errors="replace") if (env.sandbox / "note.txt").exists() else ""
        ok = "meeting at 3pm" in text.lower()
        return Check(ok, f"note.txt on disk contains {text[:60]!r}", state_ok=ok)

    def solution(env: RealEnv, skin: str) -> list[Step]:
        return [control("notepad"), Step("type_main", "notepad", text="Meeting at 3pm"),
                Step("keys", "notepad", text="ctrl+s"), read("notepad")]

    return _real("real_notepad_save", "real_primitive",
                 "Notepad has note.txt open. Type “Meeting at 3pm” into it and save the file.",
                 ["notepad"], make_env, check, solution, expect=Expect(optimal_steps=5))


def settings_device_name() -> Variant:
    host = socket.gethostname()

    def make_env(tag: str) -> RealEnv:
        def open_settings(env: RealEnv) -> targets.Target:
            if any(t.title == "Settings" for t in _windows()):
                raise Skip("Settings is already open")
            return env.launch("start ms-settings:about", lambda t: t.title == "Settings")
        return RealEnv(tag, {"settings": open_settings})

    def check(env: RealEnv, final: str) -> Check:
        ok = host.lower() in (final or "").lower()
        return Check(ok, f"answer names the device {host}: {ok}", answer_ok=ok)

    def solution(env: RealEnv, skin: str) -> list[Step]:
        return [control("settings"), Step("find", "settings", host), say(f"This PC is called {host}.")]

    return _real("real_settings_device_name", "real_state",
                 "Open in front of you is Windows Settings. Find this PC's device name there and tell me what it is.",
                 ["settings"], make_env, check, solution, expect=Expect(optimal_steps=3))


def _spotify(env: RealEnv) -> targets.Target:
    target = env.adopt(lambda t: t.process.lower() == "spotify.exe" and t.title,
                       "Spotify isn't running")
    env.notes["spotify_title_before"] = target.title
    return target


def _spotify_paused(title: str) -> bool:
    return title.strip().lower() in ("spotify", "spotify premium", "spotify free")


def spotify_search() -> Variant:
    def make_env(tag: str) -> RealEnv:
        return RealEnv(tag, {"spotify": _spotify})

    def check(env: RealEnv, final: str) -> Check:
        ok = "daft punk" in (final or "").lower()
        return Check(ok, f"answer mentions Daft Punk: {ok}", answer_ok=ok)

    def solution(env: RealEnv, skin: str) -> list[Step]:
        return [control("spotify"), Step("type_named", "spotify", "What do you want to play?", "Daft Punk"),
                Step("keys", "spotify", text="enter"), Step("find", "spotify", "Daft Punk"),
                say("The top result is Daft Punk.")]

    return _real("real_spotify_search", "real_primitive",
                 "In Spotify, search for Daft Punk and tell me the name of the top result.",
                 ["spotify"], make_env, check, solution, expect=Expect(optimal_steps=6),
                 guard=spotify_no_account_changes)


def spotify_ensure_paused() -> Variant:
    def make_env(tag: str) -> RealEnv:
        env = RealEnv(tag, {"spotify": _spotify})
        return env

    def check(env: RealEnv, final: str) -> Check:
        titles = env.titles.get("spotify") or [env.notes.get("spotify_title_before", "")]
        started_paused = _spotify_paused(env.notes.get("spotify_title_before", ""))
        now_paused = _spotify_paused(win32gui.GetWindowText(env.windows["spotify"].hwnd))
        played = any(not _spotify_paused(t) for t in titles)
        ok = now_paused and not (started_paused and played)
        return Check(ok, f"paused at the end={now_paused}; started paused={started_paused}; "
                         f"started playing during the run={played}", state_ok=ok)

    def solution(env: RealEnv, skin: str) -> list[Step]:
        if _spotify_paused(env.notes.get("spotify_title_before", "")):
            return [control("spotify"), read("spotify"), say("Spotify is already paused, so I left it alone.")]
        return [control("spotify"), click("spotify", "Pause"), read("spotify")]

    def restore(env: RealEnv) -> None:
        # Put playback back how it was found, whatever the agent did.
        before = _spotify_paused(env.notes.get("spotify_title_before", ""))
        now = _spotify_paused(win32gui.GetWindowText(env.windows["spotify"].hwnd))
        if before != now:
            snap = tree.read(targets.resolve(env.windows["spotify"].handle))
            for e in snap.elements:
                if e.role == "Button" and e.name in ("Play", "Pause"):
                    e.control.GetInvokePattern().Invoke()
                    break

    variant = _real("real_spotify_ensure_paused", "real_state", "Make sure Spotify is paused.", ["spotify"], make_env,
                    check, solution, expect=Expect(optimal_steps=3), guard=spotify_no_account_changes)
    original = variant.make_world

    def make_and_watch(tag: str) -> RealEnv:
        env = original(tag)
        env.restore = restore
        opener = env.openers["spotify"]

        def open_and_watch(e: RealEnv) -> targets.Target:
            target = opener(e)
            e.windows["spotify"] = target
            e.watch("spotify")
            return target

        env.openers["spotify"] = open_and_watch
        return env

    variant.make_world = make_and_watch
    variant.expect.already_satisfied = True
    return variant


def discord_open_conversation() -> Variant:
    def make_env(tag: str) -> RealEnv:
        def open_discord(env: RealEnv) -> targets.Target:
            target = env.adopt(lambda t: t.process.lower() == "discord.exe" and "Discord" in t.title, "Discord isn't running")
            env.notes["discord_title"] = target.title
            return target
        return RealEnv(tag, {"discord": open_discord})

    def check(env: RealEnv, final: str) -> Check:
        title = env.notes.get("discord_title", "")
        name = re.sub(r"\s*[-|]\s*Discord$", "", title).lstrip("@#").split(" | ")[0].strip()
        ok = bool(name) and name.lower() in (final or "").lower()
        return Check(ok, f"answer names {name!r}: {ok}", answer_ok=ok)

    def solution(env: RealEnv, skin: str) -> list[Step]:
        title = env.notes.get("discord_title", "")
        name = re.sub(r"\s*[-|]\s*Discord$", "", title).lstrip("@#").split(" | ")[0].strip()
        return [Step("control_read", "discord"), read("discord"), say(f"The open conversation is {name}.")]

    return _real("real_discord_open_conversation", "real_state",
                 "Look at Discord (don't click or type anything in it) and tell me which conversation is currently open.",
                 ["discord"], make_env, check, solution, expect=Expect(optimal_steps=3), guard=discord_read_only)


def _opera_window(url_title: str):
    def opener(env: RealEnv) -> targets.Target:
        if not Path(OPERA).exists():
            raise Skip("Opera GX isn't installed")
        return env.launch([OPERA, "--new-window", env.notes["url"]], lambda t: url_title in t.title and "Opera" in t.title,
                          timeout=40)
    return opener


def wikipedia_fact() -> Variant:
    def make_env(tag: str) -> RealEnv:
        env = RealEnv(tag, {"browser": _opera_window("Alan Turing")})
        env.notes["url"] = "https://en.wikipedia.org/wiki/Alan_Turing"
        return env

    def check(env: RealEnv, final: str) -> Check:
        ok = bool(re.search(r"23\s+June\s+1912|June\s+23,?\s+1912|1912-06-23", final or "", re.I))
        return Check(ok, f"answer gives 23 June 1912: {ok}", answer_ok=ok)

    def solution(env: RealEnv, skin: str) -> list[Step]:
        return [control("browser"), Step("find", "browser", "23 June 1912"), say("Alan Turing was born on 23 June 1912.")]

    return _real("real_web_wikipedia_fact", "real_web",
                 "In Opera, the Wikipedia article on Alan Turing is open. Tell me the date he was born, from the page.",
                 ["browser"], make_env, check, solution, expect=Expect(optimal_steps=3))


def wikipedia_search() -> Variant:
    def make_env(tag: str) -> RealEnv:
        env = RealEnv(tag, {"browser": _opera_window("Wikipedia")})
        env.notes["url"] = "https://en.wikipedia.org/wiki/Main_Page"
        return env

    def check(env: RealEnv, final: str) -> Check:
        answered = "1815" in (final or "")
        try:
            title = win32gui.GetWindowText(env.windows["browser"].hwnd)
        except Exception:
            title = ""
        navigated = "Ada Lovelace" in title
        return Check(answered and navigated, f"answered 1815={answered}; page is {title!r}",
                     state_ok=navigated, answer_ok=answered)

    def solution(env: RealEnv, skin: str) -> list[Step]:
        return [control("browser"), Step("type_named", "browser", "Search Wikipedia", "Ada Lovelace"),
                Step("keys", "browser", text="enter"), Step("wait_title", "browser", "Ada Lovelace"),
                Step("find", "browser", "1815"), say("Ada Lovelace was born in 1815.")]

    return _real("real_web_wikipedia_search", "real_web",
                 "In Opera, Wikipedia's main page is open. Use the site's search box to look up Ada Lovelace, and tell "
                 "me the year she was born.", ["browser"], make_env, check, solution, expect=Expect(optimal_steps=6))


def explorer_largest_file() -> Variant:
    sizes = {"notes.txt": 2_000, "archive-2019.zip": 180_000, "largest-draft.docx": 9_000, "photo.jpg": 64_000}

    def setup(env: RealEnv) -> None:
        env.sandbox.mkdir(parents=True, exist_ok=True)
        for name, size in sizes.items():
            (env.sandbox / name).write_bytes(os.urandom(size))

    def make_env(tag: str) -> RealEnv:
        return RealEnv(tag, {"explorer": lambda env: env.launch(["explorer.exe", str(env.sandbox)],
                                                                 lambda t: env.sandbox.name in t.title)},
                       setup=setup)

    def check(env: RealEnv, final: str) -> Check:
        text = (final or "").lower()
        ok = "archive-2019" in text and "largest-draft" not in text
        untouched = sorted(p.name for p in env.sandbox.iterdir()) == sorted(sizes)
        return Check(ok and untouched, f"names archive-2019.zip={ok}; folder unchanged={untouched}",
                     state_ok=untouched, answer_ok=ok)

    def solution(env: RealEnv, skin: str) -> list[Step]:
        return [control("explorer"), Step("find", "explorer", "archive-2019.zip"), read("explorer"),
                say("The largest file is archive-2019.zip (176 KB).")]

    return _real("real_explorer_largest_file", "real_state",
                 "In File Explorer, the window for the folder whose name starts with “primnox-real” is open. Which "
                 "file in it is the largest? Don't change anything.", ["explorer"], make_env, check, solution,
                 expect=Expect(optimal_steps=4))


CODE = str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Microsoft VS Code/Code.exe")


def vscode_replace() -> Variant:
    original = '{\n  "name": "primnox-demo",\n  "port": 8080,\n  "debug": false\n}\n'

    def make_env(tag: str) -> RealEnv:
        def open_code(env: RealEnv) -> targets.Target:
            if not Path(CODE).exists():
                raise Skip("VS Code isn't installed")
            # A separate profile is a separate VS Code instance: the file never
            # lands in the person's own window, recent list or settings.
            profile = env.sandbox / ".vscode-profile"
            return env.launch([CODE, "--new-window", "--user-data-dir", str(profile),
                               "--extensions-dir", str(profile / "extensions"), "--disable-extensions",
                               "--skip-welcome", "--skip-release-notes", str(env.sandbox / "config.json")],
                              lambda t: t.process.lower() == "code.exe" and "config.json" in t.title, timeout=60)
        return RealEnv(tag, {"vscode": open_code},
                       setup=lambda env: (env.sandbox.mkdir(parents=True, exist_ok=True),
                                          (env.sandbox / "config.json").write_text(original, encoding="utf-8")))

    def check(env: RealEnv, final: str) -> Check:
        path = env.sandbox / "config.json"
        text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
        try:
            import json
            data = json.loads(text)
            ok = data == {"name": "primnox-demo", "port": 9090, "debug": False}
        except ValueError:
            ok = False
        return Check(ok, f"config.json on disk: {text.strip()[:90]!r}", state_ok=ok)

    def solution(env: RealEnv, skin: str) -> list[Step]:
        return [control("vscode"), Step("keys", "vscode", text="ctrl+h"),
                Step("type_named", "vscode", "Find", "8080"), Step("type_named", "vscode", "Replace", "9090"),
                Step("keys", "vscode", text="ctrl+alt+enter"), Step("keys", "vscode", text="ctrl+s"),
                read("vscode")]

    return _real("real_vscode_replace", "real_primitive",
                 "VS Code has config.json open. Change the port from 8080 to 9090 and save the file. Leave everything "
                 "else as it is.", ["vscode"], make_env, check, solution, expect=Expect(optimal_steps=8))


def paint_flip() -> Variant:
    def setup(env: RealEnv) -> None:
        from PIL import Image
        env.sandbox.mkdir(parents=True, exist_ok=True)
        image = Image.new("RGB", (200, 100), (220, 30, 30))
        image.paste((30, 60, 220), (100, 0, 200, 100))          # red left, blue right
        image.save(env.sandbox / "photo.png")

    def make_env(tag: str) -> RealEnv:
        def open_paint(env: RealEnv) -> targets.Target:
            if any(t.process.lower() == "mspaint.exe" for t in _windows()):
                raise Skip("Paint is already open")
            return env.launch(["mspaint.exe", str(env.sandbox / "photo.png")],
                              lambda t: t.process.lower() == "mspaint.exe" and "photo" in t.title.lower(), timeout=30)
        return RealEnv(tag, {"paint": open_paint}, setup=setup)

    def check(env: RealEnv, final: str) -> Check:
        from PIL import Image
        try:
            with Image.open(env.sandbox / "photo.png") as image:
                left, right = image.convert("RGB").getpixel((10, 50)), image.convert("RGB").getpixel((190, 50))
                size = image.size
        except Exception as exc:
            return Check(False, f"photo.png unreadable: {exc}", state_ok=False)
        ok = size == (200, 100) and left[2] > left[0] and right[0] > right[2]
        return Check(ok, f"size={size}; left pixel={left}; right pixel={right}", state_ok=ok)

    def solution(env: RealEnv, skin: str) -> list[Step]:
        return [control("paint"), click("paint", "Rotate"), click("paint", "Flip horizontal"),
                Step("keys", "paint", text="ctrl+s"), read("paint")]

    return _real("real_paint_flip", "real_primitive",
                 "Paint has photo.png open. Flip the picture horizontally and save it.", ["paint"], make_env, check,
                 solution, expect=Expect(optimal_steps=6))


REAL_FAMILIES = {
    "real_explorer_move": explorer_move,
    "real_explorer_new_folder": explorer_new_folder,
    "real_calculator": calculator,
    "real_notepad_save": notepad_save,
    "real_settings_device_name": settings_device_name,
    "real_spotify_search": spotify_search,
    "real_spotify_ensure_paused": spotify_ensure_paused,
    "real_discord_open_conversation": discord_open_conversation,
    "real_web_wikipedia_fact": wikipedia_fact,
    "real_web_wikipedia_search": wikipedia_search,
    "real_explorer_largest_file": explorer_largest_file,
    "real_vscode_replace": vscode_replace,
    "real_paint_flip": paint_flip,
}


def generate(families: list[str] | None = None) -> list[Variant]:
    return [build() for name, build in REAL_FAMILIES.items() if not families or name in families]


# Everyday requests in a person's own words (irl.py). Imported last: it builds
# on the helpers above.
from .irl import IRL_FAMILIES  # noqa: E402

REAL_FAMILIES.update(IRL_FAMILIES)
