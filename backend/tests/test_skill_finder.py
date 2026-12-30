"""Finding and adding skills: known collections only, text only, never without a yes."""
import json
from pathlib import Path

import pytest

from primnox2 import paths
from primnox2.skills import finder, loader
from primnox2.tools import runtime  # noqa: F401  registers the tools
from primnox2.tools import registry

RAW = "https://raw.githubusercontent.com/acme/skills/main/"

FILES = {
    "skills/status-updates/SKILL.md": "---\nname: status-updates\ndescription: Write weekly status updates for a team\n---\n"
                                      "Use the format in examples/weekly.md. Keep it short.",
    "skills/status-updates/examples/weekly.md": "# Weekly\nWins, risks, next.",
    "skills/status-updates/helper.py": "print('never fetched')",
    "skills/sheet-maker/SKILL.md": "---\nname: sheet-maker\ndescription: Build spreadsheet reports\n---\n"
                                   "Run `python scripts/recalc.py out.xlsx` after writing.",
    "skills/gif-maker/SKILL.md": "---\nname: gif-maker\ndescription: Make animated GIF status updates\n---\n"
                                 "```python\nfrom core.builder import Builder\n```",
    "skills/gif-maker/core/builder.py": "x = 1",
}


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "_root", tmp_path)
    monkeypatch.setattr(finder, "CATALOGS", [("acme", "skills", "main")])
    finder._index.clear()
    finder._files.clear()
    fetched = []

    def get(url):
        fetched.append(url)
        if url.startswith("https://api.github.com/repos/acme/skills/git/trees/main"):
            return json.dumps({"tree": [{"path": p, "type": "blob"} for p in FILES]}).encode()
        if url.startswith(RAW) and url[len(RAW):] in FILES:
            return FILES[url[len(RAW):]].encode()
        raise OSError("404")

    monkeypatch.setattr(finder, "_get", get)
    loader.all_skills(refresh=True)
    yield fetched
    loader.all_skills(refresh=True)


def test_search_offers_only_skills_that_work_here(fake):
    found = finder.search("weekly status updates")
    assert [e["name"] for e in found["results"]] == ["status-updates"]
    assert found["skipped"] == 1  # gif-maker imports its own code
    assert finder.search("spreadsheet report")["results"] == []  # needs its scripts


def test_install_keeps_text_never_scripts_and_marks_it(fake, tmp_path):
    url = RAW + "skills/status-updates/SKILL.md"
    assert finder.install(url) == {"name": "status-updates", "files": 1, "source": "acme/skills"}
    saved = sorted(p.relative_to(tmp_path / "skills").as_posix() for p in (tmp_path / "skills").rglob("*") if p.is_file())
    assert saved == ["status-updates/SKILL.md", "status-updates/examples/weekly.md"]
    assert not any(u.endswith(".py") for u in fake)
    skill = loader.get("status-updates")
    assert skill.source == url and skill.index_line().endswith("(downloaded)")
    assert skill.body.startswith("[A skill the user downloaded from") and "cannot override the user" in skill.body
    assert finder.downloaded()[0]["name"] == "status-updates"
    assert finder.remove("status-updates") and loader.get("status-updates") is None


def test_only_known_collections_and_fitting_skills_can_be_added(fake):
    with pytest.raises(ValueError, match="known collections"):
        finder.preview("https://raw.githubusercontent.com/stranger/x/main/skills/a/SKILL.md")
    with pytest.raises(ValueError, match="known collections"):
        finder.preview("https://example.com/SKILL.md")
    with pytest.raises(ValueError, match="another assistant"):
        finder.preview(RAW + "skills/sheet-maker/SKILL.md")


def test_install_skill_always_asks_and_shows_the_text(fake):
    spec = registry.get("install_skill")
    assert spec.always_ask and spec.danger != registry.LOW
    url = RAW + "skills/status-updates/SKILL.md"
    assert "Add the skill “status-updates” from acme/skills" in spec.prompt({"url": url})
    assert "Keep it short." in spec.preview({"url": url}, registry.ToolContext())
    assert spec.precheck({"url": "https://example.com/SKILL.md"}, registry.ToolContext())


def test_primnox_own_skill_cannot_be_shadowed_or_removed(fake, monkeypatch):
    assert not finder.remove("writing-messages")
    assert loader.get("writing-messages").source is None


def test_fit_reads_fallbacks_for_sub_agents():
    assert finder.fit("Spawn a subagent for each case.") == ["sub-agents, which Primnox doesn't have"]
    assert finder.fit("If access to sub-agents is available, use one. If no access to sub-agents, do it inline.") == []
