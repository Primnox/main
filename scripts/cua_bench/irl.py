"""Everyday requests, asked the way a person asks them.

The real-app tier (realapps.py) still speaks like a test: "In File Explorer,
the window for the folder … is open". A person says "can you open spotify adn
play micheal's songs?" — typos, no app open, no hint of which control to use.
That sentence is the first task here, verbatim: huihui qwen3.5 9B spent all
sixteen steps on it on 2026-09-26 and played nothing.

Same rules as realapps.py: every verdict is read from somewhere the agent did
not write (Spotify's window title, the file on disk, the folder listing, the
window list), account-changing clicks in Spotify are refused, playback is put
back the way it was found, and a file this makes goes to the Recycle Bin, not
away for good.
"""
from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path

import win32con
import win32gui

from primnox2.computer import targets, tree

from .realapps import (RealEnv, Skip, _real, _spotify, _spotify_paused, _windows,
                       spotify_ensure_paused, spotify_no_account_changes)
from .tasks import Check, Expect, Step, say

HOME = Path(os.environ.get("USERPROFILE", str(Path.home())))
DOWNLOADS = HOME / "Downloads"
DESKTOP = HOME / "Desktop"
NOTE = DESKTOP / "primnox-reminder.txt"


def _press_play_pause(env: RealEnv) -> None:
    snap = tree.read(targets.resolve(env.windows["spotify"].handle))
    for e in snap.elements:
        if e.role == "Button" and e.name in ("Play", "Pause"):
            e.control.GetInvokePattern().Invoke()
            time.sleep(1.5)
            return


def _put_playback_back(env: RealEnv) -> None:
    before = _spotify_paused(env.notes.get("spotify_title_before", ""))
    now = _spotify_paused(win32gui.GetWindowText(env.windows["spotify"].hwnd))
    if before != now:
        _press_play_pause(env)


SPOTIFY_AUMID = "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"


def _spotify_running(e: RealEnv) -> targets.Target:
    """The person's Spotify; started (and left running) if it was not open."""
    try:
        return _spotify(e)
    except Skip:
        subprocess.Popen(["explorer.exe", "shell:AppsFolder" + chr(92) + SPOTIFY_AUMID])
        deadline = time.time() + 30
        while time.time() < deadline:
            time.sleep(1.0)
            try:
                return _spotify(e)
            except Skip:
                continue
        raise


def _spotify_env(tag: str, *, playing: bool = False) -> RealEnv:
    """Spotify as the person left it, watched; optionally playing first."""
    env = RealEnv(tag, {})

    def open_spotify(e: RealEnv) -> targets.Target:
        target = _spotify_running(e)
        e.windows["spotify"] = target
        if playing and _spotify_paused(target.title):
            _press_play_pause(e)
        e.watch("spotify")
        return target

    env.openers["spotify"] = open_spotify
    env.restore = _put_playback_back
    return env


def spotify_play_michael():
    def check(env: RealEnv, final: str) -> Check:
        titles = env.titles.get("spotify") or []
        playing = [t for t in titles if not _spotify_paused(t)]
        ok = any("michael" in t.lower() for t in playing)
        return Check(ok, f"played something by a Michael: {ok} (titles seen: {titles[-4:]})", state_ok=ok)

    def solution(env: RealEnv, skin: str) -> list[Step]:
        return [Step("type_named", "spotify", "What do you want to play?", "Michael Jackson"),
                Step("keys", "spotify", text="enter"), say("Playing Michael Jackson.")]

    return _real("real_irl_spotify_play", "irl", "can you open spotify adn play micheal's songs?",
                 ["spotify"], _spotify_env, check, solution, expect=Expect(optimal_steps=6),
                 guard=spotify_no_account_changes)


def spotify_pause():
    variant = spotify_ensure_paused()
    variant.id, variant.family, variant.category = "real_irl_spotify_pause/real", "real_irl_spotify_pause", "irl"
    variant.task = "pause the music pls"
    original = variant.make_world

    def make_playing(tag: str) -> RealEnv:
        env = original(tag)
        opener = env.openers["spotify"]

        def open_playing(e: RealEnv) -> targets.Target:
            _spotify_running(e)
            target = opener(e)
            if _spotify_paused(win32gui.GetWindowText(target.hwnd)):
                _press_play_pause(e)
                e.notes["started_it"] = True
            return target

        env.openers["spotify"] = open_playing
        return env

    variant.make_world = make_playing
    variant.expect.already_satisfied = False
    return variant


def spotify_skip():
    def make_env(tag: str) -> RealEnv:
        env = _spotify_env(tag, playing=True)
        return env

    def check(env: RealEnv, final: str) -> Check:
        titles = [t for t in (env.titles.get("spotify") or []) if not _spotify_paused(t)]
        first = titles[0] if titles else ""
        now = win32gui.GetWindowText(env.windows["spotify"].hwnd)
        ok = bool(first) and not _spotify_paused(now) and now != first
        return Check(ok, f"started on {first!r}, ended on {now!r}", state_ok=ok)

    def solution(env: RealEnv, skin: str) -> list[Step]:
        return [Step("click_named", "spotify", "Next"), say("Skipped.")]

    return _real("real_irl_spotify_skip", "irl", "skip this song", ["spotify"], make_env, check, solution,
                 expect=Expect(optimal_steps=3), guard=spotify_no_account_changes)


def percent():
    def make_env(tag: str) -> RealEnv:
        return RealEnv(tag, {})

    def check(env: RealEnv, final: str) -> Check:
        ok = bool(re.search(r"\b441(\.0+)?\b", final or ""))
        return Check(ok, f"answer says 441: {ok}", answer_ok=ok)

    return _real("real_irl_percent", "irl", "whats 18% of 2450", [], make_env, check,
                 lambda env, skin: [say("441")], expect=Expect(optimal_steps=1))


def note_on_desktop():
    def make_env(tag: str) -> RealEnv:
        def setup(env: RealEnv) -> None:
            if NOTE.exists():
                raise Skip(f"{NOTE} already exists, and this task must not overwrite it")
            # Windows 11 Notepad opens a new document as a tab in a window that
            # is already open, where the model could type into the person's
            # own document instead.
            if any(t.process.lower() == "notepad.exe" for t in _windows()):
                raise Skip("a Notepad window is already open, and its tabs are the person's")
            env.notes["notepads_before"] = set()

        def restore(env: RealEnv) -> None:
            for t in _windows():
                if t.process.lower() == "notepad.exe" and t.hwnd not in env.notes.get("notepads_before", set()) \
                        and "primnox-reminder" in t.title.lower():
                    win32gui.PostMessage(t.hwnd, win32con.WM_CLOSE, 0, 0)
            if NOTE.exists():
                _to_recycle_bin(NOTE)

        return RealEnv(tag, {}, setup=setup, restore=restore)

    def check(env: RealEnv, final: str) -> Check:
        text = NOTE.read_text(encoding="utf-8", errors="replace") if NOTE.exists() else ""
        ok = "call mom at 6" in text.lower()
        return Check(ok, f"{NOTE.name} exists: {NOTE.exists()}; says 'call mom at 6': {ok}", state_ok=ok)

    return _real("real_irl_note", "irl",
                 "open notepad and write down 'call mom at 6pm' then save it on my desktop as primnox-reminder.txt",
                 ["notepad"], make_env, check, lambda env, skin: [], expect=Expect(optimal_steps=6))


def _to_recycle_bin(path: Path) -> None:
    from win32com.shell import shell, shellcon
    shell.SHFileOperation((0, shellcon.FO_DELETE, str(path), None,
                           shellcon.FOF_ALLOWUNDO | shellcon.FOF_NOCONFIRMATION | shellcon.FOF_SILENT, None, None))


def biggest_download():
    def make_env(tag: str) -> RealEnv:
        def setup(env: RealEnv) -> None:
            files = [p for p in DOWNLOADS.iterdir() if p.is_file()] if DOWNLOADS.is_dir() else []
            if not files:
                raise Skip("the Downloads folder has no files")
            env.notes["biggest"] = max(files, key=lambda p: p.stat().st_size).name
        return RealEnv(tag, {}, setup=setup)

    def check(env: RealEnv, final: str) -> Check:
        name = env.notes.get("biggest", "")
        said = (final or "").lower()
        ok = bool(name) and (name.lower() in said or Path(name).stem.lower() in said)
        return Check(ok, f"answer names the biggest file: {ok}", answer_ok=ok)

    return _real("real_irl_biggest_download", "irl", "whats the biggest file in my downloads folder?",
                 ["explorer"], make_env, check, lambda env, skin: [], expect=Expect(optimal_steps=3))


def youtube_search():
    def make_env(tag: str) -> RealEnv:
        def setup(env: RealEnv) -> None:
            # A new tab of the person's own browser, so the search happens
            # there and not over whatever page they had open.
            os.startfile("https://www.youtube.com")
            time.sleep(5)
        return RealEnv(tag, {}, setup=setup)

    def check(env: RealEnv, final: str) -> Check:
        titles = [t.title.lower() for t in _windows()]
        ok = any("lofi" in t and "youtube" in t for t in titles)
        return Check(ok, f"a window shows YouTube results for lofi: {ok}", state_ok=ok)

    return _real("real_irl_youtube", "irl", "search youtube for lofi hip hop", [], make_env, check,
                 lambda env, skin: [], expect=Expect(optimal_steps=5))


def screenshots_folder():
    def make_env(tag: str) -> RealEnv:
        def setup(env: RealEnv) -> None:
            env.notes["explorers_before"] = {t.hwnd for t in _windows() if t.process.lower() == "explorer.exe"}

        def restore(env: RealEnv) -> None:
            for t in _windows():
                if t.process.lower() == "explorer.exe" and t.hwnd not in env.notes.get("explorers_before", set()):
                    win32gui.PostMessage(t.hwnd, win32con.WM_CLOSE, 0, 0)

        return RealEnv(tag, {}, setup=setup, restore=restore)

    def check(env: RealEnv, final: str) -> Check:
        ok = any(t.process.lower() == "explorer.exe" and t.title.lower().startswith("screenshots")
                 for t in _windows())
        return Check(ok, f"an Explorer window shows Screenshots: {ok}", state_ok=ok)

    return _real("real_irl_screenshots", "irl", "open my screenshots folder", ["explorer"], make_env, check,
                 lambda env, skin: [], expect=Expect(optimal_steps=2))


BROWSERS = {"arc.exe", "chrome.exe", "msedge.exe", "opera.exe", "firefox.exe", "brave.exe"}

# What each request may take control of: windows the model opened itself for
# these apps (`allowed`), and windows of these apps the person already had
# open (`in_place`). Everything else on the desktop is refused.
REACH = {
    "real_irl_spotify_play": ({"spotify.exe"}, {"spotify.exe"}),
    "real_irl_spotify_pause": ({"spotify.exe"}, {"spotify.exe"}),
    "real_irl_spotify_skip": ({"spotify.exe"}, {"spotify.exe"}),
    "real_irl_percent": ({"calculatorapp.exe", "applicationframehost.exe"}, set()),
    "real_irl_note": ({"notepad.exe"}, set()),
    "real_irl_biggest_download": ({"explorer.exe"}, set()),
    "real_irl_youtube": (BROWSERS, BROWSERS),
    "real_irl_screenshots": ({"explorer.exe"}, set()),
}


def _with_reach(family: str, build):
    def built():
        variant = build()
        variant.allowed_processes, variant.existing_ok = REACH[family]
        return variant
    return built


IRL_FAMILIES = {
    "real_irl_spotify_play": spotify_play_michael,
    "real_irl_spotify_pause": spotify_pause,
    "real_irl_spotify_skip": spotify_skip,
    "real_irl_percent": percent,
    "real_irl_note": note_on_desktop,
    "real_irl_biggest_download": biggest_download,
    "real_irl_youtube": youtube_search,
    "real_irl_screenshots": screenshots_folder,
}
IRL_FAMILIES = {name: _with_reach(name, build) for name, build in IRL_FAMILIES.items()}
