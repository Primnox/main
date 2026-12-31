"""The machine that makes files (runner.py), as root on Linux: python -m pytest web/machine. What a stranger's code can reach from in there."""
from __future__ import annotations

import asyncio
import base64
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).parent
pytestmark = pytest.mark.skipif(sys.platform != "linux" or os.geteuid() != 0 or not shutil.which("setpriv"), reason="its walls need Linux and root")
if importlib.util.find_spec("aiohttp") is None:
    pytest.skip("needs web/machine/requirements.txt", allow_module_level=True)

import aiohttp  # noqa: E402


@pytest.fixture(scope="module")
def machine():
    top = Path("/var/tmp") / f"primnox-machine-test-{os.getpid()}"
    app = top / "app"
    (app / "lib").mkdir(parents=True)
    shutil.copy(HERE / "runner.py", app)
    shutil.copy(HERE.parents[1] / "backend/primnox2/sandbox/doc_themes.py", app / "lib/primnox_docs.py")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([sys.executable, str(app / "runner.py")], env=os.environ | {"MACHINE_WORK": str(top / "work"), "MACHINE_PORT": str(port), "SECRET_OF_THE_MACHINE": "topsecret"})
    until = time.monotonic() + 15
    while time.monotonic() < until:
        try:
            socket.create_connection(("127.0.0.1", port), 0.5).close()
            break
        except OSError:
            time.sleep(0.1)
    yield f"http://127.0.0.1:{port}"
    p.kill()
    p.wait()
    shutil.rmtree(top, ignore_errors=True)


def ask(machine: str, code: str, files: "dict[str, bytes] | None" = None):
    async def go():
        out, made, now = "", {}, None
        async with aiohttp.ClientSession() as s, s.ws_connect(machine + "/run", max_msg_size=0) as ws:
            await ws.send_json({"code": code, "files": [{"name": n, "data": base64.b64encode(d).decode()} for n, d in (files or {}).items()]})
            async for m in ws:
                e = json.loads(m.data)
                if "out" in e:
                    out += e["out"]
                elif "file" in e:
                    now = e["file"]["name"]
                    made[now] = b""
                elif "piece" in e:
                    made[now] += base64.b64decode(e["piece"])
                elif "done" in e:
                    return e["done"], out, made
    return asyncio.run(go())


def test_it_makes_the_files_people_ask_for(machine):
    done, out, made = ask(machine, '''
import pandas as pd, matplotlib.pyplot as plt
from docx import Document
from pptx import Presentation
from reportlab.pdfgen import canvas
from primnox_docs import Report
t = pd.read_csv("sales.csv"); t.to_excel("sales.xlsx", index=False)
t.plot.bar(x="month", y="loaves"); plt.savefig("chart.png")
d = Document(); d.add_heading("Bakery"); d.save("bakery.docx")
p = Presentation(); p.slides.add_slide(p.slide_layouts[0]).shapes.title.text = "Bakery"; p.save("bakery.pptx")
c = canvas.Canvas("bakery.pdf"); c.drawString(72, 720, "Bakery"); c.save()
print("sum", t.loaves.sum())
''', {"sales.csv": b"month,loaves\nJan,40\nFeb,55\n"})
    assert done["ok"], out
    assert "sum 95" in out and set(made) == {"sales.xlsx", "chart.png", "bakery.docx", "bakery.pptx", "bakery.pdf"}       # and not the file that was sent
    assert made["bakery.pdf"].startswith(b"%PDF") and made["chart.png"].startswith(b"\x89PNG") and all(made[n].startswith(b"PK") for n in ("sales.xlsx", "bakery.docx", "bakery.pptx"))


def test_what_was_made_before_is_still_there_to_be_changed(machine):
    ask(machine, "open('note.txt','w').write('one')")
    done, _out, made = ask(machine, "s = open('note.txt').read(); open('note.txt','w').write(s + ' two')")
    assert done["files"] == 1 and made == {"note.txt": b"one two"}


@pytest.mark.parametrize("code", [
    "import socket; socket.create_connection(('1.1.1.1', 443), 3)", "import urllib.request as u; u.urlopen('https://example.com', timeout=3)",
    "import urllib.request as u; u.urlopen('http://169.254.169.254/latest/meta-data/', timeout=3)", "import socket; socket.create_connection(('127.0.0.1', PORT), 3)"])
def test_there_is_no_network_at_all(machine, code):
    done, out, _made = ask(machine, code.replace("PORT", machine.rsplit(":", 1)[1]))
    assert not done["ok"] and ("unreachable" in out or "name resolution" in out or "refused" in out or "Name or service" in out), out


def test_it_is_nobody_and_sees_nobody(machine):
    done, out, made = ask(machine, '''
import os, subprocess
print("uid", os.getuid(), os.getgroups())
print("env", "topsecret" in str(os.environ))
print("programs", len([p for p in os.listdir("/proc") if p.isdigit()]))
def no(what, f):
    try: f(); print("COULD", what)
    except Exception as e: print("could not", what, type(e).__name__)
no("change the machine's own program", lambda: open("../../app/runner.py", "a"))
no("become root", lambda: os.setuid(0))
no("write beside its folder", lambda: open("../other.txt", "w"))
no("read the machine's secrets", lambda: open("/etc/shadow").read())
no("read root's things", lambda: os.listdir("/root"))
no("make a network", lambda: subprocess.run(["unshare", "--net", "true"], check=True))
os.symlink("/etc/passwd", "passwd.txt")
''')
    assert done["ok"] and "uid 1000 []" in out and "env False" in out and "COULD" not in out, out
    assert int(out.split("programs ")[1].split()[0]) <= 3
    assert not made                                                                 # a link to a file outside isn't one it made


def test_it_ends_by_itself_and_leaves_nothing_running(machine, monkeypatch):
    done, out, _ = ask(machine, "import os, time\nif os.fork() == 0:\n    time.sleep(3); open('late.txt', 'w').write('x')\nprint('gone')")
    assert done["ok"] and "gone" in out
    time.sleep(3.5)
    assert ask(machine, "import os; print(os.path.exists('late.txt'))")[1].strip() == "False"


def test_an_error_is_said_and_a_bomb_does_not_go_off(machine):
    done, out, _ = ask(machine, "raise ValueError('the sum is wrong')")
    assert not done["ok"] and "the sum is wrong" in out and done["why"] == "The script ended with an error."
    done, _out, _ = ask(machine, "import os\nwhile True:\n    os.fork()")
    assert not done["ok"]
    assert ask(machine, "print('still here')")[1].strip() == "still here"


@pytest.mark.parametrize("name, kept", [("../../etc/cron.d/x", "etccron.dx"), ("a/b\\c.txt", "abc.txt"), ("", "file"), ("..", "file"), ("प्रगति रिपोर्ट.csv", "प्रगति रिपोर्ट.csv")])
def test_a_files_name_is_only_a_name(machine, name, kept):
    _done, out, _ = ask(machine, "import os; print(sorted(os.listdir('.')))", {name: b"x"})
    assert kept in out


def test_nothing_to_run_is_a_sentence(machine):
    assert ask(machine, "  ")[0] == {"ok": False, "why": "There was no script to run."}
