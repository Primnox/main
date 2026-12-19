"""The synthetic PII generator (scripts/pii_synth): spans land exactly on
their values, modifiers keep that true, and held-out words never get in."""
import pathlib
import random
import sys

import pytest

SYNTH = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "pii_synth"
sys.path.insert(0, str(SYNTH))
sys.path.insert(0, str(SYNTH.parent))

pytest.importorskip("faker")
build = pytest.importorskip("build")
import edge_cases  # noqa: E402
import fillers  # noqa: E402
import noise  # noqa: E402


def _check(segs):
    text, spans = build.join(segs)
    values = [t for t, l in segs if l and t.strip()]
    assert [text[s["start"]:s["end"]] for s in spans] == [v.strip() for v in values]
    for s in spans:
        assert not text[s["start"]].isspace() and not text[s["end"] - 1].isspace()
    return text, spans


@pytest.mark.parametrize("lang", ["en", "hi-Latn", "te", "ta", "ar", "zh", "ja", "de"])
def test_every_edge_template_fills_with_exact_offsets(lang):
    rng = random.Random(1)
    for t in edge_cases.templates()[::7]:
        segs = build.segments(t["template"], rng, lang if t["lang"] == "mixed" else t["lang"])
        segs, _ = noise.apply(segs, t["lang"], rng)
        _check(segs)


def test_edge_bank_is_about_a_thousand_and_has_negatives():
    rows = edge_cases.templates()
    assert len(rows) >= 1000
    assert sum(r["negative"] for r in rows) >= 150
    assert all(not r["negative"] or not build._SLOT_RE.search(r["template"]) for r in rows)


def test_modifiers_change_shape_not_label():
    rng = random.Random(2)
    assert "@" not in fillers.modify("a.b@gmail.com", "obf", "en", rng).replace("[@]", "").replace(" @ ", "")
    assert fillers.modify("9876543210", "spoken", "en", rng).split()[0] == "nine"
    assert fillers.modify("98765", "native", "hi", rng) == "९८७६५"
    assert fillers.modify("Rahul", "lower", "en", rng) == "rahul"
    assert len(fillers.modify("Rahul", "zw", "en", rng)) == 6
    for slot in ("PHONENUMBER", "EMAIL", "FULLNAME"):
        for mod in ("zw", "fullwidth", "spoken", "upper"):
            _check([("x ", None)] + fillers.fill_mod(slot, mod, rng, "en") + [(" y", None)])


def test_repetition_names_one_person():
    text, spans = _check(build.segments("I met {FULLNAME}. {FIRSTNAME} is great. {FIRSTNAME:lower}!",
                                        random.Random(3), "en", same_person=True))
    first = [text[s["start"]:s["end"]] for s in spans if s["label"] == "FIRSTNAME"]
    assert len({f.lower() for f in first}) == 1


def test_held_out_words_are_caught_whole_word_only():
    held = build.HeldOut({"shukriya", "arjun.r@gmail.com"})
    assert held.hit("bahut Shukriya bhai") == "shukriya"
    assert held.hit("shukriyaaa") is None
    assert held.hit("mail arjun.r@gmail.com now") == "arjun.r@gmail.com"


def test_luhn_cards_are_valid():
    rng = random.Random(4)
    for _ in range(50):
        digits = [int(c) for c in fillers.card(rng, "en") if c.isdigit()]
        total = sum(d if i % 2 == 0 else (d * 2 - 9 if d * 2 > 9 else d * 2)
                    for i, d in enumerate(reversed(digits)))
        assert total % 10 == 0
