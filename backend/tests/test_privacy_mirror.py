"""Security tests for privacy/mirror.py and its wiring into models/gateway.py
— the cloud-boundary PII scrubbing gate (CRS §13.2.2).

Pure unit tests against the regex fallback path (no network, no GPU, runs in
milliseconds) plus a gating test against gateway.stream_completion() with a
fake provider that records exactly what it was handed — which is the only way
to actually prove PII never crosses the boundary, rather than trusting that
some redaction happened somewhere.

Model-based (DeBERTa) detection is exercised separately and manually — it
downloads/loads a ~370MB model on first use, which is correct to keep out of
the default fast test loop but was verified during development (names, SSNs,
cities all detected; "exit code 137" correctly left alone).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from primnox2.privacy import mirror  # noqa: E402


# ── ScrubSession: regex-fallback detection ───────────────────────────────────

@pytest.fixture(autouse=True)
def _force_regex_fallback(monkeypatch):
    """Every test in this file must exercise the deterministic, instant regex
    path — not whatever state the DeBERTa model happens to be in (loaded from
    a previous test run, still loading, failed). Pinning `_pipeline` to None
    makes these tests reproducible in CI with no model downloaded."""
    monkeypatch.setattr(mirror, "_pipeline", None)
    monkeypatch.setattr(mirror, "_model_loading", False)


def test_email_is_scrubbed_and_never_appears_in_output():
    sess = mirror.ScrubSession()
    out = sess.scrub("reach me at attacker@target.example for details")
    assert "attacker@target.example" not in out
    assert sess.rehydrate(out) == "reach me at attacker@target.example for details"


def test_credit_card_is_scrubbed():
    sess = mirror.ScrubSession()
    out = sess.scrub("card number 4111-1111-1111-1111 expires soon")
    assert "4111-1111-1111-1111" not in out
    assert "4111111111111111" not in out.replace("-", "").replace(" ", "")


def test_ipv4_is_scrubbed():
    sess = mirror.ScrubSession()
    out = sess.scrub("connect to 10.0.0.42 on port 8080")
    assert "10.0.0.42" not in out


def test_api_key_value_is_redacted_but_key_name_survives():
    """The API_KEY pattern redacts the VALUE, not the surrounding
    `token=`/`key=` prose — the model still needs to know it's looking at a
    credential, just not the credential itself."""
    sess = mirror.ScrubSession()
    out = sess.scrub('token="NOT_A_REAL_KEY_0000000000000000"')
    assert "NOT_A_REAL_KEY_0000000000000000" not in out
    assert "token=" in out


def test_generic_long_token_is_scrubbed():
    sess = mirror.ScrubSession()
    secret = "a" * 40
    out = sess.scrub(f"the value is {secret} for reference")
    assert secret not in out


def test_known_city_is_scrubbed_by_gazetteer():
    sess = mirror.ScrubSession()
    out = sess.scrub("I'm flying from Mumbai to Tokyo next week")
    assert "Mumbai" not in out
    assert "Tokyo" not in out


# ── Country-name exemption ────────────────────────────────────────────────────
#
# The defect this closes, found 2026-08-30 live: "what's the capital of
# australia" scrubbed "australia" as STATE, and the model — holding only a
# placeholder — guessed it must mean a US state and asked "California or
# Texas?" instead of answering an ordinary geography question. Unlike the
# FIRSTNAME/greeting problem this file's sibling test avoids patching with a
# vocabulary list (see mirror.py's own comment on why that one doesn't
# terminate), a country is a small, finite, officially enumerated set that
# does not grow between conversations — this one does terminate.

def test_the_exemption_set_has_the_country_that_broke_live_but_not_a_real_state():
    """A pure data check: the set that closes the live defect is present,
    and a genuine US state — which the STATE label exists to catch — is not
    accidentally exempted alongside it."""
    assert "australia" in mirror._COUNTRY_NAMES
    assert "california" not in mirror._COUNTRY_NAMES
    assert "texas" not in mirror._COUNTRY_NAMES
    # The bare abbreviations are deliberately excluded — see the comment
    # beside them — because they collide with ordinary English words.
    assert "us" not in mirror._COUNTRY_NAMES
    assert "uk" not in mirror._COUNTRY_NAMES


def test_a_country_mislabelled_state_by_the_model_is_not_redacted(monkeypatch):
    """End-to-end reproduction of the live failure: the NER model is mocked
    to return exactly the mislabelling that was actually measured
    (`australia` tagged STATE at high confidence, well above the default
    gate) — proving the exemption fires against the real code path
    (`_detect_spans`'s label-agnostic filter), not just the data set."""
    text = "what's the capital of australia"
    start = text.index("australia")
    end = start + len("australia")

    def fake_pipeline(chunk):
        return [{"entity_group": "STATE", "start": start, "end": end, "score": 0.97}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert "australia" in out
    assert "§STATE" not in out


def test_a_historical_empire_mislabelled_state_is_not_redacted(monkeypatch):
    """The defect this closes, found live the same afternoon: "the history of
    the roman empire" scrubbed "roman empire" as STATE, and the model asked
    if it meant a US state."""
    text = "write an essay about the history of the roman empire"
    start = text.index("roman empire")
    end = start + len("roman empire")

    def fake_pipeline(chunk):
        return [{"entity_group": "STATE", "start": start, "end": end, "score": 0.95}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert "roman empire" in out


def test_a_genuine_state_mislabelling_still_redacts(monkeypatch):
    """The exemption must not swallow the label it is scoped around not to
    touch — a real US state, tagged STATE, still gets scrubbed."""
    text = "I grew up in california"
    start = text.index("california")
    end = start + len("california")

    def fake_pipeline(chunk):
        return [{"entity_group": "STATE", "start": start, "end": end, "score": 0.97}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert "california" not in out


def test_ordinary_reportlab_code_is_not_shredded_as_ipv6(monkeypatch):
    """Measured live: asked to generate a real PDF, the model wrote ordinary
    reportlab code, and re-scrubbing it on the next step tagged hex-color
    assignments and margin keyword args IPV6 at 0.85-0.89 — no gate existed
    for this label, so it ran at the 0.40 default. 14 of 16 redactions
    across two real doc-generation turns were this one label, and unlike
    most over-redaction it wasn't free: the model reads its own mangled
    code back on the next step and reasons from holes."""
    text = 'NAVY = HexColor("#1F2A44")\nleftMargin=0.9 * inch'
    start = text.index('"#1F2A44"')
    end = start + len('"#1F2A44"')

    def fake_pipeline(chunk):
        return [{"entity_group": "IPV6", "start": start, "end": end, "score": 0.87}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert out == text


def test_a_genuine_high_confidence_ipv6_still_redacts(monkeypatch):
    """The new gate must not swallow the label it is scoped around not to
    touch — a real IPv6-shaped detection at high confidence still scrubs."""
    text = "the diagnostic endpoint is fe80::1ff:fe23:4567:890a"
    start = text.index("fe80")
    end = len(text)

    def fake_pipeline(chunk):
        return [{"entity_group": "IPV6", "start": start, "end": end, "score": 0.97}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert "fe80::1ff:fe23:4567:890a" not in out


def test_a_project_codename_is_not_shredded_as_a_street(monkeypatch):
    """Measured live: "what's the risk rating on the zircon falcon project
    again?" — the model's own CURRENT question, not resent history — got
    "zircon falcon" tagged STREET at 0.70. The question then read as
    "the §STREET_1§ project", and the model, holding a street placeholder
    it could not connect to the (unscrubbed) "Zircon-Falcon" memory
    context, stopped to ask a clarifying question instead of answering the
    one thing the user was directly asking about."""
    text = "what's the risk rating on the zircon falcon project again?"
    start = text.index("zircon falcon")
    end = start + len("zircon falcon")

    def fake_pipeline(chunk):
        return [{"entity_group": "STREET", "start": start, "end": end, "score": 0.70}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert out == text


def test_a_genuine_high_confidence_street_still_redacts(monkeypatch):
    """The new gate must not swallow the label it is scoped around not to
    touch — a real street address, tagged STREET at high confidence
    (measured: 'Baker Street' scores 0.9997), still gets scrubbed."""
    text = "I live at 221B Baker Street"
    start = text.index("Baker Street")
    end = start + len("Baker Street")

    def fake_pipeline(chunk):
        return [{"entity_group": "STREET", "start": start, "end": end, "score": 0.9997}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert "Baker Street" not in out


# ── EYECOLOR: context-anchored, not score-gated ──────────────────────────────

def test_a_color_word_with_no_eye_nearby_is_not_flagged(monkeypatch):
    """Measured live: 'the blue theme' (0.996) and 'my eyes are blue'
    (0.997) are nearly indistinguishable by score — the model tags color
    words generically. What separates them is the word "eye" itself."""
    text = "she prefers the blue theme"
    start = text.index("blue")
    end = start + len("blue")

    def fake_pipeline(chunk):
        return [{"entity_group": "EYECOLOR", "start": start, "end": end, "score": 0.996}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert out == text


def test_a_genuine_eye_color_mention_still_redacts(monkeypatch):
    """The anchor check must not swallow the label it is scoped around not
    to touch — a real eye-color mention, with 'eyes' right there, still
    gets scrubbed even at a lower score than the spurious case above."""
    text = "my eyes are blue"
    start = text.index("blue")
    end = start + len("blue")

    def fake_pipeline(chunk):
        return [{"entity_group": "EYECOLOR", "start": start, "end": end, "score": 0.90}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert "blue" not in out


# ── CREDITCARDISSUER: closed vocabulary, not score-gated ─────────────────────

def test_a_project_codename_is_not_flagged_as_a_card_issuer(monkeypatch):
    """Measured live: a project codename ('Titan') scored 0.923 under this
    label — HIGHER than the real 'Mastercard' (0.567) below — so no score
    threshold can tell them apart. Only the text itself can."""
    text = "the Titan initiative needs more headcount"
    start = text.index("Titan")
    end = start + len("Titan")

    def fake_pipeline(chunk):
        return [{"entity_group": "CREDITCARDISSUER", "start": start, "end": end, "score": 0.923}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert out == text


def test_a_genuine_card_issuer_still_redacts_even_at_low_confidence(monkeypatch):
    """The closed-vocabulary check must not swallow a real network name —
    measured live, 'Mastercard' scores only 0.567 (well under any threshold
    that would exclude the spurious 'Titan' at 0.923), and still must
    redact because it IS one of the known networks."""
    text = "I paid with Mastercard"
    start = text.index("Mastercard")
    end = start + len("Mastercard")

    def fake_pipeline(chunk):
        return [{"entity_group": "CREDITCARDISSUER", "start": start, "end": end, "score": 0.567}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert "Mastercard" not in out


def test_same_value_reuses_one_placeholder():
    """A repeated value must map to the SAME placeholder within a session —
    otherwise the cloud model sees inconsistent tokens for what is actually
    one entity, and answers worse."""
    sess = mirror.ScrubSession()
    out = sess.scrub("Contact a@b.com or reach a@b.com again")
    placeholders = set(mirror._LEFTOVER_PLACEHOLDER_RE.findall(out) +
                        [p for p in sess.to_original if p in out])
    # Both occurrences replaced with the identical placeholder string.
    assert out.count(sess._to_placeholder["a@b.com"]) == 2


def _tagging_pipeline(values: dict[str, tuple[str, float]]):
    """A fake NER pipeline tagging every whole-word occurrence of `values`
    ({text: (label, score)}), for both the single-chunk full pass and the
    batched sentence pass."""
    import re as _re

    def run(chunk):
        out = []
        for value, (label, score) in values.items():
            for m in _re.finditer(r"(?<!\w)" + _re.escape(value) + r"(?!\w)", chunk):
                out.append({"entity_group": label, "start": m.start(),
                            "end": m.end(), "score": score})
        return out

    def fake(inputs, **_kw):
        return [run(c) for c in inputs] if isinstance(inputs, list) else run(inputs)
    return fake


# ── Case variants share one placeholder ───────────────────────────────────────
#
# Measured live: "Jake called me. Later Jaek emailed. Also jake texted." gave
# "Jaek" §FIRSTNAME_1§ and "jake" §FIRSTNAME_2§ — the cloud model was told
# about two people where there was one.

def test_case_variants_of_a_name_share_one_placeholder(monkeypatch):
    text = "Jake called. Then jake emailed. JAKE texted too."
    monkeypatch.setattr(mirror, "_pipeline", _tagging_pipeline(
        {"Jake": ("FIRSTNAME", 0.99), "jake": ("FIRSTNAME", 0.99), "JAKE": ("FIRSTNAME", 0.99)}))
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert out == "§FIRSTNAME_1§ called. Then §FIRSTNAME_1§ emailed. §FIRSTNAME_1§ texted too."
    # The reply restores the spelling the user first used.
    assert sess.rehydrate("say hi to §FIRSTNAME_1§") == "say hi to Jake"


def test_a_misspelling_is_not_merged_into_the_name(monkeypatch):
    """Case only — a typo distance that catches "Jaek" also collapses
    genuinely different people (Jon/Joan)."""
    monkeypatch.setattr(mirror, "_pipeline", _tagging_pipeline(
        {"Jake": ("FIRSTNAME", 0.99), "Jaek": ("FIRSTNAME", 0.99)}))
    sess = mirror.ScrubSession()
    sess.scrub("Jake called. Jaek emailed.")
    assert sess._to_placeholder["Jake"] != sess._to_placeholder["Jaek"]


def test_case_variants_of_a_password_stay_distinct(monkeypatch):
    """Case is part of a secret. Folding it would rehydrate the wrong
    password into whichever tool call used the second one."""
    monkeypatch.setattr(mirror, "_pipeline", _tagging_pipeline(
        {"Hunter2xyz": ("PASSWORD", 0.99), "hunter2xyz": ("PASSWORD", 0.99)}))
    sess = mirror.ScrubSession()
    out = sess.scrub("old: Hunter2xyz new: hunter2xyz")
    assert sess._to_placeholder["Hunter2xyz"] != sess._to_placeholder["hunter2xyz"]
    assert sess.rehydrate(out) == "old: Hunter2xyz new: hunter2xyz"


def test_the_reveal_has_one_entry_per_placeholder(monkeypatch):
    """scheduler.py builds {placeholder: original} from this list to rehydrate
    tool calls. A second entry for a case variant would make that map restore
    a different spelling than the streamed reply does."""
    monkeypatch.setattr(mirror, "_pipeline", _tagging_pipeline(
        {"Jake": ("FIRSTNAME", 0.99), "jake": ("FIRSTNAME", 0.99)}))
    sess = mirror.ScrubSession()
    sess.scrub("Jake called. Then jake emailed.")
    placeholders = [e["placeholder"] for e in sess.mapping]
    assert placeholders == ["§FIRSTNAME_1§"]
    assert sess.mapping[0]["original"] == "Jake"


# ── Repeated values: the model goes blind to them ────────────────────────────
#
# Measured 2026-09-13 against the real model: one mention of a name is caught
# in every sentence position, but the SAME name mentioned three times puts
# 0.98 on "not PII" for every occurrence, and all three leaked. 55% of 840
# name occurrences across repetition shapes leaked; "Denver" x3 was 0/3.
# `_collapsing_pipeline` reproduces exactly that behaviour: it tags a value
# only in an input where that value occurs once.

def _collapsing_pipeline(values: dict[str, str], score: float = 0.99):
    import re as _re

    def run(chunk):
        out = []
        for value, label in values.items():
            hits = list(_re.finditer(r"(?<!\w)" + _re.escape(value) + r"(?!\w)",
                                     chunk, _re.IGNORECASE))
            if len(hits) == 1:
                out.append({"entity_group": label, "start": hits[0].start(),
                            "end": hits[0].end(), "score": score})
        return out

    def fake(inputs, **_kw):
        return [run(c) for c in inputs] if isinstance(inputs, list) else run(inputs)
    return fake


def test_a_name_repeated_across_sentences_never_reaches_the_provider(monkeypatch):
    """The live message shape, with the spellings made identical: the full
    pass sees three Jakes and tags none of them."""
    text = "Jake called me. Later Jake emailed. Also Jake texted."
    monkeypatch.setattr(mirror, "_pipeline", _collapsing_pipeline({"Jake": "FIRSTNAME"}))
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert "Jake" not in out
    assert out == "§FIRSTNAME_1§ called me. Later §FIRSTNAME_1§ emailed. Also §FIRSTNAME_1§ texted."
    assert sess.rehydrate(out) == text


def test_a_repeated_city_on_separate_lines_is_scrubbed(monkeypatch):
    """Not a names-only problem — measured, "Denver" x3 was caught 0/3.
    Lines are isolated as well as sentences: a chat log has no full stops."""
    text = "moving to Denver\nDenver rent is high\nstill, Denver"
    monkeypatch.setattr(mirror, "_pipeline", _collapsing_pipeline({"Denver": "CITY"}))
    out = mirror.ScrubSession().scrub(text)
    assert "Denver" not in out


def test_a_name_twice_in_one_sentence_is_covered_by_propagation(monkeypatch):
    """Sentence isolation alone cannot see this one — both occurrences share
    a sentence. Found once elsewhere, the value covers every occurrence."""
    text = "Jake called. I told Jake that Jake was right."
    monkeypatch.setattr(mirror, "_pipeline", _collapsing_pipeline({"Jake": "FIRSTNAME"}))
    out = mirror.ScrubSession().scrub(text)
    assert "Jake" not in out


def test_the_isolation_pass_cannot_add_a_once_only_value(monkeypatch):
    """Run over a sentence on its own the model loses context and invents
    things (measured: 'Singleton' as FIRSTNAME). Its spans are only kept for a
    value that repeats — a once-only value is the full pass's call."""
    # The first sentence shares words with the second, so it IS isolated —
    # the filter under test is the value's count, not window selection.
    text = "Use a Singleton for the factory. The factory owns it."
    assert any("Singleton" in c for _, c in mirror._isolation_windows(text))

    def fake(inputs, **_kw):
        if not isinstance(inputs, list):
            return []  # the full pass, with context, tags nothing
        return [[{"entity_group": "FIRSTNAME", "start": c.index("Singleton"),
                  "end": c.index("Singleton") + len("Singleton"), "score": 0.95}]
                if "Singleton" in c else [] for c in inputs]

    monkeypatch.setattr(mirror, "_pipeline", fake)
    assert mirror.ScrubSession().scrub(text) == text


def test_propagation_is_exact_case(monkeypatch):
    """One spurious sentence-initial "Will" must not take every "will" in the
    text with it."""
    text = "Will it pass? I will check. Will said so."
    monkeypatch.setattr(mirror, "_pipeline", _tagging_pipeline({"Will": ("FIRSTNAME", 0.95)}))
    out = mirror.ScrubSession().scrub(text)
    assert "I will check" in out


def test_propagation_rechecks_the_context_gate_at_each_position(monkeypatch):
    """EYECOLOR is anchored on "eye" nearby — a property of the position, not
    the word. The same "blue" far from any eye stays."""
    text = ("my eyes are blue, always have been. "
            "Unrelated, but for the dashboard I would like the blue theme please.")
    first_blue = text.index("blue")

    def fake(inputs, **_kw):
        full = [{"entity_group": "EYECOLOR", "start": first_blue,
                 "end": first_blue + 4, "score": 0.99}]
        return [[] for _ in inputs] if isinstance(inputs, list) else full

    monkeypatch.setattr(mirror, "_pipeline", fake)
    out = mirror.ScrubSession().scrub(text)
    assert "eyes are §EYECOLOR_1§" in out
    assert "the blue theme" in out


def test_a_number_is_not_propagated(monkeypatch):
    """The blindness is to words. An AMOUNT tagged once says nothing about
    every other "30" in the text."""
    text = "I owe 30 dollars. The grace period is 30 days."
    start = text.index("30")

    def fake(inputs, **_kw):
        full = [{"entity_group": "AMOUNT", "start": start, "end": start + 2, "score": 0.99}]
        return [[] for _ in inputs] if isinstance(inputs, list) else full

    monkeypatch.setattr(mirror, "_pipeline", fake)
    out = mirror.ScrubSession().scrub(text)
    assert "is 30 days" in out


def test_an_isolation_pass_failure_keeps_the_full_pass_result(monkeypatch):
    """The second pass is additive. If it raises, what the full pass found
    must still be scrubbed and the turn must not fail."""
    text = "Priya called. Priya emailed. My card is 4111-1111-1111-1111."
    start = text.index("Priya")

    def fake(inputs, **_kw):
        if isinstance(inputs, list):
            raise RuntimeError("simulated batch failure")
        return [{"entity_group": "FIRSTNAME", "start": start, "end": start + 5, "score": 0.99}]

    monkeypatch.setattr(mirror, "_pipeline", fake)
    out = mirror.ScrubSession().scrub(text)
    assert "Priya" not in out
    assert "4111-1111-1111-1111" not in out


def test_single_sentence_text_skips_the_isolation_pass():
    assert mirror._isolation_windows("Jake called Jake") == []


def test_isolation_windows_only_cover_sentences_with_a_repeated_word():
    text = "Jake called. Nothing here repeats. Jake emailed."
    chunks = [chunk.strip() for _, chunk in mirror._isolation_windows(text)]
    assert chunks == ["Jake called.", "Jake emailed."]


def test_isolation_windows_do_not_split_a_decimal():
    text = "pi is 3.14 roughly. pi is irrational."
    chunks = [chunk.strip() for _, chunk in mirror._isolation_windows(text)]
    assert chunks == ["pi is 3.14 roughly.", "pi is irrational."]


def test_distinct_values_get_distinct_placeholders():
    sess = mirror.ScrubSession()
    sess.scrub("first@example.com and second@example.com")
    assert sess._to_placeholder["first@example.com"] != sess._to_placeholder["second@example.com"]


def test_empty_string_is_a_no_op():
    sess = mirror.ScrubSession()
    assert sess.scrub("") == ""
    assert sess.rehydrate("") == ""


def test_clean_text_is_unchanged():
    sess = mirror.ScrubSession()
    text = "just a normal sentence about nothing sensitive"
    assert sess.scrub(text) == text


# ── Rehydration safety nets ───────────────────────────────────────────────────

def test_unmapped_placeholder_is_stripped_not_leaked():
    """If the model echoes or invents a §LABEL_n§ token this session never
    produced, rehydrate() must never let that raw placeholder reach the user
    — the "safety net" the module docstring describes. A raw §EMAIL_1§
    leaking to a real user reads as a bug in the product's own syntax."""
    sess = mirror.ScrubSession()
    sess.scrub("nothing sensitive here")  # empty mapping
    out = sess.rehydrate("the model made up §EMAIL_1§ from nowhere")
    assert "§EMAIL_1§" not in out
    assert "§" not in out


def test_rehydrate_restores_only_whats_actually_mapped():
    sess = mirror.ScrubSession()
    scrubbed = sess.scrub("email me at real@example.com")
    injected = scrubbed + " also §PHONENUMBER_99§"
    out = sess.rehydrate(injected)
    assert "real@example.com" in out          # the real mapping restored
    assert "§PHONENUMBER_99§" not in out      # the invented one stripped


def test_longer_placeholder_ids_not_clobbered_by_shorter_prefix():
    """§EMAIL_1§ and §EMAIL_10§ must not collide — rehydrate() replaces
    longest placeholders first specifically to prevent this."""
    sess = mirror.ScrubSession()
    for i in range(11):
        sess.scrub(f"user{i}@example.com")
    scrubbed_all = " ".join(sess._to_placeholder[f"user{i}@example.com"] for i in range(11))
    out = sess.rehydrate(scrubbed_all)
    for i in range(11):
        assert f"user{i}@example.com" in out


# ── Numeric-sequence guard ───────────────────────────────────────────────────
#
# Regression tests for a real false-positive class found 2026-08-30 by manual
# testing a plain-language TCP congestion-control explanation: the DeBERTa
# model confidently (>=0.90) tagged a slow-start doubling sequence as MAC, a
# bridge-weight-limit analogy's decimal steps as IPV4, and a bracketed
# window-size list as NEARBYGPSCOORDINATE. Pure text/regex logic, so these run
# without the model — same reasoning as the fragment-check tests above.

def test_arrow_chain_is_not_flagged_as_pii():
    idx_text = "the window doubles: 1→2→4→8→16 each round-trip"
    idx = idx_text.index("1")
    assert mirror._is_numeric_sequence_fragment(idx_text, idx, idx + 1)


def test_decimal_step_sequence_is_not_flagged_as_pii():
    """The exact false positive: '8.1, 8.2, 8.3' tagged IPV4 by the model."""
    text = "load it up: 8.1, 8.2, 8.3 tons, getting nervous"
    idx = text.index("8.2")
    assert mirror._is_numeric_sequence_fragment(text, idx, idx + 3)


def test_bracketed_number_list_is_not_flagged_as_pii():
    text = "window sizes were [1,2,4,8,16,32] across the run"
    idx = text.index("1")
    assert mirror._is_numeric_sequence_fragment(text, idx, idx + 1)


def test_real_ipv4_is_still_flagged_by_the_regex_backstop():
    """The fix must not swallow genuine IPv4 addresses — a dotted quad has no
    3+-way arrow/comma chain around it, so the guard must leave it alone and
    the regex pattern (tested elsewhere) must still catch it."""
    sess = mirror.ScrubSession()
    out = sess.scrub("connect to 10.0.0.42 on port 8080")
    assert "10.0.0.42" not in out


def test_two_number_pair_is_not_treated_as_a_sequence():
    """A real GPS pair is two comma-joined floats — exactly one separator.
    The guard requires 3+ numbers (2+ separators) so it must not fire here,
    otherwise a real coordinate pair would be waved through unredacted."""
    text = "meet at 37.7749, -122.4194 please"
    idx = text.index("37.7749")
    assert not mirror._is_numeric_sequence_fragment(text, idx, idx + 7)


def test_single_bare_number_is_not_treated_as_a_sequence():
    text = "scale replicas to 12 for now"
    idx = text.index("12")
    assert not mirror._is_numeric_sequence_fragment(text, idx, idx + 2)


# ── Internal <prefix>_<hex> ids are not PII ──────────────────────────────────

def test_a_workspace_id_is_not_flagged_as_pii():
    """The exact false positive, measured live: a create_workspace tool
    result echoing 'ws_01a0515b846c7001abba5c4597054345' back into the
    transcript got tagged IBAN on the next model call. Scrubbing this
    doesn't hide anything about the user — it breaks update_workspace,
    which needs the SAME id back on a later turn."""
    text = "workspace ws_01a0515b846c7001abba5c4597054345 v1: main.md"
    idx = text.index("ws_")
    assert mirror._is_internal_id_fragment(text, idx, idx + len("ws_01a0515b846c7001abba5c4597054345"))


def test_a_result_store_id_is_not_flagged_as_pii():
    text = "see res_ab12cd34ef567890 for the full output"
    idx = text.index("res_")
    assert mirror._is_internal_id_fragment(text, idx, idx + len("res_ab12cd34ef567890"))


def test_only_the_hex_tail_of_an_id_is_still_recognised():
    """The model sometimes tags only part of the id — the giveaway prefix
    can sit outside a short span, which is why this is windowed rather
    than checked against the span's own text alone."""
    text = "workspace ws_01a0515b846c7001abba5c4597054345 v1: main.md"
    idx = text.index("846c7001")
    assert mirror._is_internal_id_fragment(text, idx, idx + 8)


def test_a_bare_prefix_word_alone_is_not_treated_as_an_id():
    text = "please review the ws changes before merging"
    idx = text.index("ws ")
    assert not mirror._is_internal_id_fragment(text, idx, idx + 2)


def test_a_real_iban_shaped_string_is_still_flagged(monkeypatch):
    """The fix must not swallow a genuine account number just because it is
    long and alphanumeric — only Primnox's own <prefix>_<hex> shape is
    exempt, and an IBAN has no underscore in it at all."""
    text = "my IBAN is DE89370400440532013000, please use it"
    start = text.index("DE89370400440532013000")
    end = start + len("DE89370400440532013000")

    def fake_pipeline(chunk):
        return [{"entity_group": "IBAN", "start": start, "end": end, "score": 0.99}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert "DE89370400440532013000" not in out


def test_the_end_to_end_scrub_leaves_a_workspace_id_untouched(monkeypatch):
    """Reproduction of the live failure: the model tags the id IBAN at high
    confidence and _detect_spans's shape filter must still let it through."""
    text = "workspace ws_01a0515b846c7001abba5c4597054345 v1: main.md"
    start = text.index("ws_01a0515b846c7001abba5c4597054345")
    end = start + len("ws_01a0515b846c7001abba5c4597054345")

    def fake_pipeline(chunk):
        return [{"entity_group": "IBAN", "start": start, "end": end, "score": 0.95}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert out == text


# ── StreamRehydrator: chunked/streamed rehydration ───────────────────────────

def test_stream_rehydrator_restores_placeholder_split_across_chunks():
    sess = mirror.ScrubSession()
    scrubbed = sess.scrub("contact leak@example.com now")
    placeholder = sess._to_placeholder["leak@example.com"]
    mid = len(placeholder) // 2

    rehy = mirror.StreamRehydrator(sess)
    out = ""
    # Feed the placeholder split across two chunks, as a real token stream
    # would — the whole point of the buffering logic under test.
    out += rehy.feed(scrubbed[: scrubbed.index(placeholder) + mid])
    out += rehy.feed(scrubbed[scrubbed.index(placeholder) + mid:])
    out += rehy.flush()
    assert out == "contact leak@example.com now"


def test_stream_rehydrator_flush_drops_dangling_partial():
    """A stream that ends mid-placeholder (the model's reply got cut off)
    must not leak the dangling fragment — flush() strips it rather than
    emitting a truncated §EMAIL_ with no closing §."""
    sess = mirror.ScrubSession()
    sess.scrub("contact cut@example.com")
    placeholder = sess._to_placeholder["cut@example.com"]

    rehy = mirror.StreamRehydrator(sess)
    rehy.feed("reply ends mid " + placeholder[:-1])  # missing the closing §
    out = rehy.flush()
    assert "§" not in out
    assert placeholder[:-1] not in out or placeholder[:-1].rstrip("§") not in out


def test_stream_rehydrator_never_emits_raw_placeholder_across_feeds():
    sess = mirror.ScrubSession()
    scrubbed = sess.scrub("email dana@example.com")
    rehy = mirror.StreamRehydrator(sess)
    accumulated = ""
    for ch in scrubbed:
        accumulated += rehy.feed(ch)
    accumulated += rehy.flush()
    assert accumulated == "email dana@example.com"
    assert "§" not in accumulated


# ── The gate itself: gateway.stream_completion() ─────────────────────────────

class _RecordingProvider:
    """A fake non-local provider that records exactly what it was handed, so
    a test can assert on the actual bytes crossing the boundary rather than
    trusting a side-effect."""
    name = "recording-fake"
    base_url = "https://fake.example"
    is_local = False
    api_key = "fake-key-for-tests"

    def __init__(self):
        self.received_messages: list[dict] | None = None

    def stream(self, messages, model=None, usage=None):
        self.received_messages = messages
        yield "ok "
        yield "done"


class _LocalRecordingProvider(_RecordingProvider):
    name = "recording-fake-local"
    is_local = True


@pytest.fixture
def gateway_module(monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from primnox2.models import gateway
    return gateway


def test_cloud_route_scrubs_pii_before_reaching_the_provider(gateway_module, monkeypatch):
    monkeypatch.setattr(mirror, "_pipeline", None)
    provider = _RecordingProvider()
    monkeypatch.setattr(gateway_module, "active_provider", lambda: (provider, "fake-model"))

    secret_email = "realvictim@personal-domain.example"
    messages = [{"role": "user", "content": f"my email is {secret_email}, remember it"}]

    list(gateway_module.stream_completion(messages))

    assert provider.received_messages is not None
    sent_text = " ".join(
        m["content"] for m in provider.received_messages if isinstance(m.get("content"), str)
    )
    assert secret_email not in sent_text, (
        "PII reached a cloud provider's stream() call unscrubbed — this is "
        "the exact failure the Privacy Mirror gate exists to prevent."
    )


def test_local_route_is_never_scrubbed(gateway_module, monkeypatch):
    """Local providers must see the FULL, unmodified payload — scrubbing a
    request that never leaves the device is pure fidelity loss with no
    privacy benefit."""
    provider = _LocalRecordingProvider()
    monkeypatch.setattr(gateway_module, "active_provider", lambda: (provider, "local-model"))

    secret_email = "onlyfor@localmodel.example"
    messages = [{"role": "user", "content": f"my email is {secret_email}"}]

    list(gateway_module.stream_completion(messages))

    assert provider.received_messages is not None
    sent_text = provider.received_messages[0]["content"]
    assert secret_email in sent_text


def test_reply_is_rehydrated_before_leaving_stream_completion(gateway_module, monkeypatch):
    """The other half of the gate: whatever placeholder the cloud model
    echoes back must be restored to the real value before a single token
    reaches the caller — never leaked as a raw §LABEL_n§ token."""
    monkeypatch.setattr(mirror, "_pipeline", None)

    class _EchoingProvider(_RecordingProvider):
        def stream(self, messages, model=None, usage=None):
            self.received_messages = messages
            # Echo back whatever placeholder the scrubber assigned, split
            # across two yields the way a real token stream would arrive.
            # The user's message: when anything was scrubbed, messages[0] is
            # the gateway's privacy note, whose example placeholder maps to
            # nothing.
            content = messages[-1]["content"]
            import re
            m = re.search(r"§[A-Z_]+\d+§", content)
            placeholder = m.group(0) if m else "NO_PLACEHOLDER_FOUND"
            half = len(placeholder) // 2
            yield f"got it: {placeholder[:half]}"
            yield placeholder[half:]

    provider = _EchoingProvider()
    monkeypatch.setattr(gateway_module, "active_provider", lambda: (provider, "fake-model"))

    secret = "leak-me-not@example.com"
    messages = [{"role": "user", "content": f"email is {secret}"}]

    out = "".join(gateway_module.stream_completion(messages))
    assert secret in out, "the echoed placeholder was not rehydrated back to the real value"
    assert "§" not in out, "a raw placeholder token leaked to the caller"


def test_scrub_map_output_param_carries_the_reveal(gateway_module, monkeypatch):
    monkeypatch.setattr(mirror, "_pipeline", None)
    provider = _RecordingProvider()
    monkeypatch.setattr(gateway_module, "active_provider", lambda: (provider, "fake-model"))

    messages = [{"role": "user", "content": "email pii@example.com please"}]
    scrub_map: list = []
    list(gateway_module.stream_completion(messages, scrub_map=scrub_map))

    assert len(scrub_map) == 1
    assert scrub_map[0]["original"] == "pii@example.com"
    assert scrub_map[0]["label"] == "EMAIL"


def test_privacy_mirror_disabled_setting_sends_unscrubbed(gateway_module, monkeypatch):
    """The off switch must actually work — settings_service returning "off"
    should skip scrubbing entirely, matching V1's `privacy_mirror_enabled`
    toggle semantics."""
    from primnox2.settings import service as settings_service
    monkeypatch.setattr(settings_service, "get",
                         lambda key, default=None: "off" if key == "privacy.mirror_enabled" else default)
    provider = _RecordingProvider()
    monkeypatch.setattr(gateway_module, "active_provider", lambda: (provider, "fake-model"))

    secret = "shouldnotbescrubbed@example.com"
    messages = [{"role": "user", "content": f"email {secret}"}]
    list(gateway_module.stream_completion(messages))

    assert provider.received_messages[0]["content"] == f"email {secret}"


def test_scrub_failure_fails_open_with_a_warning_not_a_crash(gateway_module, monkeypatch, caplog):
    """If the scrubber itself raises (a bug, a missing dependency), the turn
    must still complete — V1's own documented choice at this exact boundary
    ("log and continue unscrubbed" rather than block the user's message
    entirely). Verified here for the failure path specifically, since a
    swallowed exception is exactly the kind of thing that stops looking
    tested once the happy path is proven."""
    provider = _RecordingProvider()
    monkeypatch.setattr(gateway_module, "active_provider", lambda: (provider, "fake-model"))

    def _boom(*a, **kw):
        raise RuntimeError("simulated scrubber failure")
    monkeypatch.setattr(mirror, "ensure_model_ready", _boom)

    messages = [{"role": "user", "content": "hello"}]
    result = "".join(gateway_module.stream_completion(messages))
    assert result == "ok done"
    assert provider.received_messages == messages


# ── Arithmetic is not an amount ──────────────────────────────────────────────

def test_an_arithmetic_expression_is_not_scrubbed_as_an_amount(monkeypatch):
    """Measured live: "compute 2**20" reached the model as "compute
    §AMOUNT_1§" (AMOUNT 0.948 — more confident than on a real sum of money),
    so it re-ran the previous turn's code and the turn failed."""
    text = "Now use run_python to compute 2**20."
    start = text.index("2**20")

    def fake_pipeline(chunk):
        return [{"entity_group": "AMOUNT", "start": start, "end": start + 5, "score": 0.948}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    assert mirror.ScrubSession().scrub(text) == text


def test_a_spaced_product_is_not_scrubbed_either(monkeypatch):
    text = "what is 1500 * 12 for the year"
    start = text.index("1500")

    def fake_pipeline(chunk):
        return [{"entity_group": "AMOUNT", "start": start, "end": start + 4, "score": 0.95}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    assert mirror.ScrubSession().scrub(text) == text


def test_a_pin_is_still_scrubbed_next_to_no_operator(monkeypatch):
    """The arithmetic check keys on an operator between digits; a bare PIN
    has none and must still be replaced."""
    text = "my pin is 4432"
    start = text.index("4432")

    def fake_pipeline(chunk):
        return [{"entity_group": "PIN", "start": start, "end": start + 4, "score": 0.99}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    assert "4432" not in mirror.ScrubSession().scrub(text)


def test_a_dashed_card_number_is_not_mistaken_for_subtraction(monkeypatch):
    """'-' is deliberately not an operator: cards, phones and dates use it."""
    text = "account 1234-5678-9012"
    start = text.index("1234")

    def fake_pipeline(chunk):
        return [{"entity_group": "ACCOUNTNUMBER", "start": start, "end": len(text), "score": 0.99}]

    monkeypatch.setattr(mirror, "_pipeline", fake_pipeline)
    assert "1234-5678-9012" not in mirror.ScrubSession().scrub(text)


# ── Identifier / shape false positives (computer-use turn, 2026-11) ───────────
#
# Measured live: window handles, UI refs, a model id and a normalized
# coordinate were pseudonymised, so the model got "win_§X§_§Y§" back and could
# not control the window. Decided on shape, not score.

def _tag_once(monkeypatch, text, value, label, score=0.99):
    start = text.index(value)
    end = start + len(value)

    def fake(chunk):
        return [{"entity_group": label, "start": start, "end": end, "score": score}]
    monkeypatch.setattr(mirror, "_pipeline", fake)
    return mirror.ScrubSession().scrub(text)


@pytest.mark.parametrize("text,value,label", [
    ("model is claude-sonnet-5-5 today", "claude-sonnet-5-5", "USERNAME"),
    ("use gemini-2.5-flash here", "gemini-2.5-flash", "USERNAME"),
    ("you have 1 window open", "1", "AGE"),
    ("found 19 elements", "19", "AGE"),
    ("handle win_3147932_23720 is live", "_23720", "ACCOUNTNUMBER"),
    ("handle win_66572_11452 is live", "_11452", "AMOUNT"),
    ("click [c3@1] now", "[c3@1]", "IPV6"),
    ("click [c52@1] now", "[c52@1]", "IPV6"),
    ("click c58@1] now", "c58@1]", "IPV6"),
    ("click at [0.5, 0.5] now", "[0.5, 0.5]", "NEARBYGPSCOORDINATE"),
    ("title _66572_11452  @user - Discord - Discord.exe (1197x687)",
     "_66572_11452  @user - Discord - Discord.exe", "URL"),
])
def test_identifier_shaped_false_positives_are_left_alone(monkeypatch, text, value, label):
    assert _tag_once(monkeypatch, text, value, label) == text


def test_handle_survives_a_whole_scrub_unchanged(monkeypatch):
    text = "focus win_66572_11452 then click [c4@1]"
    fake = _tagging_pipeline({"_11452": ("ACCOUNTNUMBER", 0.99), "[c4@1]": ("IPV6", 0.99),
                              "66572": ("AMOUNT", 0.99)})
    monkeypatch.setattr(mirror, "_pipeline", fake)
    assert mirror.ScrubSession().scrub(text) == text


@pytest.mark.parametrize("text,value,label", [
    ("write me at priya@example.com", "priya@example.com", "EMAIL"),
    ("call +91 98765 43210 please", "+91 98765 43210", "PHONENUMBER"),
    ("server at 192.168.1.10 is down", "192.168.1.10", "IPV4"),
    ("host is 2001:db8::1 today", "2001:db8::1", "IPV6"),
    ("bracketed [2001:db8::1]:8080", "[2001:db8::1]", "IPV6"),
    ("my name is Priya", "Priya", "FIRSTNAME"),
    ("I am 25 years old", "25", "AGE"),
    ("age: 31", "31", "AGE"),
    ("I'm 42", "42", "AGE"),
    ("he lives at 37.7749, -122.4194", "37.7749, -122.4194", "NEARBYGPSCOORDINATE"),
    ("account 123456789012 is mine", "123456789012", "ACCOUNTNUMBER"),
    ("username is john_doe_99", "john_doe_99", "USERNAME"),
    ("see https://example.com/a/b now", "https://example.com/a/b", "URL"),
])
def test_real_pii_is_still_scrubbed(monkeypatch, text, value, label):
    out = _tag_once(monkeypatch, text, value, label)
    assert value not in out
    assert "§" in out


# ── Pattern backstop: phones, Indian IDs, credentials, hidden characters ─────
# What beta.1 (no model) and the model's blind spots depend on. Values are
# synthetic. Measured with scripts/pii_redteam.py --regex-only: phone_formats
# 40/40 -> 0/40 leaked, indian_ids 18/18 -> 0/18, credentials 17/24 -> 1/24.

@pytest.mark.parametrize("text, value", [
    ("call me on +91 98765 43210", "98765 43210"),
    ("mera number +91-99887-76655 hai", "99887-76655"),
    ("ping +919988776655", "9988776655"),
    ("landline 040-2345 6789", "2345 6789"),
    ("dial 07012345678", "7012345678"),
    ("mob 98 76 54 32 10", "98 76 54 32 10"),
    ("(+91) 88776 65544", "88776 65544"),
    ("us office (415) 555-0132", "555-0132"),
    ("uk +44 7700 900123", "900123"),
    ("dotted 98.765.432.10", "98.765.432.10"),
    ("wa.me/919876543210", "9876543210"),
    ("मेरा नंबर ९८७६५ ४३२१० है", "९८७६५ ४३२१०"),
    ("phone ９８７６５ ４３２１０", "９８７６５ ４３２１０"),
    ("number is nine eight seven six five four three two one zero", "nine eight seven"),
    ("likho: nau aath saat chhe paanch chaar teen do ek shunya", "nau aath saat"),
    ("aadhaar no 4821 7390 5516", "7390"),
    ("mera aadhaar 482173905516 hai", "482173905516"),
    ("PAN BQRPS4821K", "BQRPS4821K"),
    ("my pan card number is bqrps4821k", "bqrps4821k"),
    ("pay to rahul.sharma@okaxis", "rahul.sharma@okaxis"),
    ("UPI kar do 9876543210@ybl pe", "9876543210"),
    ("account number 50100234567890, IFSC", "50100234567890"),
    ("passport K1234567 expires next year", "K1234567"),
    ("car MH12AB1234 parked outside", "MH12AB1234"),
    ("password is hunter2", "hunter2"),
    ("PASSWORD: Summer2024!", "Summer2024"),
    ("DATABASE_PASSWORD=Rahul@1995", "Rahul@1995"),
    ("aws_access_key_id = AKIAABCDEFGHIJKLMNOP", "AKIAABCDEFGHIJKLMNOP"),
    ("SLACK_BOT_TOKEN=\"xoxb-123456789012-abcdefghij\"", "xoxb-123456789012"),
    ("pin is 4 4 3 2", "4 4 3 2"),
    ("card 4111.1111.1111.1111", "4111.1111.1111.1111"),
    ("amex 3782 822463 10005", "822463"),
    ("exp 09/28 cvv 123", "09/28"),
    ("IBAN GB82 WEST 1234 5698 7654 32", "5698 7654"),
    ("IPv6 2401:4900:1c2a:3f00::1", "2401:4900"),
    ("IMEI 35-209900-176148-1", "209900"),
    ("I'm at 17.4486, 78.3908", "17.4486"),
])
def test_pattern_backstop_scrubs_value(text, value):
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert value not in out, out
    assert sess.rehydrate(out) == text


@pytest.mark.parametrize("text", [
    "The meeting is on 2026-11-29 at 10:30, room 4B.",
    "Python 3.13.1 and node v20.11.0 are installed.",
    "The population of India is 1428627663 people.",
    "ek do teen chaar, let's go!",
    "npm install react@18.3.1 and @types/node",
    "Time 12:30:45, ratio 16:9",
    "The password field is required.",
    "token = tokenizer.encode(text)",
    "cache_key = build_cache_key_for_user(user_id)",
    "git checkout 9e2e8c4b1f0a7d6e5c3b2a1908f7e6d5c4b3a291",
    "upgrade to version 4.2.1.0",
    "Version 10.0.26300.9457 of Windows",
    "account balance is 2500",
    "दाम ५०० रुपये है",
])
def test_pattern_backstop_leaves_ordinary_text_alone(text):
    assert mirror.ScrubSession().scrub(text) == text


@pytest.mark.parametrize("hidden", ["​", "‌", "­"])
def test_invisible_character_inside_an_email_does_not_hide_it(hidden):
    text = f"mail rahul.sha{hidden}rma@outlook.com today"
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert "outlook.com" not in out and "rma@" not in out
    assert sess.rehydrate(out) == text, "the round trip must give back the invisible character too"


def test_full_width_at_sign_email_is_scrubbed():
    text = "mail rahul.sharma＠outlook.com"
    sess = mirror.ScrubSession()
    out = sess.scrub(text)
    assert "rahul.sharma" not in out
    assert sess.rehydrate(out) == text


def test_underscored_label_placeholder_is_never_shown_raw():
    """`§API_KEY_1§` has an underscore in its label. The leftover sweep and
    the stream's partial-hold must both treat it as a placeholder."""
    sess = mirror.ScrubSession()
    assert sess.rehydrate("echoed §API_KEY_9§ back") == "echoed [redacted] back"
    r = mirror.StreamRehydrator(sess)
    assert r.feed("value §API_K") == "value "
    assert r.flush() == ""


def test_only_primnox_s_own_system_prompt_is_exempt_from_scrubbing(monkeypatch):
    """Memory facts, graph facts, documents and the user's instructions reach
    the gateway as system messages after the first. They are the user's data:
    before 2026-11-29 they went to the cloud model unscrubbed."""
    from primnox2.models import gateway
    from primnox2.settings import service as settings_service
    monkeypatch.setattr(mirror, "ensure_model_ready", lambda timeout=0: False)
    monkeypatch.setattr(settings_service, "get",
                        lambda k, d=None: "on" if k == "privacy.mirror_enabled" else d)
    msgs = [
        {"role": "system", "content": "You are Primnox. <run_python>code</run_python>"},
        {"role": "system", "content": "The user's own instructions: my number is +91 98765 43210"},
        {"role": "system", "content": "DOCUMENT resume.pdf: write to priya@example.com"},
        {"role": "user", "content": "what is priya@example.com for?"},
    ]
    sess, out = gateway._scrub_outbound(msgs)
    assert out[0]["content"].startswith("You are Primnox. <run_python>code</run_python>")
    assert "98765 43210" not in out[1]["content"]
    assert "priya@example.com" not in out[2]["content"]
    # One session for the whole payload: the same value, one placeholder.
    ph = sess._to_placeholder["priya@example.com"]
    assert ph in out[2]["content"] and ph in out[3]["content"]
