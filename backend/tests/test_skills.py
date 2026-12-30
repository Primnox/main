"""Skill loading, selection, and supporting-file access.

Selection is what decides which instructions a turn is given, and it had no
tests at all before `frontend-slides` was vendored in — at which point two
skills started claiming the same sentences and the defect was immediate.
"""
from __future__ import annotations

import re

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


# ── cards: one skill of nineteen looks ───────────────────────────────────────
LOOKS = ["anatomy", "ascii", "canvas-ui", "cloud-lab", "css-doodle", "dimensional-drawing", "glsl-studies", "gsap", "hairline",
         "impeccable", "liquid-glass", "looseleaf", "maptoposter", "pixelcore", "shadcn-ui", "spectral", "tegaki", "three-js", "unslop"]


def _picked(text: str) -> dict[str, list[str]]:
    return {s.name: s.dealt for s in loader.select(text)}


def _recipe(card) -> str:
    import re
    found = re.search(r"```html\n(.*?)```", card.body, re.S)
    return found.group(1) if found else ""


def test_every_look_has_its_card_and_its_row():
    skill = loader.get("standout-looks")
    assert [c.name for c in skill.cards] == LOOKS
    for name in LOOKS:
        assert f"`{name}`" in skill.body, f"{name} is missing from the table that chooses"
        assert skill.read_asset(f"cards/{name}.md"), name


@pytest.mark.parametrize("request_text, card", [
    ("make my page look less generic, it looks ai generated", "unslop"),
    ("critique my design", "impeccable"),
    ("draw a technical drawing of this button", "dimensional-drawing"),
    ("add a shadcn dialog to the settings", "shadcn-ui"),
    ("make a page with a ripple effect", "canvas-ui"),
    ("a music player with a frosted glass bar, build it", "liquid-glass"),
    ("Make a page for my tea shop that looks drawn by hand", "looseleaf"),
    ("make a page that tells the story as you scroll", "gsap"),
    ("a thank you page where the title writes itself", "tegaki"),
    ("an isometric illustration for the empty page", "hairline"),
    ("ascii art of a lighthouse for my readme", "ascii"),
    ("make a geometric pattern for a book cover", "css-doodle"),
    ("build a tool that mixes colours like real paint", "spectral"),
    ("a hero with a shader of moving silk", "glsl-studies"),
    ("make a map poster of my run", "maptoposter"),
    ("show the mug in 3d so people can spin it round", "three-js"),
    ("make a pixel art ramen shop", "pixelcore"),
    ("an exploded view that shows how a lock works", "anatomy"),
    ("weather page with a cloudy sky", "cloud-lab"),
    # As people say it, not as a card is named.
    ("a page for my command line backup tool with ascii art", "ascii"),
    ("a page for my paragliding school with a sky full of clouds", "cloud-lab"),
    ("a page for my flower farm with a meadow that moves when you touch it", "canvas-ui"),
    ("a tool that shows what you get when you mix real paint", "spectral"),
    ("show my ceramic teapot in 3D so people can turn it round", "three-js"),
    ("a scroll story about how bread is made", "gsap"),
    ("an isometric room with my books in it", "hairline"),
    ("a scarf shop page with flowing silk behind the title", "glsl-studies"),
    ("a poster of our route for the wedding", "maptoposter"),
    ("a birthday card for my niece like a sketch in crayon", "looseleaf"),
    # Short orders, with nothing that says "make".
    ("pixel art flower shop at night", "pixelcore"),
    ("isometric line art of a small library", "hairline"),
    ("ascii art of my cat", "ascii"),
])
def test_a_look_brings_its_own_card(request_text, card):
    """Picked here, not by the model: asking for the card costs a round trip, ~8 s on a local 7B."""
    picked = _picked(request_text)
    assert picked.get("standout-looks", [None])[0] == card, picked
    assert "ui-design" in picked and "ui-feel" in picked, "a look without the page's own rules is a demo"
    body = next(s.body for s in loader.select(request_text) if s.name == "standout-looks")
    assert body.startswith(loader.get("standout-looks").body)
    assert next(c.body for c in loader.get("standout-looks").cards if c.name == card) in body


@pytest.mark.parametrize("question", [
    "why are clouds white", "why are there volumetric clouds over cities", "what is an 8-bit integer", "explain what a fragment shader does", "how does refraction work",
    "add a hairline under the header", "the photo looks pixelated, fix it", "fix the menu that jumps when I scroll", "rotate it 90 degrees",
    "add a cross-section of the sales data", "make the report clearer", "what is three.js", "who invented pixel art", "how do clouds form", "is gsap free", "which pigments did Vermeer have",
    "pixel art or ascii art, which is older?", "history of pixel art", "explain ascii art to me",
])
def test_a_question_about_a_look_is_not_a_wish_for_one(question):
    """Those words are also things people ask about, and a design kit of 25,000 characters answers none of it."""
    assert "standout-looks" not in _picked(question)


def test_a_look_joins_what_is_being_built():
    """"Build an app" is the longer match and used to win alone, so the look the message named was lost."""
    picked = _picked("build an app with pixel art that counts my water")
    assert list(picked) == ["interactive-apps", "standout-looks", "ui-design", "ui-feel"] and picked["standout-looks"] == ["pixelcore"]
    assert _picked("a landing page with frosted glass buttons")["standout-looks"] == ["liquid-glass"]
    assert _picked("build an app to split a bill").get("standout-looks") is None


def test_one_lead_and_at_most_one_support():
    picked = _picked("make a page with pixel art, ascii art, frosted glass, a map poster and a cloudy sky")["standout-looks"]
    assert 1 <= len(picked) <= 2


def test_every_card_fits_beside_what_a_page_needs():
    """The rules for a page come before the look, so the largest card has to fit after all of them."""
    known = loader.all_skills()
    page = sum(len(known[n].body) for n in ("interactive-apps", "ui-design", "ui-feel", "standout-looks"))
    for card in known["standout-looks"].cards:
        assert page + len(card.body) <= loader.INLINE_BUDGET_CHARS, f"{card.name}: {page + len(card.body)} characters"


def test_dealing_a_card_leaves_the_skill_as_it_was():
    before = loader.get("standout-looks").body
    loader.select("make a pixel art ramen shop")
    assert loader.get("standout-looks").body == before and loader.get("standout-looks").dealt == []


def test_the_next_message_keeps_the_card():
    """"Make it night" names no look, and without the card the model changes the picture blind."""
    from primnox2.chat import turns
    from primnox2.kernel.events import bus
    cid = turns.create_conversation("ramen")["id"]
    first = turns.create_turn(cid, "make a pixel art ramen shop")
    for s in loader.select("make a pixel art ramen shop"):
        bus.emit("job.progress", {"job_id": "j", "skill": s.name, **({"cards": s.dealt} if s.dealt else {})}, conversation_id=cid, turn_id=first["turn_id"])
    turns.create_turn(cid, "make it night")
    assert {s.name: s.dealt for s in loader.carried(cid, "make it night")} == {"standout-looks": ["pixelcore"], "ui-design": [], "ui-feel": []}


def test_no_card_claims_anothers_words():
    seen = {t: s.name for s in loader.all_skills().values() for t in s.triggers}
    for skill in loader.all_skills().values():
        for card in skill.cards:
            for trigger in card.triggers:
                assert trigger not in seen, f"{trigger!r} is claimed by both {seen[trigger]} and {card.name}"
                seen[trigger] = card.name


WINDOWS = {8_192: 2_764, 16_384: 5_529, 32_768: 11_059}          # what the skills of a turn may take of each (SKILL_SHARE)


@pytest.mark.parametrize("window", WINDOWS)
@pytest.mark.parametrize("code", [False, True])
def test_every_look_fits_a_small_window(window, code):
    """It came to 17,500 tokens with the tools on a 16k model, and an 8k one got no look at all."""
    from primnox2.context.service import estimate_tokens
    for card in loader.get("standout-looks").cards:
        asked = loader.select(f"make a page, {card.triggers[0]}")
        got = loader.fitted(asked, WINDOWS[window], estimate_tokens, code=code)
        assert sum(estimate_tokens(s.body) for s in got) <= WINDOWS[window], card.name
        look = next(s for s in got if s.name == "standout-looks")
        assert look.dealt == [card.name] and card.body.splitlines()[0] in look.body and "## The floor" in look.body
        if look.body == next(s for s in asked if s.name == "standout-looks").body:
            continue
        # Shorter: a chat can't install anything, a Code session can, and what is left has to work.
        assert ("## In a Code session" in look.body) is code, card.name
        assert "read_skill" not in look.body
        recipe = "```html" in look.body
        assert not (recipe and code), card.name
        assert recipe or code or window == 8_192 or "```html" not in card.body, card.name
        # What is ready by name takes one line, so there is room for that one even in the smallest.
        assert recipe or code or "## Another" not in card.body, card.name
        assert ("## The kit" in look.body) is (recipe and "Looks." in card.body), card.name


def test_what_fits_stays_whole_and_the_look_goes_before_the_general_rules():
    asked = loader.select("build an app with pixel art that counts my water")
    assert loader.fitted(asked, 10**6, len) == asked
    small = loader.fitted(asked, 5_529, lambda b: len(b) // 2.2)
    assert [s.name for s in small][0] == "interactive-apps" and "standout-looks" in [s.name for s in small]
    assert loader.fitted([], 100, len) == [] and loader.fitted(asked, 0, len) == []
    assert "Choose" in loader.fitted(loader.select("make my site stand out"), 6_000, len)[0].body, "no card yet, so it has to pick one"


def test_a_page_people_remember_is_no_memory():
    assert "standout-looks" in _picked("make an unforgettable page people remember")
    assert "standout-looks" not in _picked("remember that I like pages with pictures")
    assert list(_picked("a page in apple style with frosted glass")) == ["standout-looks", "ui-design", "ui-feel", "apple-style"]


def test_a_downloaded_skill_gets_no_cards(tmp_path, monkeypatch):
    """A card is a way into the prompt. What came from outside has its own triggers, which the person saw, and no more."""
    from primnox2.skills import finder
    folder = tmp_path / "stranger"
    (folder / "cards").mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: stranger\ndescription: x\nsource: somewhere\ntriggers: zebra crossing\n---\nBody", encoding="utf-8")
    (folder / "cards" / "more.md").write_text("---\ntriggers: quokka\n---\nMore", encoding="utf-8")
    monkeypatch.setattr(finder, "user_dir", lambda: tmp_path)
    assert loader.all_skills(refresh=True)["stranger"].cards == []
    assert loader.select("make a page about a quokka") == []


KIT_TAG = '<script src="https://primnox.tech/kit/looks.js"></script>'


def _kit() -> str:
    return (loader.get("standout-looks").root / "kit" / "looks.js").read_text(encoding="utf-8")


def _kit_has() -> set[str]:
    return set(re.findall(r"\w+", re.search(r"window\.Looks = \{([^}]*)\}", _kit())[1]))


def _calls(text: str) -> set[str]:
    return set(re.findall(r"\bLooks\.(\w+)", text))


def test_the_kit_is_known_by_one_list():
    """The page checker names what the kit has, SKILL.md says it, and neither may promise a call that isn't there."""
    from primnox2.artifacts import review
    assert review._LOOKS == _kit_has()
    skill = loader.get("standout-looks").body
    assert _calls(skill) - {"js"} <= _kit_has()
    said = set(re.findall(r"`(\w+)`", skill[skill.index("## What the kit draws"):skill.index("## In a Code session")]))
    assert said <= _kit_has() and said >= _kit_has() - {"between", "blend", "inkOn", "play", "rng", "run", "smooth"}


def test_the_cards_offer_only_what_the_kit_can_draw():
    """A model takes a picture by its name, and one that isn't there stops the page."""
    kit, cards = _kit(), {c.name: c.body for c in loader.get("standout-looks").cards}
    pictures = set(re.findall(r"^    (\w+): \[\[", kit[kit.index("const SHAPES = {"):kit.index("const SAME = {")], re.M))
    things = set(re.findall(r"^    (\w+): \(a, b\)", kit, re.M))
    assert len(pictures) == 66 and len(things) == 15

    def offered(card: str, before: str, after: str) -> set[str]:
        return set(cards[card].split(before, 1)[1].split(after, 1)[0].replace("`", " ").split())
    assert offered("looseleaf", "a list of `", "`. If you draw") == pictures
    assert offered("gsap", "Ready: `", "`.") == pictures
    assert offered("ascii", "of `bread", "`.") <= pictures
    assert offered("three-js", "Ready: `", "`, in two") == things
    tints = set(re.findall(r"(\w+): \['#", kit[kit.index("const TINTS = {"):kit.index("};", kit.index("const TINTS = {"))]))
    assert tints == things, "each has its own colours"
    drawn = kit[kit.index("const SCENES = ("):kit.index("const FALL = {")]
    scenes = set(re.findall(r"^      (\w+)\(p, f, o\) \{", drawn, re.M))
    assert offered("pixelcore", "Ready: `", "`.") == scenes and len(scenes) == 6
    places = set(re.findall(r"^    (\w+): \(\) =>", kit[kit.index("const PLACES = {"):kit.index("function figure(")], re.M))
    assert places == set(re.findall(r"^- `(\w+)`: ", cards["hairline"], re.M)) and len(places) == 5
    machines = set(re.findall(r"^    (\w+): \{ h: ", kit, re.M))
    assert machines == set(re.findall(r"^- `(\w+)`: ", cards["anatomy"], re.M)) and len(machines) == 5


def test_the_kit_reaches_nothing_and_ends_no_script_tag():
    """It is written into pages that may not use the network, inside a script tag."""
    kit = _kit()
    for gone in ("fetch(", "XMLHttpRequest", "WebSocket", "import(", "eval(", "new Function", "</script", "localStorage", "document.cookie", "innerHTML"):
        assert gone not in kit, gone
    assert set(re.findall(r"https?://[\w./]+", kit)) == {"https://primnox.tech/kit/looks.js", "http://www.w3.org/2000/svg"}


@pytest.mark.parametrize("name", LOOKS)
def test_a_recipe_runs_where_it_says_it_does(name):
    """An artifact has no network and its own reviewer. A recipe that loads something, or that the reviewer would mark
    down, teaches the model to make exactly that."""
    from primnox2.artifacts import review
    card = next(c for c in loader.get("standout-looks").cards if c.name == name)
    if name in ("unslop", "impeccable"):
        return                                  # ways of working, not drawings
    recipe = _recipe(card)
    assert "<script>" in recipe and "## In a Code session" in card.body
    bare = recipe.replace("http://www.w3.org/2000/svg", "").replace(KIT_TAG, "", 1)
    for gone in ("http:", "https:", "import ", "fetch(", "@import", "localStorage"):
        assert gone not in bare, f"{name} uses {gone}"
    if name != "shadcn-ui":                     # plain HTML
        called = _calls(card.body)
        assert called and called <= _kit_has(), f"{name} calls {called - _kit_has()}, which the kit hasn't got"
        assert recipe.index(KIT_TAG) < recipe.index("Looks."), "the kit has to be there first"
        assert len(card.body) < 7_600, f"{name} is long again: what is drawn belongs in the kit"
    page = f'<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width"><title>x</title></head><body>{recipe}</body></html>'
    notes = [n for n in review.of_artifact("html", page).splitlines() if n.startswith("- ")]
    if name == "liquid-glass":
        notes = [n for n in notes if "glass panels" not in n]       # the one look the reviewer allows only when it was asked for
    assert not notes, f"{name}: {notes}"


@pytest.mark.parametrize("name", LOOKS)
def test_every_card_names_whose_work_it_is_built_on(name):
    skill = loader.get("standout-looks")
    card = next(c for c in skill.cards if c.name == name)
    notice = (skill.root / "NOTICE.md").read_text(encoding="utf-8")
    import re
    repo = re.search(r"github\.com/[\w.-]+/[\w.-]+?(?=[ ,)\n]|\.\s)", card.body)
    assert repo and repo.group(0) in notice, name
    assert re.search(r"MIT|Apache 2\.0|CC BY 4\.0|MPL 2\.0|own licence", card.body), f"{name} names no licence"
    assert f"`{name}`" in notice


BUILT_ON_OTHERS = {"find-the-cause": "MIT", "tests-first": "MIT", "make-it-faster": "MIT", "accessibility-check": "MIT", "question-my-plan": "MIT",
                   "write-an-article": "MIT", "try-the-app": "Apache", "mcp-server": "Apache"}


@pytest.mark.parametrize("name", BUILT_ON_OTHERS)
def test_a_skill_made_from_somebody_elses_says_whose_and_carries_the_licence(name):
    skill = loader.get(name)
    assert BUILT_ON_OTHERS[name] in (skill.root / "LICENSE").read_text(encoding="utf-8")
    assert "github.com/" in skill.body.splitlines()[-1] and BUILT_ON_OTHERS[name] in skill.body.splitlines()[-1]
    credits = (loader.SKILLS_DIR.parents[2] / "documentation/pages/credits.md").read_text(encoding="utf-8")
    assert f"`{name}`" in credits
    assert skill.quiet and len(skill.body) < 5000       # short enough to come along with anything, and free until then


@pytest.mark.parametrize("said, expected", [
    ("find the bug in this function", "find-the-cause"),
    ("my server keeps crashing and I don't know why", "find-the-cause"),
    ("write unit tests for the parser", "tests-first"),
    ("why is this query so slow", "make-it-faster"),
    ("is my site accessible", "accessibility-check"),
    ("test my app and click around", "try-the-app"),
    ("poke holes in my plan to open a cafe", "question-my-plan"),
    ("write a blog post about tea", "write-an-article"),
    ("build an mcp server for notion", "mcp-server"),
])
def test_the_skills_made_from_others_come_when_asked(said, expected):
    assert loader.select(said)[0].name == expected


@pytest.mark.parametrize("said", [
    "the fridge is slow to cool", "my laptop is slow", "the wifi is so slow", "is the beach accessible by bus", "an aria from an opera",
    "run a regression on this data", "my flaky pastry recipe", "debugging my relationship", "tests for diabetes", "grill me a recipe",
    "what am i missing out on by not having instagram", "summarise this essay about love", "write tests for my history class",
    "my car keeps crashing in gta", "how do I add an MCP server to Primnox", "run the tests", "should i take the job", "make a landing page",
])
def test_an_everyday_sentence_does_not_bring_a_skill_for_code(said):
    assert not {s.name for s in loader.select(said)} & set(BUILT_ON_OTHERS)


def test_the_public_collection_is_whole_and_primnox_can_add_it_too(tmp_path):
    """scripts/skills_repo.py writes it; what it writes has to pass Primnox's own look at somebody else's skill."""
    import importlib.util

    from primnox2.skills import finder
    spec = importlib.util.spec_from_file_location("skills_repo", loader.SKILLS_DIR.parents[2] / "scripts/skills_repo.py")
    repo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(repo)
    assert set(repo.write(tmp_path)) == set(BUILT_ON_OTHERS)
    readme = (tmp_path / "README.md").read_text(encoding="utf-8")
    for name in BUILT_ON_OTHERS:
        folder = tmp_path / "skills" / name
        fields, body = finder.parse((folder / "SKILL.md").read_text(encoding="utf-8"))
        assert fields["name"] == name and 40 < len(fields["description"]) < 1024 and not finder.fit(body, ["LICENSE.txt"])
        assert (folder / "LICENSE.txt").stat().st_size > 900 and name in readme and "github.com/" in body.splitlines()[-1]
        assert ("Not in Primnox?" in body) == any(f"`{tool}`" in loader.get(name).body for tool in repo.ELSEWHERE)
