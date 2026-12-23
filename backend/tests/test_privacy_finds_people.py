"""Names, phone numbers and IDs the Privacy Mirror let out, each in the way it did.

docs/PII_REDTEAM.md has the whole measurement: 129 of 633 details got through on 2026-12-22 and 42 a
day later. The model is stood in for by one that finds the names it is told, where it is told.
"""
import re

import pytest

from primnox2.privacy import id_text, mirror, name_lists, plain_text


@pytest.fixture(autouse=True)
def _no_model(monkeypatch):
    monkeypatch.setattr(mirror, "_pipeline", None)


def hidden(text: str) -> list[str]:
    return [s["text"] for s in mirror._detect_spans(text)]


class Model:
    """Tags `finds` ({text: label}) in what it is shown, unless a word stands there twice: that it is blind to."""

    tokenizer = None

    def __init__(self, finds: dict[str, str]):
        self.finds, self.shown = finds, []

    def __call__(self, texts, batch_size=None):
        if isinstance(texts, list):
            return [self(t) for t in texts]
        self.shown.append(texts)
        return [{"entity_group": label, "start": m.start(), "end": m.end(), "score": 0.99}
                for part, label in self.finds.items() if texts.count(part) == 1 for m in re.finditer(re.escape(part), texts)]


@pytest.mark.parametrize("text, number", [
    ("call me on 70123 45678", "70123 45678"), ("mera number 9123456789 hai", "9123456789"),
    ("ph: 98.765.432.10", "98.765.432.10"), ("+91 (987) 654-3210", "+91 (987) 654-3210"), ("0 98765 43210", "98765 43210"),
    ("WhatsApp karo 98 76 54 32 10 pe", "98 76 54 32 10"), ("num: 9-8-7-6-5-4-3-2-1-0", "9-8-7-6-5-4-3-2-1-0"),
    ("US office: (415) 555-0132", "(415) 555-0132"), ("UK mobile +44 7700 900123", "+44 7700 900123"),
    ("landline 040-2345 6789 ext 12", "040-2345 6789"), ("wa.me/919876543210", "919876543210"),
    ("name,phone\nArjun,9123456789", "9123456789"),
    ("mera number ९८७६५ ४३२१० hai", "९८७६५ ४३२१०"), ("నా నంబర్ ౯౮౭౬౫ ౪౩౨౧౦", "౯౮౭౬౫ ౪౩౨౧౦"), ("phone ９８７６５ ４３２１０", "９８７６５ ４３２１０"),
    ("number is nine eight seven six five four three two one zero", "nine eight seven six five four three two one zero"),
    ("aadhaar no 4821 7390 5516", "4821 7390 5516"), ("mera aadhaar 482173905516 hai", "482173905516"),
    ("PAN BQRPS4821K", "BQRPS4821K"), ("my pan card number is bqrps4821k", "bqrps4821k"), ("pay to rahul.s@okaxis", "rahul.s@okaxis"),
    ("gaadi number TS 09 EA 1234 hai", "TS 09 EA 1234"), ("voter id XQR1234567", "XQR1234567"), ("passport K1234567", "K1234567"),
    ("SSN 219-09-9999", "219-09-9999"), ("card 4111.1111.1111.1111", "4111.1111.1111.1111"),
    ("/home/priya/app/.env", "priya"), (r"C:\Users\Priya N\x", "Priya"), (r'"C:\\Users\\anita\\x"', "anita"),
])
def test_a_number_with_a_form_is_hidden_whole(text, number):
    assert number in hidden(text)
    assert number not in mirror._regex_redact(text)


def test_a_list_of_phone_numbers_is_not_a_list_of_versions():
    assert hidden("9876543210, 9123456789, 9988776655") == ["9876543210", "9123456789", "9988776655"]


@pytest.mark.parametrize("text", [
    "x = 8589934592", "scores 60 70 80 90 95 today", "version 10.0.26300.9457", "policy 2024-25", "account 2 of 3", "it took 9876 ms",
    "one two three four five six seven eight nine ten", "order 1234567890 shipped", "2026-12-23 04:29", "a[7012345678 % n]",
    "/home/user/app", r"C:\Users\Public\x", "/Users/$USER/bin", "4111 1111 1111 1112 fails the check", "GET /items/9876543210123",
    "0.9876543210", "license 2.0 or later", "roll 3 dice", "node@paytmx", "BQRPS4821KX",
])
def test_other_numbers_are_left_alone(text):
    assert [s for s in id_text.find(text)] == []


@pytest.mark.parametrize("text, found, whole", [
    ("rahul sharma called", {"rahul shar": "FIRSTNAME"}, "rahul sharma"),
    ("Kondapur is far", {"dapur": "CITY"}, "Kondapur"), ("Rahulko bol do", {"Rahul": "FIRSTNAME"}, "Rahulko"),
])
def test_a_name_found_in_part_is_hidden_whole(monkeypatch, text, found, whole):
    monkeypatch.setattr(mirror, "_pipeline", Model(found))
    assert hidden(text) == [whole]


def test_the_tail_of_an_ordinary_word_is_still_no_name(monkeypatch):
    monkeypatch.setattr(mirror, "_pipeline", Model({"dy": "FIRSTNAME", "cel": "CITY"}))
    assert hidden("howdy, deploy in vercel") == []


@pytest.mark.parametrize("text, name", [
    ("Pr\u200biya called", "Pr\u200biya"), ("Pri\u00adya called", "Pri\u00adya"), ("P r i y a called", "P r i y a"), ("Ｐｒｉｙａ called", "Ｐｒｉｙａ"),
])
def test_what_cannot_be_seen_hides_no_name(monkeypatch, text, name):
    monkeypatch.setattr(mirror, "_pipeline", Model({"Priya": "FIRSTNAME"}))
    assert hidden(text) == [name]
    session = mirror.ScrubSession()
    sent = session.scrub(text)
    assert "iya" not in sent and session.rehydrate(sent) == text, "and it comes back as it was, unseen marks and all"


def test_plain_text_is_the_text_itself():
    assert plain_text.plain("Just words, 1 2 3.\n") is None and plain_text.plain("Café, naïve") is None


def test_a_name_said_three_times_in_one_sentence(monkeypatch):
    model = Model({"Priya": "FIRSTNAME"})
    monkeypatch.setattr(mirror, "_pipeline", model)
    assert hidden("Priya said Priya would call Priya's mom") == ["Priya"] * 3


def test_a_line_of_code_with_many_such_words_costs_few_readings(monkeypatch):
    model = Model({})
    monkeypatch.setattr(mirror, "_pipeline", model)
    code = " ".join(f"Word{a}{b} = Word{a}{b};" for a in "abcdefghij" for b in "abcdefghij")
    mirror._detect_spans(code)
    assert len(model.shown) == len(mirror._token_windows(code)) + mirror._MOST_MENTIONS


def _beside(text: str, *names: str) -> list[str]:
    at = [(m.start(), m.end()) for n in names for m in re.finditer(rf"\b{n}\b", text)]
    return [text[s:e] for s, e in name_lists.beside(text, at)]


def test_in_a_list_of_people_the_rest_are_people_too():
    assert _beside("team: Aarav, Vivaan, Vihaan and Kiara", "Aarav", "Vihaan") == ["Vivaan"]
    log = "[10:00] Rahul: hi\n[10:01] Priya: ok\n[10:02] Rahul: come\n[10:03] Priya: no"
    assert _beside(log, "Priya") == ["Rahul", "Rahul"]


@pytest.mark.parametrize("text, names", [
    ("React, Vue, Svelte and Priya", ["Priya"]), ("However, Rahul, who met Priya, left. Then, Later, Soon", ["Rahul", "Priya"]),
    ("Name: Rahul\nCity: Pune\nState: MH\nNote: x", ["Rahul"]),
])
def test_one_name_makes_no_list(text, names):
    assert _beside(text, *names) == []


@pytest.mark.parametrize("text, name", [("mera naam keerthi hai", "keerthi"), ("en peyar Varun, naan", "Varun"), ("मेरा नाम प्रिया है", "प्रिया"), ("నా పేరు కీర్తి", "కీర్తి")])
def test_what_follows_my_name_is(text, name):
    assert _beside(text) == [name]
    assert _beside("aapka naam kya hai") == []


def test_every_place_is_told_in_the_text_as_it_was_written():
    text = "नंबर ९८७६५ ४३२१०\u200b और PAN BQRPS4821K"
    for s in mirror._detect_spans(text):
        assert text[s["start"]:s["end"]] == s["text"]


def test_two_finds_never_stand_over_each_other(monkeypatch):
    # The first grows to the end of its word, where the second begins: both stand-ins were garbled.
    monkeypatch.setattr(mirror, "_pipeline", Model({"Hyderab": "CITY", "ad 500084 to": "ZIPCODE"}))
    text = "send it from Hyderabad 500084 to me"
    session = mirror.ScrubSession()
    sent = session.scrub(text)
    assert "Hyder" not in sent and "500084" not in sent and session.rehydrate(sent) == text
    spans = mirror._detect_spans(text)
    assert all(a["end"] <= b["start"] for a, b in zip(spans, spans[1:]))
