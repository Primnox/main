"""Indian addresses, by how they are written (privacy/address_text.py). None of these is the red team's."""
import time

import pytest

from primnox2.privacy import address_text, mirror


def found(text: str) -> list[str]:
    return [text[s:e] for s, e, _ in address_text.find(text)]


@pytest.mark.parametrize("text, parts", [
    ("Flat 7B, Green Meadows, Miyapur, Hyderabad 500049", ["Flat 7B", "Green Meadows", "Miyapur", "Hyderabad", "500049"]),
    ("Send it to Door No. 4-51/2, Shastri Nagar, Guntur - 522007 please", ["Door No. 4-51/2", "Shastri Nagar", "Guntur", "522007"]),
    ("my address is 88, Lajpat Colony, Meerut 250001", ["88", "Lajpat Colony", "Meerut", "250001"]),
    ("#17, 2nd Cross, 8th Main, Jayanagar, Bengaluru 560011", ["#17", "2nd Cross", "8th Main", "Jayanagar", "Bengaluru", "560011"]),
    ("Plot No 45, Road No 3, Jubilee Hills", ["Plot No 45", "Road No 3"]),
    ("He lives at B-204, Shanti Apartments, near the big ATM, Andheri West, Mumbai 400058",
     ["B-204", "Shanti Apartments", "near the big ATM", "Andheri West", "Mumbai", "400058"]),
    ("H.No: 12-3/A\nSrinivasa Colony\nWarangal 506002", ["H.No: 12-3/A", "Srinivasa Colony", "Warangal", "506002"]),
    ("Address: 3rd Floor, Prestige Towers, MG Road, Pune 411001. Call before coming.",
     ["3rd Floor", "Prestige Towers", "MG Road", "Pune", "411001"]),
])
def test_every_part_of_an_address(text, parts):
    assert found(text) == parts


@pytest.mark.parametrize("text", [
    "In Phase 2, Block 3 is done, then Unit 4.", "See Section 4, Table 12, Figure 3.", "Sector 7 grew 12%, Phase 3 trials start in May.",
    "We sold 560038 units, then 12 more.", "Issue #42, PR #17, main 3", "print(1, 2, 3)", "Shop 12 items, get 3 free, Main Street style",
    "Paris, London 2024, Rome", "Total 123456, Tax 200000", "Take the MG Road exit, 2 km, then turn", "background: #0B0B0D, 141418",
    "background: #123, main 2", "Gandhi Nagar is in Gujarat."])
def test_what_only_looks_like_one_stays(text):
    assert found(text) == []


def test_the_house_goes_with_the_town(monkeypatch):
    """"12, Nehru Colony": the town was hidden and the door number went out."""
    monkeypatch.setattr(mirror, "_pipeline", None)
    monkeypatch.setattr(mirror, "_ensure_model_loading", lambda: None)
    session = mirror.ScrubSession()
    text = "Courier it to Qtr No. 6, Sector 9, Panchkula 134109 tomorrow"
    sent = session.scrub(text)
    assert not any(part in sent for part in ("6,", "Sector 9", "134109")) and "tomorrow" in sent
    assert session.rehydrate(sent) == text


@pytest.mark.parametrize("text", ["1, " * 60_000, "Flat 1, " * 25_000, "Address: 1\n" * 18_000, "560038 " * 28_000, "Aa " * 66_000, "1" + " " * 200_000])
def test_a_long_text_takes_no_time(text):
    began = time.perf_counter()
    address_text.find(text)
    assert time.perf_counter() - began < 3
