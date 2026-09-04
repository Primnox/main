"""Cross-turn document retrieval — the fix for a real, measured gap.

`knowledge_service.request_build()` was the intended path for a file
attached in an earlier turn to stay reachable later — and it never worked
for any document. graphify is a source-code AST parser (tree-sitter across
~25 languages), not a prose indexer; asking it to index a slide deck was
always going to produce zero graph nodes. Measured against the real
database: 0 of 33 asset indexing jobs, across its entire history, ever
produced a single node. Re-attaching the same file to a new turn was the
only thing that ever actually worked.

assets/service.py::search_conversation() is the fix: a conversation-scoped
lexical search over the chunks every ingest already creates (asset_chunks
has been populated on every upload all along — nothing here was extracted,
just never searched across turns). Wired into cognition/router.py as a
fourth always-granted domain, matching user_memory/conversation/session's
own reasoning: scoped to this conversation, so it carries none of the
`corpus` domain's cross-conversation leak risk.
"""
from __future__ import annotations

from primnox2.assets import service as assets
from primnox2.chat import turns
from primnox2.cognition.router import route
from primnox2.context import service as context

try:
    from conftest import wait_until
except ImportError:  # pragma: no cover - conftest is always on sys.path in this suite
    from tests.conftest import wait_until


def _attach_pptx(conversation_id: str, text_content: str, name: str = "deck.pptx") -> str:
    """A real ingest, waited out to `ready` — not a hand-inserted row. This
    exercises the exact path a real upload takes: `_run_ingest` builds the
    chunks `search_conversation()` reads."""
    from pptx import Presentation
    import io as _io

    p = Presentation()
    slide = p.slides.add_slide(p.slide_layouts[6])
    box = slide.shapes.add_textbox(0, 0, 100, 100)
    box.text_frame.text = text_content
    buf = _io.BytesIO()
    p.save(buf)

    turn = turns.create_turn(conversation_id, "attaching a file")
    asset = assets.ingest_bytes(buf.getvalue(), name,
                                conversation_id=conversation_id, turn_id=turn["turn_id"])
    wait_until(lambda: assets.get(asset["id"])["status"] == "ready", what="pptx ingestion")
    return asset["id"]


# ── search_conversation() ───────────────────────────────────────────────────
def test_finds_a_document_attached_earlier_in_the_conversation(conversation):
    _attach_pptx(conversation, "The launch codename is Whispering Falcon.")
    hits = assets.search_conversation(conversation, "what was the launch codename")
    assert any("Whispering Falcon" in h["text"] for h in hits)


def test_does_not_find_a_document_from_a_different_conversation(conversation):
    """The exact leak this whole architecture pass started from, in a new
    shape: a word from one document surfacing in an unrelated conversation."""
    other = turns.create_conversation("a different chat")["id"]
    _attach_pptx(other, "The secret project codename is Ultraviolet Badger.")

    hits = assets.search_conversation(conversation, "what is the secret project codename")
    assert not any("Ultraviolet Badger" in h["text"] for h in hits), \
        "a document from a different conversation leaked into this one's search"


def test_a_query_of_only_stopwords_finds_nothing():
    """Same discipline knowledge/graph.py's own stopword filter enforces —
    a query with no significant terms must not fall back to matching
    everything."""
    hits = assets.search_conversation("conv_whatever", "what is this and how")
    assert hits == []


def test_a_whole_question_is_not_required_to_match_verbatim(conversation):
    """The other failure mode a naive fix would have: searching for the
    full question as one literal substring would never match, since a
    real question is almost never a verbatim substring of its own answer."""
    _attach_pptx(conversation, "Entropy measures impurity in a decision tree split.")
    hits = assets.search_conversation(
        conversation, "What does the deck say about entropy and impurity?")
    assert any("impurity" in h["text"].lower() for h in hits)


def test_matches_on_any_significant_term_not_all_of_them(conversation):
    _attach_pptx(conversation, "The Gini Index is a measure of node purity.")
    hits = assets.search_conversation(conversation, "explain gini calculations please")
    assert any("Gini Index" in h["text"] for h in hits)


def test_no_attached_documents_is_empty_not_an_error(conversation):
    assert assets.search_conversation(conversation, "anything at all") == []


def test_a_structural_word_does_not_make_every_deck_match(conversation):
    """The exact live failure this fix closes: _extract_text()'s own
    "--- Slide N ---" headers put the word "slide" in every .pptx chunk
    regardless of topic, so a query merely mentioning "the slide deck"
    matched an unrelated deck too — and because that deck's chunks
    happened to sort first, its content filled the whole token budget
    before the actually-relevant deck's chunks were ever reached.
    Reproduced with the exact real filenames and topic gap."""
    _attach_pptx(
        conversation,
        "Linear Regression fits a line to minimize squared error.",
        name="CO2 - Session 5.pptx",
    )
    _attach_pptx(
        conversation,
        "Entropy and Gini Index both measure impurity at a decision tree split.",
        name="CO3_DT_Entropy_GiniIndex.pptx",
    )

    hits = assets.search_conversation(
        conversation, "What does the CO3_DT_Entropy slide deck say about Gini Index?")
    assert hits, "no results at all"
    assert "Gini" in hits[0]["text"], \
        "the relevant deck did not win the top rank despite matching more terms"


def test_a_filename_match_boosts_rank_over_a_content_only_match(conversation):
    """Both files' TEXT mentions the topic (so both are legitimate SQL
    candidates in the first place — a term present only in a filename and
    never in any chunk text could never be selected at all, since the
    WHERE clause matches chunk text). The filename match is what should
    break the tie. Scores verified before trusting this: 2 vs 5."""
    _attach_pptx(conversation,
                "Gini Index also appears briefly here as an aside about linear models.",
                name="unrelated_topic.pptx")
    _attach_pptx(conversation, "Gini Index is thoroughly explained in this deck.",
                name="Gini_Index_Deep_Dive.pptx")

    hits = assets.search_conversation(conversation, "explain gini index")
    assert hits[0]["original_name"] == "Gini_Index_Deep_Dive.pptx"


# ── router ───────────────────────────────────────────────────────────────────
def test_documents_domain_is_always_in_scope():
    decision = route("what's the weather like")
    assert "documents" in decision.domains


# ── full pipeline, through context.build() ───────────────────────────────────
def test_a_later_turn_can_read_a_file_attached_to_an_earlier_one(conversation):
    """The actual reproduction of the bug: turn 1 attaches a file, turn 2 —
    a separate turn, no new attachment — asks about it. Before this fix,
    this returned nothing; the model's own honest answer was "you haven't
    uploaded anything," which measured live against qwen3.5:0.8b was
    exactly what it said.

    Unique content, deliberately — content-addressed dedup (ingest_bytes'
    own, pre-existing, documented behavior: identical bytes are one asset)
    means two synthetic decks with the SAME slide text produce
    byte-identical files and collapse to one asset under whichever name
    was uploaded first. Caught exactly that colliding with an earlier
    test's fixture text before landing this test — not a product bug,
    a reminder that generated fixtures need to be as unique as real
    uploads usually are."""
    _attach_pptx(conversation, "The rendezvous point is Copper Lantern.",
                 name="status_update.pptx")

    bundle = context.build(conversation, "what was the rendezvous point again?")
    injected = "\n".join(m["content"] for m in bundle.messages if m["role"] == "system")
    assert "Copper Lantern" in injected
    assert "status_update.pptx" in injected, "the source file was not cited"
    assert "documents" in bundle.retrieved


def test_the_current_turns_own_attachment_still_works_unchanged(conversation):
    """This domain must not interfere with the EXISTING, already-working
    same-turn attachment path (_render_assets / the knowledge-graph fair
    share) — it is additive, not a replacement."""
    from pptx import Presentation
    import io as _io

    p = Presentation()
    slide = p.slides.add_slide(p.slide_layouts[6])
    box = slide.shapes.add_textbox(0, 0, 100, 100)
    box.text_frame.text = "The rendezvous point is Harbor Nine."
    buf = _io.BytesIO()
    p.save(buf)

    turn = turns.create_turn(conversation, "read this")
    asset = assets.ingest_bytes(buf.getvalue(), "same_turn.pptx",
                                conversation_id=conversation, turn_id=turn["turn_id"])
    wait_until(lambda: assets.get(asset["id"])["status"] == "ready", what="pptx ingestion")

    bundle = context.build(conversation, "what is the rendezvous point?",
                           turn_id=turn["turn_id"])
    injected = "\n".join(m["content"] for m in bundle.messages if m["role"] == "system")
    assert "Harbor Nine" in injected
