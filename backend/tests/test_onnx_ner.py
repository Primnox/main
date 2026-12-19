"""onnx_ner groups tokens the way the transformers pipeline's "simple"
aggregation does, since the mirror's score gates were measured on that."""
import pytest

pytest.importorskip("numpy")
from primnox2.privacy.onnx_ner import OnnxTokenClassifier  # noqa: E402

group = OnnxTokenClassifier._group.__get__(object.__new__(OnnxTokenClassifier))


def test_b_b_b_pieces_stay_separate_entities():
    text = "call Aniketh now"
    toks = [("O", .9, 0, 4), ("B-FIRSTNAME", .9, 4, 6), ("B-FIRSTNAME", .8, 6, 10),
            ("B-FIRSTNAME", .7, 10, 12), ("O", .9, 12, 16)]
    out = group(text, toks)
    assert [(e["entity_group"], e["start"], e["end"]) for e in out] == [
        ("FIRSTNAME", 4, 6), ("FIRSTNAME", 6, 10), ("FIRSTNAME", 10, 12)]


def test_i_continues_and_score_is_the_mean():
    text = "ph +91 98765"
    toks = [("O", .9, 0, 2), ("B-PHONENUMBER", .9, 2, 6), ("I-PHONENUMBER", .7, 6, 12)]
    (e,) = group(text, toks)
    assert (e["start"], e["end"], round(e["score"], 3)) == (2, 12, 0.8)
    assert e["word"] == "+91 98765"


def test_a_different_label_starts_a_new_entity():
    toks = [("B-FIRSTNAME", .9, 0, 4), ("I-LASTNAME", .9, 4, 9)]
    assert [e["entity_group"] for e in group("Ravi Kumar", toks)] == ["FIRSTNAME", "LASTNAME"]
