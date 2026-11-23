"""The context budget's token estimate never under-counts what people paste.

Token run, 2026-11-20 (scripts/relay/tokens.py), checked against two real
tokenizers (cl100k and o200k, the higher count of the two): characters / 3.5
put server logs at 0.67 of their real size, CSV 0.53, UUIDs 0.45, emoji 0.44,
Hindi 0.76. A prompt the budget passed as fitting could be well past the
model's window, which the provider refuses outright — a failed turn.

REAL holds those tokenizers' counts for the samples below, measured once, so
the suite needs no tokenizer. The estimate must land at or above each (never
fail a turn) and not far above (or chats lose history they had room for).
"""
from __future__ import annotations

import base64
import json
import random
import uuid

from primnox2.context import service as context
from primnox2.settings import tunables

PROSE = ("Shipping containers changed world trade in the second half of the twentieth century. Before them, "
         "cargo was loaded piece by piece, and a ship could spend a week in port. Standard boxes meant cranes, "
         "trucks and trains could all handle the same unit, so costs fell and ports that refused to adapt "
         "quietly lost their business to the ones that did. ")
CODE = '''def submit(cart, region):
    """Charge the cart and return the order id."""
    total = compute_total(cart.items, tax_rate=region.tax)
    if total <= 0:
        raise ValueError(f"empty cart for {cart.user_id}")
    order = Order(user_id=cart.user_id, amount=round(total, 2), status="pending")
    db.session.add(order)
    return order.id

'''


def _samples() -> dict[str, str]:
    rng = random.Random(20261120)
    return {
        "prose": PROSE * 60,
        "code": CODE * 60,
        "server log": "".join(f"2026-11-19T10:{i % 60:02d}:{i % 59:02d}Z INFO worker-{i % 8} processed job "
                              f"{40000 + i} in {rng.randint(20, 400)}ms\n" for i in range(600)),
        "csv": "id,name,amount,created_at\n" + "".join(
            f"{i},item_{i},{rng.random() * 1000:.2f},2026-11-{1 + i % 28:02d}\n" for i in range(800)),
        "json": json.dumps([{"id": i, "user_id": f"u_{rng.getrandbits(40):x}", "status": "active",
                             "score": round(rng.random(), 4)} for i in range(200)], indent=2),
        "uuids": "\n".join(str(uuid.UUID(int=rng.getrandbits(128))) for _ in range(500)),
        "base64": base64.b64encode(rng.randbytes(15_000)).decode(),
        "hex": rng.randbytes(8_000).hex(),
        "hindi": "आज मौसम बहुत अच्छा है और मैं शाम को बाज़ार जाकर सब्ज़ियाँ खरीदूँगा। " * 200,
        "chinese": "今天天气很好，我下午去市场买菜，然后回家做饭。" * 200,
        "korean": "오늘은 날씨가 아주 좋아서 오후에 시장에 가서 야채를 살 거예요. " * 200,
        "russian": "Сегодня очень хорошая погода, и вечером я пойду на рынок за овощами. " * 200,
        "arabic": "الطقس جميل جدا اليوم وسأذهب إلى السوق في المساء لشراء الخضروات. " * 200,
        "emoji chat": "omg that's amazing 😂😂 congrats!!! 🎉🎉 see u tmrw 👋\n" * 200,
    }


REAL = {"prose": 4141, "code": 5160, "server log": 16200, "csv": 12808, "json": 8471, "uuids": 11788,
        "base64": 14283, "hex": 9122, "hindi": 15401, "chinese": 6000, "korean": 8001, "russian": 7201,
        "arabic": 8001, "emoji chat": 5000}


def test_no_kind_of_text_is_under_counted():
    for name, text in _samples().items():
        assert context.estimate_tokens(text) >= REAL[name], (name, context.estimate_tokens(text), REAL[name])


def test_nothing_is_over_counted_by_half_or_more():
    for name, text in _samples().items():
        assert context.estimate_tokens(text) <= 1.5 * REAL[name], (name, context.estimate_tokens(text), REAL[name])


def test_empty_is_zero_and_anything_else_at_least_one():
    assert context.estimate_tokens("") == 0
    assert context.estimate_tokens("a") == 1


def test_the_setting_still_scales_the_estimate(fresh_db):
    text = _samples()["prose"]
    tunables.set_many({"context.chars_per_token": 7.0})
    tunables.invalidate()
    try:
        assert context.estimate_tokens(text) < REAL["prose"]
    finally:
        tunables.set_many({"context.chars_per_token": 3.5})
        tunables.invalidate()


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


def test_an_attached_log_uses_most_of_its_allowance_and_no_more():
    log = _samples()["server log"]
    block, used, truncated = context._render_assets(
        [{"id": "a1", "original_name": "app.log", "extracted_text": log}], 2000)
    assert truncated == ["a1"]
    assert 1600 <= context.estimate_tokens(block) <= 2000 + 80


def test_a_clipped_excerpt_fits_its_budget_in_any_script():
    for text in (HINDI_DOC, _samples()["base64"] * 3, _samples()["server log"]):
        assert context.estimate_tokens(context._clip(text, 500)) <= 505
