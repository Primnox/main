"""The context budget's token estimate is not English-only.

Token run, 2026-11-20 (scripts/relay/tokens.py): 180,000 characters of Hindi,
of Chinese and of emoji were each estimated at ~51,000 tokens — characters / 3.5,
a ratio for English prose. Tokenizers spend about a token per character on those
scripts and several per emoji, so a prompt the budget let through could be
several times the model's real window, and the provider refuses it outright
(a failed turn). Base64 and other unbroken runs tokenize at roughly two
characters a token, not 3.5.

Over-estimating is the safe direction — it only means less history fits.
English prose must estimate exactly as before.
"""
from __future__ import annotations

import base64
import os

from primnox2.context import service as context

ENGLISH = "The container changed shipping by standardising the box, and ports followed. " * 200


def test_english_prose_is_estimated_as_before():
    assert context.estimate_tokens(ENGLISH) == int(len(ENGLISH) / context.chars_per_token())


def test_hindi_chinese_and_emoji_count_at_least_a_token_a_character():
    for unit in ("आज मौसम बहुत अच्छा है और मैं बाज़ार जा रहा हूँ। ",
                 "今天天气很好，我下午去市场买菜。", "😀🎉🚀🔥💯🙏✨😂"):
        text = unit * 500
        non_space = sum(1 for c in text if not c.isspace())
        assert context.estimate_tokens(text) >= non_space, unit


def test_a_base64_blob_counts_at_two_characters_a_token():
    blob = base64.b64encode(os.urandom(30_000)).decode()
    assert context.estimate_tokens(blob) >= len(blob) // 2


def test_mixed_text_adds_up_its_parts():
    blob = base64.b64encode(os.urandom(3_000)).decode()
    mixed = ENGLISH + blob + "नमस्ते" * 100
    assert context.estimate_tokens(mixed) >= (context.estimate_tokens(ENGLISH)
                                               + len(blob) // 2 + 500)


def test_empty_is_zero_and_anything_else_at_least_one():
    assert context.estimate_tokens("") == 0
    assert context.estimate_tokens("a") == 1


# ── what is cut to an allowance stays inside it ─────────────────────────────
# Attached documents were cut to allowance × 3.5 characters and added with no
# check, so a Hindi document used ~3.5× its share — on a 32k local model, past
# the window, where Ollama silently drops the START of the prompt (the system
# instructions). The graph excerpts were cut the same way.

HINDI_DOC = "आज मौसम बहुत अच्छा है और मैं शाम को बाज़ार जाकर सब्ज़ियाँ खरीदूँगा। " * 2000


def test_an_attached_hindi_document_stays_inside_its_allowance():
    block, used, truncated = context._render_assets(
        [{"id": "a1", "original_name": "notes.txt", "extracted_text": HINDI_DOC}], 2000)
    assert truncated == ["a1"]
    assert used <= 2000 + 50, used
    assert context.estimate_tokens(block) <= 2000 + 80


def test_an_english_document_is_cut_where_it_was_before():
    english = "The container changed shipping by standardising the box. " * 2000
    block, used, _ = context._render_assets(
        [{"id": "a1", "original_name": "notes.txt", "extracted_text": english}], 2000)
    assert int(2000 * context.chars_per_token()) - 10 <= len(block.split("---\n", 1)[1]) - len("\n… document truncated …") <= int(2000 * context.chars_per_token())


def test_a_clipped_excerpt_fits_its_budget_in_any_script():
    assert context.estimate_tokens(context._clip(HINDI_DOC, 500)) <= 505
