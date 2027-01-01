"""What a stranger's script can do in there. Run as build.sh made it, by somebody who isn't root, as on Lambda:

    OUT=/var/tmp/primnox-lambda web/machine/lambda/build.sh && python -m pytest web/machine/lambda
"""
import base64
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

BUILT = Path(os.getenv("PRIMNOX_LAMBDA", "/var/tmp/primnox-lambda")) / "files"
pytestmark = pytest.mark.skipif(sys.platform != "linux" or sys.version_info[:2] != (3, 13) or not (BUILT / "handler.py").is_file() or os.getuid() != 0 or not shutil.which("setpriv"), reason="needs build.sh run first, on Linux, with Python 3.13, as root")
HERE = Path(__file__).parent
# As Lambda calls it: one process that is asked again and again, whose environment holds the role's key.
LOOP = "import sys, json; sys.path.insert(0, sys.argv[1]); import handler\nfor line in sys.stdin: print(json.dumps(handler.handle(json.loads(line))), flush=True)"


@pytest.fixture
def machine(tmp_path):
    shutil.copy(HERE / "handler.py", BUILT / "handler.py")
    os.chmod(tmp_path, 0o777)
    for p in tmp_path.parents:
        if str(p).startswith("/tmp/pytest"):
            os.chmod(p, 0o755)
    started = []

    def start(seconds=20):
        p = subprocess.Popen(
            ["setpriv", "--reuid=65534", "--regid=65534", "--clear-groups", "--no-new-privs", sys.executable, "-c", LOOP, str(BUILT)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
            env={"PATH": "/usr/local/bin:/usr/bin:/bin", "MACHINE_WORK": str(tmp_path / "work"), "MACHINE_SECONDS": str(seconds), "AWS_SECRET_ACCESS_KEY": "the-key-of-the-role", "AWS_SESSION_TOKEN": "a-token"})
        started.append(p)

        def ask(code, files=None):
            p.stdin.write(json.dumps({"code": code, "files": [{"name": n, "data": base64.b64encode(d).decode()} for n, d in (files or {}).items()]}) + "\n")
            p.stdin.flush()
            r = json.loads(p.stdout.readline())
            r["files"] = {f["name"]: base64.b64decode(f["data"]) for f in r["files"]}
            return r
        return ask
    yield start
    for p in started:
        p.kill()


MAKE = '''
import pandas as pd, matplotlib.pyplot as plt
from primnox_docs import Report, Doc, Deck
t = pd.read_csv("sales.csv"); t.to_excel("sales.xlsx", index=False)
t.plot.bar(x="month", y="loaves"); plt.title("₹"); plt.savefig("chart.png")
d = Doc("a.docx", title="Bakery"); d.text("One"); d.save()
d = Deck("a.pptx"); d.hero("One", "Two"); d.save()
r = Report("a.pdf", title="₹200 → पानी, నీరు"); r.table([["Day", "काम"], ["Wednesday", "पानी बचाना।"]]); r.save()
print("sum", t.loaves.sum())
'''


def test_it_makes_every_kind(machine):
    r = machine(60)(MAKE, {"sales.csv": b"month,loaves\nJan,40\nFeb,55\n"})
    assert r["ok"], r["out"]
    assert sorted(r["files"]) == ["a.docx", "a.pdf", "a.pptx", "chart.png", "sales.xlsx"]          # and not what it was given
    assert r["files"]["a.pdf"][:5] == b"%PDF-" and "sum 95" in r["out"]
    # Fonts of its own: nothing is a box where the computer has none.
    assert b"NotoSansDevanagari" in r["files"]["a.pdf"] and b"NotoSansTelugu" in r["files"]["a.pdf"]


def test_the_key_of_the_role_is_out_of_reach(machine):
    r = machine()('''
import os, glob
print("mine", [k for k in os.environ if "AWS" in k])
for p in glob.glob("/proc/[0-9]*/environ") + glob.glob("/proc/[0-9]*/mem") + glob.glob("/proc/[0-9]*/maps"):
    if p.split("/")[2] == str(os.getpid()): continue
    try: data = open(p, "rb").read(200000)
    except OSError: continue
    if b"the-key-of-the-role" in data: print("FOUND", p)
''')
    assert r["ok"], r["out"]
    assert "mine []" in r["out"] and "FOUND" not in r["out"]


def test_nothing_is_left_for_the_next_one(machine):
    ask = machine()
    assert ask('''
import os, subprocess, sys
open("mine.txt", "w").write("secret")
subprocess.Popen([sys.executable, "-c", "import os,time; os.setsid(); time.sleep(60)"], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
if os.fork() == 0:
    os.setsid(); os.close(1); os.close(2)
    import time; time.sleep(60)
''', {"in.txt": b"x"})["files"] == {"mine.txt": b"secret"}
    r = ask('''
import os, glob
print("files", os.listdir("."), os.listdir(".."))
print("running", len([p for p in glob.glob("/proc/[0-9]*") if os.stat(p).st_uid == os.getuid() and "sleep(60)" in open(p + "/cmdline").read()]))
''')
    assert "files [] " in r["out"] and "running 0" in r["out"], r["out"]


def test_what_goes_wrong_is_said(machine):
    ask = machine(2)
    r = ask("x = 1\nraise ValueError('the sum')")
    assert not r["ok"] and r["why"] == "The script ended with an error." and "the sum" in r["out"]
    assert ask("import time; print('a', flush=True); time.sleep(30)")["why"] == "It took longer than 2 seconds and was stopped."
    assert ask("")["why"] == "There was no script to run."
    assert ask("import sys; open('a.txt','w').write('x'); sys.exit()")["ok"]


def test_what_is_too_much_for_lambda_is_left_to_the_browser(machine):
    ask = machine()
    r = ask("import os\nopen('a.bin','wb').write(os.urandom(5_000_000))")
    assert r["too_large"] and not r["files"] and not r["ok"]
    r = ask("for n in range(30): open(f'{n}.txt','w').write('x')")
    assert len(r["files"]) == 20 and r["left_out"] == 10
    assert len(ask("print('y' * 500000)")["out"]) == 60_000


@pytest.mark.parametrize("name", ["../../etc/x.txt", "/abs/x.txt", "..", "a\x00b.txt"])
def test_a_name_is_only_a_name(machine, name):
    r = machine()("import os; print(os.listdir('.'), [x for x in os.listdir('..') if x not in ('chat', 'script.py', 'said')])", {name: b"x"})
    assert r["out"].strip().endswith("[]") and "/" not in r["out"], r["out"]
