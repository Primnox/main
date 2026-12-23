"""Indian names and towns the model doesn't know (privacy/indian_names.py). The names here are not the red team's."""
import json

import pytest

from primnox2.privacy import indian_names, mirror


@pytest.fixture(autouse=True)
def patterns_only(monkeypatch):
    """What is certain without the model, so these say the same on a machine that has none."""
    monkeypatch.setattr(mirror, "_pipeline", None)
    monkeypatch.setattr(mirror, "_ensure_model_loading", lambda: None)


def found(text: str) -> list[str]:
    return [text[s:e] for s, e, _ in sorted(indian_names.find(text))]


def test_a_name_in_its_own_script():
    assert found("कल सुरेश तिवारी आएंगे") == ["सुरेश", "तिवारी"]
    assert found("ரமேஷ் நாளை வருவார்") == ["ரமேஷ்"]
    assert found("মজুমদার কাল আসবেন") == ["মজুমদার"]


def test_a_name_with_its_ending_stuck_on():
    assert found("Sureshko bol do") == ["Sureshko"]
    assert found("Rameshgaru vachcharu") == ["Rameshgaru"]


def test_towns():
    assert [(label) for _, _, label in indian_names.find("Lucknow se Jaipur")] == ["CITY", "CITY"]
    assert found("मैं लखनऊ में हूँ") == ["लखनऊ"]


def test_a_name_that_is_a_word_too_is_one_only_before_a_surname():
    assert found("भारत का विकास और पूजा") == [], "India's progress, and worship"
    assert found("विकास यादव का फ़ोन") == ["विकास", "यादव"]


def test_a_title_says_a_name_follows_but_not_mother_or_sir():
    assert found("డా. సుహాసిని") == ["సుహాసిని"]
    assert found("श्रीमती खंडूरी") == ["खंडूरी"]
    assert found("माता जी और सर जी") == []


@pytest.mark.parametrize("text", [
    "The mall is open, so make a date and bring the oak table to the forum.", "Rama is a brand of margarine; see the Krishna river.",
    "Das Buch liegt in der Ravine. Alkane, Janine, Surat, Manda.",
    "मुझे आज काम करना है और यह बहुत अच्छा है", "from anjali import x", "https://example.com/Suresh/readme", "user@Suresh", "node_Suresh.js"])
def test_words_gods_and_code_are_left_alone(text):
    assert found(text) == []


def test_a_name_and_its_surname_go_together_after_my_name_is():
    """The first was on the list and the second wasn't, and the second went out."""
    text = "मेरा नाम सुरेश खंडूरी है"
    hidden = {text[sp["start"]:sp["end"]] for sp in mirror._detect_spans(text)}
    assert {"सुरेश", "खंडूरी"} <= {w for h in hidden for w in h.split()}


def test_the_list_holds_no_word_everybody_uses():
    lists = json.loads(indian_names.FILE.read_text(encoding="utf-8"))
    known = set(lists["names"]) | set(lists["towns"])
    assert not known & set("करना काम भारत सरकार राज्य विकास पूजा राम नगर Date Mall Oak Forum Merchant Krishna Rama Gandhi Kota Nagar".split())
    assert len(lists["names"]) > 1500 and len(lists["towns"]) > 400


def test_a_missing_list_is_not_a_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(indian_names, "FILE", tmp_path / "gone.json")
    indian_names._lists.cache_clear()
    try:
        assert found("सुरेश") == []
    finally:
        indian_names._lists.cache_clear()
