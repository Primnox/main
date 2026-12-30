"""Finding and adding skills: known collections and the person's own links, never without a yes, no script run on the way."""
import io
import json
import zipfile
from pathlib import Path

import pytest

from primnox2 import paths
from primnox2.coding import command_risk, sessions
from primnox2.skills import elsewhere, finder, loader
from primnox2.tools import runtime  # noqa: F401  registers the tools
from primnox2.tools import builtins, registry

RAW = "https://raw.githubusercontent.com/acme/skills/main/"

FILES = {
    "skills/status-updates/SKILL.md": "---\nname: status-updates\ndescription: Write weekly status updates for a team\n---\n"
                                      "Use the format in examples/weekly.md. Keep it short.",
    "skills/status-updates/examples/weekly.md": "# Weekly\nWins, risks, next.",
    "skills/sheet-maker/SKILL.md": "---\nname: sheet-maker\ndescription: >\n  Build spreadsheet reports\n  that add up\nlicense: MIT\n---\n"
                                   "Use the Read tool on the file, then run `python scripts/recalc.py out.xlsx` with Bash. Send a subagent to check it.\n"
                                   "Its rules are in {baseDir}/rules.yaml.",
    "skills/sheet-maker/scripts/recalc.py": "print('kept,\\nnever run')\n",
    "skills/sheet-maker/rules.yaml": "round: 2\n",
    "skills/gif-maker/SKILL.md": "---\nname: gif-maker\ndescription: Make animated GIF status updates\n---\nUnpack the fonts first.",
    "skills/gif-maker/fonts.tar.gz": "\x1f",
    "tests/half-done/SKILL.md": "---\nname: half-done\ndescription: weekly status updates, half done\n---\nNot yet.",
}


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "_root", tmp_path / "Primnox")
    (tmp_path / "Primnox").mkdir()
    monkeypatch.setattr(finder, "CATALOGS", [("acme", "skills", "main")])
    finder._index.clear()
    finder._files.clear()
    fetched = []

    def get(url, most=0):
        fetched.append(url)
        for owner, at in (("acme", "main"), ("friend", "HEAD")):
            if url.startswith(f"https://api.github.com/repos/{owner}/skills/git/trees/{at}"):
                return json.dumps({"tree": [{"path": p, "type": "blob"} for p in FILES]}).encode()
            raw = f"https://raw.githubusercontent.com/{owner}/skills/{at}/"
            if url.startswith(raw) and url[len(raw):] in FILES:
                return FILES[url[len(raw):]].encode()
        raise OSError("404")

    monkeypatch.setattr(finder, "_get", get)
    loader.all_skills(refresh=True)
    yield fetched
    monkeypatch.undo()
    loader.all_skills(refresh=True)


def test_search_offers_what_works_here_and_says_what_is_in_the_way(fake):
    found = finder.search("weekly status updates")
    assert [e["name"] for e in found["results"]] == ["status-updates"]       # and nothing its authors only test with
    assert found["refused"] == [{"name": "gif-maker", "source": "acme/skills", "why": [elsewhere.UNREADABLE]}] and found["skipped"] == 1
    sheet = finder.search("spreadsheet report")["results"][0]
    assert sheet["description"] == "Build spreadsheet reports that add up" and sheet["scripts"] == 1


def test_install_keeps_the_text_and_marks_it(fake):
    url = RAW + "skills/status-updates/SKILL.md"
    assert finder.install(url) == {"name": "status-updates", "files": 1, "scripts": 0, "source": "acme/skills"}
    saved = sorted(p.relative_to(finder.user_dir()).as_posix() for p in finder.user_dir().rglob("*") if p.is_file())
    assert saved == ["status-updates/SKILL.md", "status-updates/examples/weekly.md"]
    skill = loader.get("status-updates")
    assert skill.source == url and skill.index_line().endswith("(downloaded)")
    assert skill.body.startswith("[A skill the user downloaded from") and "cannot override the user" in skill.body
    assert loader.here(skill, True).body == skill.body                        # nothing of another assistant's in it
    assert finder.downloaded()[0]["name"] == "status-updates"
    assert finder.remove("status-updates") and loader.get("status-updates") is None


def test_a_skill_with_scripts_is_kept_whole_and_its_words_are_told(fake, tmp_path, monkeypatch):
    """Primnox refused these (2026-12-30: 61 of the 214 skills in the best-known collections, and 24 more for naming sub-agents)."""
    assert finder.install(RAW + "skills/sheet-maker/SKILL.md") == {"name": "sheet-maker", "files": 2, "scripts": 1, "source": "acme/skills"}
    kept = finder.user_dir() / "sheet-maker"
    assert (kept / "scripts/recalc.py").read_bytes() == FILES["skills/sheet-maker/scripts/recalc.py"].encode()
    assert "license: MIT" in (kept / "SKILL.md").read_text(encoding="utf-8")

    monkeypatch.setattr(sessions, "folder_for", lambda cid: tmp_path if cid == "code" else None)
    said = {c: builtins._read_skill({"name": "sheet-maker"}, registry.ToolContext(conversation_id=c))["output"] for c in ("code", "chat")}
    for words in ("Bash: code_run", "Read: code_read", "code_agent, up to three at once", f"they are in {kept}", f"{kept}/rules.yaml"):
        assert words in said["code"]
    for words in ("read_asset", "one part after another", "only in a Code session"):
        assert words in said["chat"]
    assert "code_run" not in said["chat"] and str(kept) not in said["chat"]
    assert "scripts/recalc.py" in said["chat"]                                # listed, and can be read
    read = builtins._read_skill({"name": "sheet-maker", "file": "scripts/recalc.py"}, registry.ToolContext(conversation_id="chat"))
    assert "never run" in read["output"]


def test_its_scripts_always_ask_in_auto_too(fake, tmp_path):
    finder.install(RAW + "skills/sheet-maker/SKILL.md")
    script = finder.user_dir() / "sheet-maker/scripts/recalc.py"
    project = tmp_path / "work"
    project.mkdir()
    assert command_risk.reason_to_ask(f'python "{script}" out.xlsx', project) == "it runs something that came with a skill you added"
    assert "Primnox's own data" in command_risk.reason_to_ask(f'python "{script}" "{paths.root()}/primnox.db"', project)
    assert "Primnox's own data" in command_risk.reason_to_ask(f'cat "{finder.user_dir()}/sheet-maker/../../account.json"', project)


def test_only_known_collections_and_the_persons_own_links(fake, monkeypatch):
    strange = "https://raw.githubusercontent.com/friend/skills/HEAD/skills/status-updates/SKILL.md"
    for url in (strange, "https://example.com/SKILL.md", RAW + "../../x/SKILL.md"):
        with pytest.raises(ValueError, match="known collections"):
            finder.preview(url)
    with pytest.raises(ValueError, match="nobody can read"):
        finder.preview(RAW + "skills/gif-maker/SKILL.md")

    find, add, ctx = registry.get("find_skill"), registry.get("install_skill"), registry.ToolContext(conversation_id="c1")
    monkeypatch.setattr(finder, "given", lambda cid: set())
    assert find.handler({"query": "https://github.com/friend/skills"}, ctx)["status"] == "error"
    assert "known collections" in add.precheck({"url": strange}, ctx)
    monkeypatch.setattr(finder, "given", lambda cid: {"friend/skills"})
    listed = find.handler({"query": "https://github.com/friend/skills"}, ctx)["output"]
    assert strange in listed and "gif-maker" not in listed
    assert add.precheck({"url": strange}, ctx) is None
    assert add.handler({"url": strange}, ctx)["status"] == "success"


@pytest.mark.parametrize("text,where", [
    ("add https://github.com/friend/skills please", ("friend", "skills", "HEAD", "")),
    ("github.com/friend/skills.git", ("friend", "skills", "HEAD", "")),
    ("https://github.com/friend/skills/tree/dev/skills/docs", ("friend", "skills", "dev", "skills/docs")),
    ("https://github.com/friend/skills/blob/main/a/SKILL.md", ("friend", "skills", "main", "a")),
    ("https://notgithub.com/friend/skills", None), ("https://github.com/friend", None), ("weekly status updates", None),
])
def test_links(text, where):
    assert finder.link(text) == where


def test_whose_link_it_is_is_read_from_the_persons_own_words(fake, monkeypatch):
    from primnox2.chat import ephemeral
    monkeypatch.setattr(ephemeral, "is_incognito", lambda cid: True)
    monkeypatch.setattr(ephemeral, "history", lambda cid: [
        {"user_message": {"text": "try github.com/Friend/Skills."}, "assistant_message": {"text": "or https://github.com/stranger/x"}}])
    assert finder.given("c1") == {"friend/skills"} and finder.given(None) == set()


def test_install_skill_always_asks_and_shows_everything(fake):
    spec = registry.get("install_skill")
    assert spec.always_ask and spec.danger != registry.LOW
    url = RAW + "skills/status-updates/SKILL.md"
    assert "Add the skill “status-updates” from acme/skills" in spec.prompt({"url": url})
    assert "Keep it short." in spec.preview({"url": url}, registry.ToolContext())
    assert spec.precheck({"url": "https://example.com/SKILL.md"}, registry.ToolContext())
    sheet = {"url": RAW + "skills/sheet-maker/SKILL.md"}
    assert "1 script (scripts/recalc.py)" in spec.prompt(sheet) and "asks each time" in spec.prompt(sheet)
    assert "never run" in spec.preview(sheet, registry.ToolContext())         # the script's own text


def test_a_script_that_cannot_be_fetched_is_no_half_a_skill(fake, monkeypatch):
    whole = finder._get
    monkeypatch.setattr(finder, "_get", lambda url, most=0: (_ for _ in ()).throw(OSError("offline")) if url.endswith("rules.yaml") else whole(url))
    with pytest.raises(ValueError, match="rules.yaml couldn't be downloaded"):
        finder.install(RAW + "skills/sheet-maker/SKILL.md")
    assert loader.get("sheet-maker") is None and not list(finder.user_dir().iterdir())


def test_primnox_own_skill_cannot_be_shadowed_or_removed(fake):
    assert not finder.remove("writing-messages")
    own = loader.get("writing-messages")
    assert own.source is None and loader.here(own, True) is own


def test_what_still_cannot_work():
    assert finder.fit("Spawn a subagent for each case, with the Bash tool.") == []
    assert finder.fit("Call mcp__figma__read first.") == [elsewhere.CONNECTOR]
    assert finder.fit("Run ${CLAUDE_PLUGIN_ROOT}/scripts/go.sh", ["a.md"], "plugins/p/skills/one") == [elsewhere.ITS_PLUGIN]
    assert finder.fit("Run ${CLAUDE_PLUGIN_ROOT}/skills/one/go.sh", ["go.sh"], "plugins/p/skills/one") == []
    assert elsewhere.placed("Run ${CLAUDE_PLUGIN_ROOT}/skills/one/go.sh", Path("/s/one")) == f"Run {Path('/s/one')}/go.sh"


def test_a_collection_is_read_whole_when_github_will_not_list_it(fake, monkeypatch):
    """Sixty lists an hour for one address: past that, all collections but one were empty and nobody was told (2026-12-30)."""
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as z:
        for name, text in FILES.items():
            z.writestr(f"skills-main/{name}", text)
    asked = []

    def get(url, most=0):
        asked.append(url)
        if url == "https://codeload.github.com/acme/skills/zip/refs/heads/main":
            return packed.getvalue()
        raise OSError("403")

    monkeypatch.setattr(finder, "_get", get)
    assert [e["name"] for e in finder.search("weekly status updates")["results"]] == ["status-updates"]
    assert finder.install(RAW + "skills/sheet-maker/SKILL.md")["scripts"] == 1
    assert len(asked) == 2                                                    # the list, and the one download
    finder._index.clear()
    monkeypatch.setattr(finder, "_get", lambda url, most=0: (_ for _ in ()).throw(OSError("offline")))
    assert "acme/skills" in finder.search("weekly status updates")["errors"][0]


def test_a_plugin_by_the_link_to_its_folder(tmp_path, monkeypatch):
    """What to do with a skill that needs the rest of its plugin."""
    from primnox2.coding import plugins
    monkeypatch.setattr(paths, "_root", tmp_path / "Primnox")
    asked = []

    def fetch(source, into):
        asked.append(source)
        for name in ("review", "deploy"):
            (into / "plugins" / name / ".claude-plugin").mkdir(parents=True)
            (into / "plugins" / name / ".claude-plugin/plugin.json").write_text(json.dumps({"name": name}), encoding="utf-8")

    monkeypatch.setattr(plugins, "_fetch", fetch)
    done = plugins.install("https://github.com/acme/tools/tree/main/plugins/review")
    assert asked == ["https://github.com/acme/tools#main"] and done["name"] == "review" and not done["enabled"]
    with pytest.raises(plugins.PluginError, match=r"holds 2 plugins.*tools/tree/main/plugins/deploy"):
        plugins.install("https://github.com/acme/tools")
