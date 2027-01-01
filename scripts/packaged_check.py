"""Does the packed engine do what the source does?  python scripts/packaged_check.py <folder>/primnox_backend

What works from the source can be missing from a build, and nothing says so until somebody installs it: until
2.0.0-alpha.5 no installed Primnox could connect a ChatGPT plan, because the bridge to it was never packed. This starts
the real program, with a home and ports of its own and a stand-in for the `codex` command, and does what a person does:
connects the plan, sends a message and finds it again. Then it is another program, and is refused; and then the engine is
killed, and nothing of it may stay behind, since on Windows it would hold on to the files of the next update.

Needs only Python. Exits 1 and says what is wrong.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

KEY = "packaged-check"
STAND_IN = r'''
import json, sys
if sys.argv[1:2] == ["--version"]: print("codex-cli 9.9.9")
elif sys.argv[1:3] == ["login", "status"]: print("Logged in using ChatGPT")
else:
    sys.stdin.read()
    print(json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "OK from the stand-in"}}))
'''


ONE_PAGE = b"""%PDF-1.4
1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj
2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj
3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R/Resources<<>>>>endobj
4 0 obj<</Length 33>>stream
0.2 0.4 0.8 rg 20 20 160 160 re f
endstream endobj
trailer<</Root 1 0 R>>
"""


def port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ask(url: str, body: "dict | None" = None, timeout: float = 60, **headers) -> "tuple[int, str]":
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except OSError as exc:
        return 0, str(exc)


def until(what, within: float) -> bool:
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        if what():
            return True
        time.sleep(0.3)
    return False


def folder_window(ask_for_it) -> "tuple[bool, object]":
    """Asks for a folder, and presses Cancel in the window Windows should open. Whether one opened, and the answer. Until
    2.0.0-alpha.6 none did in a build, and the silence was taken for Cancel."""
    import ctypes
    user = ctypes.WinDLL("user32")
    user.FindWindowW.restype = ctypes.c_void_p
    user.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    said: list = []
    asking = threading.Thread(target=lambda: said.append(ask_for_it()), daemon=True)
    asking.start()
    opened = until(lambda: user.FindWindowW("#32770", "Choose a project folder for Primnox") or said, 30) and not said
    if opened:
        time.sleep(1)
        user.PostMessageW(user.FindWindowW("#32770", "Choose a project folder for Primnox"), 0x0111, 2, 0)      # WM_COMMAND, IDCANCEL
    asking.join(15)
    return opened, said[0] if said else "no answer"


def main(exe: Path) -> int:
    wrong: list[str] = []

    def check(ok: bool, what: str, said: object = "") -> None:
        print(("ok    " if ok else "WRONG ") + what + ("" if ok else f"\n      {str(said)[:600]}"), flush=True)
        if not ok:
            wrong.append(what)

    home = Path(tempfile.mkdtemp(prefix="primnox-packaged-"))
    tools = home / "bin"
    tools.mkdir()
    (tools / "stand_in.py").write_text(STAND_IN, encoding="utf-8")
    if os.name == "nt":
        (tools / "codex.cmd").write_text(f'@"{sys.executable}" "{tools / "stand_in.py"}" %*\r\n', encoding="utf-8")
    else:
        (tools / "codex").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{tools / "stand_in.py"}" "$@"\n', encoding="utf-8")
        (tools / "codex").chmod(0o755)
    at, bridge_at = port(), port()
    env = os.environ | {"PRIMNOX2_HOME": str(home / "data"), "PRIMNOX2_PORT": str(at), "PRIMNOX2_LOCAL_KEY": KEY,
                        "PRIMNOX2_KEYRING": "memory", "CLAUDE_BRIDGE_PORT": str(bridge_at),
                        "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}"}
    engine = subprocess.Popen([str(exe)], env=env, cwd=exe.parent, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base, bridge, mine = f"http://127.0.0.1:{at}", f"http://127.0.0.1:{bridge_at}", {"X-Primnox-Key": KEY}
    chat = {"model": "default", "messages": [{"role": "user", "content": "hi"}]}
    try:
        check(until(lambda: ask(f"{base}/health", timeout=3)[0] == 200, 120), "the engine starts")
        mirror = lambda: json.loads(ask(f"{base}/parts", **mine)[1] or "{}").get("mirror", {})         # noqa: E731
        # Off until somebody asks for it (settings/service.py mirror_on), so nothing of it is fetched by itself.
        time.sleep(5)
        check(mirror().get("status") == "not_started", "the Privacy Mirror is off, and its model isn't fetched", mirror())
        ask(f"{base}/parts/mirror", {"wanted": True}, **mine)
        began = time.time()
        came = until(lambda: mirror().get("status") not in (None, "loading"), 300)
        check(came, f"asked for, its model comes ({time.time() - began:.0f} s)", mirror())
        status, said = ask(f"{base}/models/clis/codex/use", {}, timeout=120, **mine)
        check(status == 200, "a ChatGPT plan connects", said)
        status, said = ask(f"{base}/conversations", {}, **mine)
        chat_id = json.loads(said).get("id") if status == 200 else None
        ask(f"{base}/conversations/{chat_id}/turns", {"text": "Say hello to the zeppelin"}, **mine)
        history = lambda: ask(f"{base}/conversations/{chat_id}/history", **mine)[1]                 # noqa: E731
        check(until(lambda: "OK from the stand-in" in history(), 60), "a message is answered by it", history())
        check(mirror().get("status") == "ready", "and the Privacy Mirror had its model for it", mirror())
        # `primnox`, the terminal client: a program of its own beside this one, with its own idea of what it needs.
        client = exe.with_name("primnox.exe" if os.name == "nt" else "primnox")
        version = json.loads((Path(__file__).resolve().parents[1] / "frontend/package.json").read_text(encoding="utf-8"))["version"]

        def terminal(*words: str, **more: str) -> "tuple[int, str]":
            r = subprocess.run([str(client), *words], env=env | more, cwd=home, timeout=120, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
            return r.returncode, r.stdout + r.stderr[-600:]
        check(terminal("--version") == (0, f"primnox {version}\n"), "the terminal client is there, and says its version", terminal("--version"))
        code, said = terminal("ask", "Say hello to the terminal")
        check(code == 0 and "OK from the stand-in" in said, "it finds Primnox by itself and gets an answer", (code, said))
        code, said = terminal(PRIMNOX_SCREEN_CHECK="Say hello to the screen")
        check(code == 0 and "OK from the stand-in" in said and "New chat" in said, "and so does its whole screen", (code, said[-1500:]))
        status, said = ask(f"{base}/search/messages?q=zeppelin&who=me", **mine)
        check(status == 200 and json.loads(said).get("total") == 1, "Search finds the message", said)
        status, said = ask(f"{base}/code/engines", timeout=90, **mine)
        check(status == 200 and {e["id"] for e in json.loads(said)["engines"]} == {"antigravity", "claude"}, "both agents for Code are there", said)
        # Skills are files beside the code, found by walking a folder: one that isn't packed is only missing from a list.
        ours = {p.parent.name for p in (Path(__file__).resolve().parents[1] / "backend/primnox2/skills").glob("*/SKILL.md")}
        status, said = ask(f"{base}/skills", **mine)
        there = {s["name"] for s in json.loads(said)["all"]} if status == 200 else set()
        check(status == 200 and ours <= there, f"all {len(ours)} skills are there", sorted(ours - there) or said[:300])
        # The ones by other people are there by index.json, so each has to have its own files too: its text, its scripts and its licence.
        others = next((p for p in exe.parent.rglob("skills/others") if p.is_dir()), None)
        listed = json.loads((others / "index.json").read_text(encoding="utf-8"))["collections"] if others else []
        short = [s["name"] for c in listed for s in c["skills"] if s["name"] not in there
                 or sum(f.is_file() for f in (others / c["key"] / s["name"]).rglob("*")) != s["files"] or not (others / c["key"] / "LICENSE").is_file()]
        check(bool(listed) and not short, f"all {sum(len(c['skills']) for c in listed)} skills by other people are there, whole", short)
        looks = next((p for p in exe.parent.rglob("skills/standout-looks") if p.is_dir()), None)
        packed = [len(list(looks.glob("cards/*.md"))), (looks / "kit/looks.js").is_file()] if looks else None
        check(packed == [19, True], "Standout looks has its cards and its drawing kit", packed)
        # PDFium is a library that is found by looking for a file: left out, a model would get a PDF's words and nothing would say so.
        (home / "one.pdf").write_bytes(ONE_PAGE)
        (home / "ask.json").write_text(json.dumps({"pdf": str(home / "one.pdf"), "only": [1], "first": [], "most": 1}), encoding="utf-8")
        subprocess.run([str(exe), "--draw", str(home / "ask.json"), str(home / "pages.json")], env=env, cwd=exe.parent, timeout=60,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        drawn = json.loads((home / "pages.json").read_text(encoding="utf-8")) if (home / "pages.json").is_file() else None
        check(bool(drawn and drawn["shown"].get("1")), "a page of a PDF is drawn", drawn)
        if os.name == "nt":
            opened, said = folder_window(lambda: ask(f"{base}/code/pick-folder", {}, timeout=60, **mine))
            check(opened and said == (200, '{"folder":null}'), "the window for choosing a folder opens, and Cancel is a cancel", (opened, said))

        status, said = ask(f"{bridge}/codex/v1/chat/completions", chat)
        check(status == 401, "another program is refused by the bridge", (status, said))
        refused = ask(f"{bridge}/quit", {})[0]
        time.sleep(1)
        check(refused == 401 and ask(f"{bridge}/health", timeout=5)[0] == 200, "nobody else can stop it", refused)
    finally:
        engine.kill()
        engine.wait(20)
    check(until(lambda: ask(f"{bridge}/health", timeout=2)[0] == 0, 10), "the bridge goes with the engine, even one that is killed")
    if wrong:
        for log in sorted((home / "data" / "logs").glob("*.log")):
            print(f"\n--- the end of {log.name}\n" + log.read_text(encoding="utf-8", errors="replace")[-3000:])
    return 1 if wrong else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    sys.exit(main(Path(sys.argv[1]).resolve()))
