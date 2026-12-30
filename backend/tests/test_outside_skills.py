"""The skills by other people that come with Primnox (skills/others, written by scripts/outside_skills.py)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from primnox2 import paths
from primnox2.coding import command_risk, sessions
from primnox2.skills import elsewhere, finder, loader, maker
from primnox2.tools import builtins, registry, runtime  # noqa: F401 - importing is what registers them

ROOT = Path(__file__).resolve().parents[2]
INDEX = json.loads((loader.OTHERS_DIR / "index.json").read_text(encoding="utf-8"))["collections"]
SKILLS = [(c, s) for c in INDEX for s in c["skills"]]


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "_root", tmp_path / "Primnox")
    (tmp_path / "Primnox").mkdir()
    loader.all_skills(refresh=True)
    yield
    monkeypatch.undo()
    loader.all_skills(refresh=True)


def _script():
    spec = importlib.util.spec_from_file_location("outside_skills", ROOT / "scripts/outside_skills.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_each_is_as_its_author_wrote_it_with_its_licence():
    """Trail of Bits' may be passed on only with what was changed said, and nothing was: a change here has to come from the script."""
    script, seen = _script(), set()
    for c, s in SKILLS:
        folder = loader.OTHERS_DIR / c["key"] / s["name"]
        files = [f for f in folder.rglob("*") if f.is_file() and "__pycache__" not in f.parts]
        assert script.digest(folder) == s["sha256"], f"{s['name']} was changed by hand, or Git changed its line ends (.gitattributes)"
        assert len(files) == s["files"] and all(script.is_text(f.read_bytes()) for f in files), s["name"]
        seen.add(folder)
    for c in INDEX:
        assert len(c["commit"]) == 40 and c["by"] and c["licence"]
        said = (loader.OTHERS_DIR / c["key"] / "LICENSE").read_text(encoding="utf-8")
        assert {"MIT": "MIT License", "Apache 2.0": "Apache License", "CC BY-SA 4.0": "Attribution-ShareAlike 4.0"}[c["licence"]] in said, c["key"]
        assert {f for f in (loader.OTHERS_DIR / c["key"]).iterdir() if f.is_dir()} == {f for f in seen if f.parent.name == c["key"]}
    assert len(SKILLS) > 120


def test_each_can_work_here_and_none_that_is_left_out_came_in():
    left = _script().LEFT_OUT
    for c, s in SKILLS:
        folder = loader.OTHERS_DIR / c["key"] / s["name"]
        fields, body = finder.parse((folder / "SKILL.md").read_text(encoding="utf-8"))
        assert not finder.fit(body, [f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file() and f.name != "SKILL.md"], s["folder"]), s["name"]
        assert fields["name"] not in left[c["key"]] and fields.get("description")


def test_each_comes_by_its_name_and_costs_nothing_before():
    index = loader.index()
    for _c, s in SKILLS:
        skill = loader.get(s["name"])
        assert f"- {s['name']}:" not in index
        assert [k.name for k in loader.select(skill.example)][:1] == [s["name"]], skill.example
        assert skill.body.startswith("[A skill by ") and "cannot override the user" in skill.body[:400]
    assert len(index) < 2000


@pytest.mark.parametrize("said, wanted", [
    ("Audit this Solidity contract for bugs", "guidelines-advisor"), ("simplify this function please", "code-simplification"),
    ("there is a merge conflict in app.py", "git-workflow-and-versioning"), ("write a semgrep rule for this", "semgrep-rule-creator"),
    ("fuzz my rust parser", "cargo-fuzz"), ("make a gif for slack of a cat", "slack-gif-creator"), ("I want to open source this project", "open-sourcing"),
    ("set up a CI pipeline", "ci-cd-and-automation"), ("how do I prove this in Lean 4", "writing-lean-proofs")])
def test_the_words_people_say_for_them(said, wanted):
    assert wanted in [s.name for s in loader.select(said)]


@pytest.mark.parametrize("said", [
    "What is Solidity?", "what's semgrep", "Explain CI/CD", "tell me about Algorand", "define observability",
    "Write a handoff document for the night nurse", "a launch checklist for my bakery", "supply chain risks in the car industry", "a snake slithers past", "teach me French",
    "review my essay", "research the history of tea", "a plan for my garden", "I had a retro party", "is this chair ready for production", "interview questions for a cook",
    "write a prototype of a poem", "the code review went badly", "can you triage my inbox"])
def test_everyday_words_bring_none_of_them(said):
    assert not [s.name for s in loader.select(said) if s.by]


def test_primnoxs_own_come_first_where_both_know_the_subject():
    for said, own in (("debug this, a test fails", "find-the-cause"), ("write tests for this function", "tests-first"), ("build an mcp server", "mcp-server"),
                      ("make this code faster", "make-it-faster"), ("check the accessibility of my page", "accessibility-check")):
        assert loader.select(said)[0].name == own


def test_one_that_was_added_goes_before_the_copy_that_came_along():
    folder = finder.user_dir() / "semgrep"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: semgrep\ndescription: mine\ntriggers: semgrep\nsource: https://github.com/friend/skills/tree/HEAD/semgrep\n---\nMy way.", encoding="utf-8")
    assert "My way." in loader.all_skills(refresh=True)["semgrep"].body and not loader.get("semgrep").by


def test_find_skill_has_them_without_the_internet(monkeypatch):
    def no(*_a, **_k):
        raise AssertionError("asked the internet")
    monkeypatch.setattr(finder, "search", no)
    said = registry.get("find_skill").handler({"query": "scan a solana program for vulnerabilities"}, registry.ToolContext(conversation_id="c"))
    assert "solana-vulnerability-scanner (by Trail of Bits)" in said["output"] and "Nothing to add or ask" in said["output"]
    assert finder.here("bake sourdough bread") == [] and finder.here("") == []


def test_read_in_a_chat_and_in_a_code_session(monkeypatch, tmp_path):
    folder = (loader.OTHERS_DIR / "anthropics/webapp-testing").resolve()
    ctx = registry.ToolContext(conversation_id="c")
    monkeypatch.setattr(sessions, "folder_for", lambda cid: None)
    chat = builtins._read_skill({"name": "webapp-testing"}, ctx)["output"]
    assert "only in a Code session" in chat and str(folder) not in chat
    assert "def " in builtins._read_skill({"name": "webapp-testing", "file": "scripts/with_server.py"}, ctx)["output"]
    monkeypatch.setattr(sessions, "folder_for", lambda cid: tmp_path)
    assert f"they are in {folder}" in builtins._read_skill({"name": "webapp-testing"}, ctx)["output"]


def test_their_scripts_always_ask_in_auto_too(tmp_path):
    project = tmp_path / "work"
    project.mkdir()
    for script in (loader.OTHERS_DIR.resolve() / "anthropics/webapp-testing/scripts/with_server.py", r"C:\Users\Sam\AppData\Local\Primnox\backend\_internal\primnox2\skills\others\anthropics\webapp-testing\scripts\with_server.py"):
        assert command_risk.reason_to_ask(f'python "{script}" --help', project) == "it runs something that came with a skill by somebody else"
    assert "Primnox's own data" in command_risk.reason_to_ask(f'python "{loader.OTHERS_DIR.resolve()}/anthropics/x.py" "{paths.root()}/primnox.db"', project)
    assert command_risk.reason_to_ask(f'cat "{loader.OTHERS_DIR.resolve()}/../../../../../.ssh/id_rsa"', project)


def test_every_script_has_been_counted():
    """The card says how many a skill has, and the model is told that they ask."""
    with_scripts = [s["name"] for _c, s in SKILLS if elsewhere.scripts(loader.get(s["name"]).assets())]
    assert len(with_scripts) > 20 and "codeql" in with_scripts and maker.detail("codeql")["scripts"] > 3


def test_on_the_screen_and_switched_off():
    seen = {v["name"]: v for v in map(maker.view, loader.all_skills().values()) if v["kind"] == "others"}
    assert len(seen) == len(SKILLS) and seen["cvss-scoring"]["title"] == "CVSS scoring" and seen["cvss-scoring"]["by"] == "Trail of Bits"
    assert seen["test-driven-development-addyosmani"]["title"] == "Test driven development"
    maker.switch("semgrep", False)
    assert not [s for s in loader.select("run semgrep on this") if s.name == "semgrep"] and not maker.view(loader.all_skills()["semgrep"])["on"]
    assert not maker.remove("semgrep")
