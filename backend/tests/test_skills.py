"""Skill loading, selection, and supporting-file access.

Selection is what decides which instructions a turn is given, and it had no
tests at all before `frontend-slides` was vendored in — at which point two
skills started claiming the same sentences and the defect was immediate.
"""
from __future__ import annotations

import pytest

from primnox2.skills import loader
from primnox2.tools import registry
from primnox2.tools import runtime  # noqa: F401 — importing is what registers the builtins


@pytest.fixture(autouse=True)
def fresh_skills():
    loader.all_skills(refresh=True)
    yield


def test_both_shipped_skills_load():
    names = set(loader.all_skills())
    assert {"frontend-slides", "themed-documents"} <= names


def test_the_always_on_index_stays_small():
    """One line per skill is charged to every turn forever, including the ones
    that will never make a document."""
    index = loader.index()
    assert "frontend-slides" in index and "themed-documents" in index
    assert "design-routes" in index, "both slide paths should be discoverable"
    # Seven skills, 709 chars. Two paths to slides: code generation (35-40% on
    # 0.5B) via themed-documents, and design routing (70-85% target) via
    # design-routes. The index cost is still an order of magnitude under
    # inlining the bodies.
    # Eighteen skills since 2026-12-16 (design, backend, diagrams, spreadsheets): about 450 tokens.
    assert len(index) < 2000, f"skill index has grown to {len(index)} chars"
    for line in index.splitlines():
        if line.startswith("- "):
            assert len(line) < 110, f"a description sprawled: {line}"


# ── selection ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("request_text, expected", [
    ("make me an animated html deck about mars", "frontend-slides"),
    # A deck is PowerPoint unless HTML or animation is asked for (2026-12-20).
    ("create a pitch deck for investors", "pptx"),
    ("make an html deck about AI", "frontend-slides"),
    ("can you do a deck about our Q3 numbers", "pptx"),
    ("convert pptx to html", "frontend-slides"),
    ("build a pptx report", "pptx"),
    ("write a pdf briefing", "themed-documents"),
    ("make a slide deck", "pptx"),
    ("make me a deck about volcanoes", "pptx"),
])
def test_the_more_specific_skill_wins(request_text, expected):
    chosen = loader.select(request_text)
    assert [s.name for s in chosen] == [expected], (
        f"{request_text!r} selected {[s.name for s in chosen]}")


def test_competing_skills_do_not_both_load():
    """Regression: themed-documents declares the bare word `deck`, a substring
    of every deck phrase, so it rode along on every frontend-slides request and
    the model got instructions for two different output formats at once."""
    for text in ("create a pitch deck", "build an html deck", "keynote slides"):
        assert len(loader.select(text)) <= 1, text


@pytest.mark.parametrize("request_text, expected", [
    ("what is the average of column B in this csv", "data-analysis"),
    ("analyse this spreadsheet for a correlation", "data-analysis"),
    ("draw a flowchart of the pipeline", "diagrams"),
    ("make a spreadsheet to track rent", "spreadsheets"),
    ("put this in excel", "spreadsheets"),
    ("redesign my landing page", "ui-design"),
    ("make it look better", "ui-design"),
    ("write a rest api for bookings", "backend-building"),
    ("add a webhook for payments", "backend-building"),
    ("remember that I work on Windows", "memory-and-recall"),
    ("search the knowledge graph for ingest_bytes", "memory-and-recall"),
    ("run the tests", "running-commands"),
    ("can you do git status", "running-commands"),
])
def test_the_added_skills_are_reachable(request_text, expected):
    """A skill nothing selects is a skill that exists only in the index, where
    it is pure cost."""
    chosen = loader.select(request_text)
    assert chosen[0].name == expected
    assert [s.name for s in chosen[1:]] == chosen[0].along      # nothing but its own companions


def test_no_two_skills_claim_the_same_trigger():
    """Identical triggers tie on specificity, so both bodies load and the model
    is handed two sets of instructions for one sentence. Overlap has to be by
    length — `deck` vs `html deck` — never by collision."""
    seen: dict[str, str] = {}
    for skill in loader.all_skills().values():
        for trigger in skill.triggers:
            assert trigger not in seen, (
                f"{trigger!r} is claimed by both {seen[trigger]} and {skill.name}")
            seen[trigger] = skill.name


def test_an_unrelated_request_selects_nothing():
    assert loader.select("what is the capital of Peru") == []
    assert loader.select("") == []
    assert loader.select("explain recursion in two sentences") == []


def test_selection_stays_within_the_inline_budget():
    """Bodies are inlined into the prompt, so selection is prompt size."""
    for text in ("deck", "slides presentation pdf docx chart html deck"):
        total = sum(len(s.body) for s in loader.select(text))
        assert total <= loader.INLINE_BUDGET_CHARS or len(loader.select(text)) == 1


def test_the_deck_body_stays_small_enough_for_a_small_model():
    """Length is the lever, not wording. Measured on qwen2.5:0.5b, 20 runs each
    through the real system prompt: a 4,967-char body produced 0 decks; trimmed
    to 1,262 chars produces 7-8 decks (35-40% success). Everything past the
    opening template belongs in a supporting file where only turns that need it
    pay for it."""
    body = loader.get("themed-documents").body
    assert len(body) < 1800, f"themed-documents body is {len(body)} chars"


def test_themed_documents_ships_what_its_body_points_at():
    skill = loader.get("themed-documents")
    assert set(skill.assets()) >= {"layouts.md", "pdf-and-word.md"}
    assert skill.read_asset("layouts.md")
    assert skill.read_asset("pdf-and-word.md")


# ── supporting files ─────────────────────────────────────────────────────────
def test_frontend_slides_ships_its_stylesheet():
    """Its instructions say to include this file's full contents in every deck,
    so a deck built without it is broken by the skill's own definition."""
    skill = loader.get("frontend-slides")
    css = skill.read_asset("viewport-base.css")
    assert css and "1920" in css


def test_templates_came_across():
    skill = loader.get("frontend-slides")
    assets = skill.assets()
    designs = [a for a in assets if a.endswith("/design.md")]
    assert len(designs) >= 30, f"only {len(designs)} templates vendored"


def test_path_traversal_is_refused():
    skill = loader.get("frontend-slides")
    for attack in ("../../../../Windows/System32/drivers/etc/hosts",
                   "..\\..\\..\\loader.py",
                   "/etc/passwd"):
        assert skill.read_asset(attack) is None, attack


def test_only_declared_suffixes_are_readable():
    """The skill ships shell scripts. Reading files out of a skill directory is
    not a general file-read tool."""
    skill = loader.get("frontend-slides")
    assert skill.read_asset("scripts/export-pdf.sh") is None
    assert skill.read_asset("LICENSE") is None


# ── the tool the model actually calls ────────────────────────────────────────
def test_read_skill_lists_its_supporting_files():
    ctx = registry.ToolContext()
    out = registry.get("read_skill").handler({"name": "frontend-slides"}, ctx)
    assert out["status"] == "success"
    assert "viewport-base.css" in out["output"], \
        "the model is never told the supporting files exist"


def test_read_skill_returns_one_supporting_file():
    ctx = registry.ToolContext()
    out = registry.get("read_skill").handler(
        {"name": "frontend-slides", "file": "viewport-base.css"}, ctx)
    assert out["status"] == "success"
    assert "1920" in out["output"]


def test_read_skill_rejects_an_unknown_file_without_crashing():
    ctx = registry.ToolContext()
    out = registry.get("read_skill").handler(
        {"name": "frontend-slides", "file": "nope.css"}, ctx)
    assert out["status"] == "error"


# ── skills that go together ──────────────────────────────────────────────────
@pytest.mark.parametrize("request_text, expected", [
    ("build me a small app to split a bill", ["interactive-apps", "ui-design", "ui-feel"]),
    ("make a dashboard of my sales", ["interactive-apps", "ui-design", "ui-feel"]),
    ("build a full stack app for bookings", ["ui-design", "ui-feel", "backend-building"]),
    ("a rest api with a nice ui", ["backend-building", "ui-design"]),
    ("the menu feels sluggish, fix it", ["ui-feel"]),
    ("a recipe page that looks like apple", ["apple-style", "ui-design", "ui-feel"]),
    ("redo it in ios style", ["apple-style", "ui-design", "ui-feel"]),
    ("how do apples grow", []),
])
def test_an_app_is_built_with_the_design_rules(request_text, expected):
    """Alternatives compete; these do not. An app without the design skill came out as
    a bare page, and one with only the design skill stored it where nothing runs."""
    assert [s.name for s in loader.select(request_text)] == expected


def test_every_companion_exists():
    skills = loader.all_skills()
    for s in skills.values():
        for name in s.along + s.pairs:
            assert name in skills, f"{s.name} names {name}, which is not a skill"


def test_apple_style_colours_can_be_read():
    """Seen through where they are see-through, on the page and on a cell, light and dark."""
    import re

    from primnox2.artifacts.review import contrast
    tokens = dict(re.findall(r"--([\w-]+): light-dark\((.+?)\);", loader.get("apple-style").body))

    def solid(css: str, under: str) -> str:
        if css.startswith("#"):
            h = css[1:]
            return "#" + ("".join(c * 2 for c in h) if len(h) == 3 else h)
        r, g, b, a = (float(v) for v in re.findall(r"[\d.]+", css))
        ground = [int(under[i:i + 2], 16) for i in (1, 3, 5)]
        return "#" + "".join(f"{round(a * c + (1 - a) * u):02x}" for c, u in zip((r, g, b), ground))

    def side(name: str, dark: int) -> str:
        return re.split(r",\s*(?![^()]*\))", tokens[name])[dark]
    for dark in (0, 1):
        for ground in ("bg", "cell"):
            under = solid(side(ground, dark), "#000000")
            for ink in ("label", "label-2", "accent-text", "danger"):
                got = contrast(solid(side(ink, dark), under), under)
                assert got >= 4.5, f"{ink} on {ground}, {'dark' if dark else 'light'}: {got:.2f}:1"
        assert contrast("#ffffff", solid(side("accent", dark), "#000000")) >= 4.5


@pytest.mark.parametrize("name", ["ui-feel", "apple-style"])
def test_a_skill_built_on_someone_elses_work_carries_their_licence(name):
    skill = loader.get(name)
    assert "MIT License" in (skill.root / "LICENSE").read_text(encoding="utf-8")
    assert "github.com/" in skill.body and "MIT" in skill.body


def test_every_direction_the_design_skill_offers_can_be_read():
    """Colours given to the model as safe have to be. Text, muted text and the main
    button's words at 4.5:1, on the page and on its surfaces."""
    import re

    from primnox2.artifacts.review import contrast
    rows = re.findall(r"^\| (\w+) \|[^|]+\| (#\w+) \| (#\w+) \| (#\w+) \| (#\w+) \| (#\w+) \| (#\w+) \| (#\w+) \|",
                      loader.get("ui-design").body, re.M)
    assert len(rows) == 9
    for name, page, surface, text, muted, _line, accent, on_accent in rows:
        for what, ink, ground in (("text", text, page), ("text", text, surface), ("muted", muted, page),
                                  ("muted", muted, surface), ("on accent", on_accent, accent), ("accent", accent, page)):
            assert contrast(ink, ground) >= 4.5, f"{name}: {what} {ink} on {ground} is {contrast(ink, ground):.2f}:1"


@pytest.mark.parametrize("theme", [t for t in __import__("primnox2.sandbox.doc_themes", fromlist=["THEMES"]).THEMES])
def test_a_cover_can_be_read_on_every_theme(theme, tmp_path):
    from primnox2.artifacts import review
    from primnox2.sandbox import doc_themes
    d = doc_themes.Deck(str(tmp_path / "a.pptx"), theme=theme, title="A title", subtitle="What it is about", footer="Foot")
    d.section("Part one", "What comes next", number="01").kpi("Numbers", [("Days", "3"), ("Cost", "40")])
    d.table("Costs", [["What", "Cost"], ["Boat", "100"]]).bullets("Points", ["One", "Two"])
    d.save()
    assert [n for n in review.review_pptx(tmp_path / "a.pptx") if "faint" in n] == []
