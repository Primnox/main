"""The deck kit builds a designed deck from words alone, in the real sandbox.

2026-12-20: with the bare pptx skill, DeepSeek Flash made 13 slides of 71 text
boxes, 5 shapes, no chart and no picture. The kit (skills/pptx/scripts/kit.js)
takes the layout away from the model: it writes what each slide says."""
from __future__ import annotations

import io
import json
from pathlib import Path

from primnox2.chat import turns
from primnox2.tools import registry
from primnox2.tools import runtime  # noqa: F401  registers the tools
from primnox2.workspaces import service as workspaces

SLIDES = [
    {"type": "cover", "kicker": "Pitch", "title": "Camera to 3D", "subtitle": "A live feed into a measured scene"},
    {"type": "stats", "title": "Where each piece stands", "items": [{"value": "4/5", "label": "stages work today"}, {"value": "30 fps", "label": "live detection"}]},
    {"type": "steps", "title": "One process, three stages", "steps": [{"title": "Capture", "text": "Webcam"}, {"title": "Depth", "text": "Per pixel"}, {"title": "Mesh", "text": "Fuse"}]},
    {"type": "chart", "title": "Error drops once scale is pinned", "chart": {"kind": "bar", "labels": ["Lookup", "Marker"], "series": [{"name": "Error %", "values": [38, 2]}]}, "takeaway": "A marker wins."},
    {"type": "table", "title": "What to reach for", "rows": [["Layer", "Pick"], ["Depth", "Depth Anything"]]},
    {"type": "closing", "title": "Start with the marker", "text": "The rest already works."},
]


def _build(theme, slides=SLIDES):
    deck = ("const { buildDeck } = require('./pptx_skill/scripts/kit.js');\n"
            f"buildDeck({{ file: 'deck.pptx', theme: {json.dumps(theme)}, title: 'Camera to 3D', slides: {json.dumps(slides)} }})"
            ".then((r) => console.log(r.report)).catch((e) => { console.error(e.message); process.exit(1); });\n")
    cid = turns.create_conversation("deck kit")["id"]
    ctx = registry.ToolContext(conversation_id=cid)
    try:
        made = workspaces.create("node", "deck", {"deck.js": deck}, conversation_id=cid)
        wid = made.get("id") or made.get("workspace_id")
        return registry.get("run_workspace_script").handler({"workspace_id": wid, "file": "deck.js"}, ctx)
    finally:
        turns.delete_conversation(cid)


def test_the_default_theme_builds_a_deck_whose_text_fits(sandbox_ready):
    out = _build("primnox")
    assert out["status"] == "success", out
    said = out.get("stdout") or out.get("output") or ""
    assert "6 slides, every text fits" in said, said
    assert "deck.pptx" in ((out.get("changes") or {}).get("created") or []), out.get("changes")


def test_a_look_the_user_described_becomes_a_theme(sandbox_ready):
    out = _build({"name": "Forest", "bg": "F4F1EA", "ink": "1F2A1F", "accents": ["2F5D3A", "C9A227"], "head": "Georgia"})
    assert out["status"] == "success", out


def test_words_that_cannot_fit_are_named_so_they_get_cut(sandbox_ready):
    long = "word " * 120
    out = _build("primnox", [{"type": "statement", "text": long}, {"type": "closing", "title": "End"}])
    said = out.get("stdout") or out.get("output") or ""
    assert out["status"] == "success" and "too long for its place" in said, said


def test_a_theme_that_is_not_one_says_which_are(sandbox_ready):
    out = _build("sparkly")
    said = (out.get("stdout") or "") + (out.get("stderr") or "") + (out.get("output") or "")
    assert out["status"] == "error" and "primnox" in said and "paper" in said, said


def test_a_change_asked_for_next_keeps_the_deck_skill():
    """"make it warmer" names no trigger, so the follow-up came with no skill and the
    model edited the deck blind (a rebuild failed twice that way, 2026-12-20)."""
    from primnox2.kernel.events import bus
    from primnox2.skills import loader

    cid = turns.create_conversation("deck follow-up")["id"]
    try:
        first = turns.create_turn(cid, "create me a ppt on this")
        bus.emit("job.progress", {"job_id": "j", "skill": "pptx"}, conversation_id=cid, turn_id=first["turn_id"])
        turns.create_turn(cid, "make it warmer and use serif titles")
        assert [s.name for s in loader.carried(cid, "make it warmer and use serif titles")] == ["pptx"]
        assert [s.name for s in loader.carried(cid, "change slide 3 to be about pricing")] == ["pptx"]
        # A thank-you or a new subject lets it go.
        assert loader.carried(cid, "thanks, that's great") == []
        assert loader.carried(cid, "what's the capital of Peru?") == []
    finally:
        turns.delete_conversation(cid)


def _tops(slide):
    """Each text on a slide: its top and bottom in inches and, for the title, a line in points, which must be
    written as points: a percentage is of the font's own line, and that is another size on every computer."""
    return {s.text_frame.text: (s.top / 914400, (s.top + s.height) / 914400,
                                next(p.line_spacing.pt for p in s.text_frame.paragraphs if p.line_spacing is not None)
                                if s.name == "title" else 0)
            for s in slide.shapes if s.has_text_frame and s.text_frame.text}


def test_a_title_that_takes_a_line_more_does_not_reach_the_label(sandbox_ready):
    """2026-12-22: without Segoe UI the cover's title took four lines, not three, and "PITCH" was under it."""
    from pptx import Presentation

    from primnox2.storage import db
    title = "Laundry pickup for college hostels"
    out = _build("primnox", [{"type": "cover", "kicker": "Pitch", "title": title, "subtitle": "x"},
                             {"type": "section", "number": 2, "title": title}])
    assert out["status"] == "success", out
    path = db.connect().execute("SELECT path FROM assets WHERE original_name = 'deck.pptx'"
                                " ORDER BY created_at DESC, rowid DESC LIMIT 1").fetchone()["path"]
    for slide, label in zip(Presentation(io.BytesIO(Path(path).read_bytes())).slides, ("PITCH", "02")):
        at = _tops(slide)
        _, foot, line = at[title]
        lines = 4 if label == "PITCH" else 3
        assert foot - lines * line / 72 >= at[label][0] + 0.25, (label, at)
