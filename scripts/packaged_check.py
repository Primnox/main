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
        status, said = ask(f"{base}/models/clis/codex/use", {}, timeout=120, **mine)
        check(status == 200, "a ChatGPT plan connects", said)
        status, said = ask(f"{base}/conversations", {}, **mine)
        chat_id = json.loads(said).get("id") if status == 200 else None
        ask(f"{base}/conversations/{chat_id}/turns", {"text": "Say hello to the zeppelin"}, **mine)
        history = lambda: ask(f"{base}/conversations/{chat_id}/history", **mine)[1]                 # noqa: E731
        check(until(lambda: "OK from the stand-in" in history(), 60), "a message is answered by it", history())
        status, said = ask(f"{base}/search/messages?q=zeppelin&who=me", **mine)
        check(status == 200 and json.loads(said).get("total") == 1, "Search finds the message", said)
        status, said = ask(f"{base}/code/engines", timeout=90, **mine)
        check(status == 200 and {e["id"] for e in json.loads(said)["engines"]} == {"antigravity", "claude"}, "both agents for Code are there", said)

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
