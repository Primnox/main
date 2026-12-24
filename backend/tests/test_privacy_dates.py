"""Which dates go to a hosted model as they are, and which stay hidden (privacy/mirror.py)."""
from __future__ import annotations

from datetime import date

import pytest

from primnox2.privacy import mirror

Y = date.today().year


def hidden(text: str, span: str, label: str = "DOB") -> bool:
    at = text.index(span)
    return not mirror._is_false_positive_by_shape(text, at, at + len(span), label)


@pytest.mark.parametrize("text,span", [
    (f"Their sister's wedding is on 21 February {Y + 1}.", f"21 February {Y + 1}"), (f"my exam is on {Y + 1}-01-14", f"{Y + 1}-01-14"), ("flight on 12 march, back the 22nd", "12 march"),
    (f"the lease ends on 30/06/{Y + 2}", f"30/06/{Y + 2}"), (f"we moved in on March 3rd, {Y - 1}", f"March 3rd, {Y - 1}"), ("Dentist: Fri 14 Aug", "Fri 14 Aug"), (f"visa until 01.09.{(Y + 1) % 100}", f"01.09.{(Y + 1) % 100}")])
@pytest.mark.parametrize("label", ["DOB", "DATE"])
def test_a_day_of_these_years_can_be_counted_with(text, span, label):
    assert not hidden(text, span, label)


@pytest.mark.parametrize("text,span", [
    ("I was born on 12 March 1998", "12 March 1998"), ("dob 12/03/98", "12/03/98"), ("12/03/1998 is on my form", "12/03/1998"), ("my birthday is 9 August", "9 August"), (f"our baby was born on 3 May {Y}", f"3 May {Y}"),
    (f"Birthday: 14 February {Y + 1}", f"14 February {Y + 1}"), ("she turns 40 on 5 June", "5 June"), ("నా పుట్టినరోజు 9 August", "9 August"), ("married on 4 May 2009", "4 May 2009"), ("form 04/05/71 filed", "04/05/71"), ("code 12/03", "12/03"),
    (f"ref 4821 7733 {Y}", f"4821 7733 {Y}")])
def test_and_what_may_be_a_birth_or_isnt_plainly_a_date_stays_hidden(text, span):
    assert hidden(text, span)


def test_the_birthday_on_another_line_is_another_matter():
    text = f"- Their birthday is 9 August.\n- Their exam is on 14 January {Y + 1}."
    assert hidden(text, "9 August") and not hidden(text, f"14 January {Y + 1}")


@pytest.mark.parametrize("text", ["do i need a visa for vietnam", "my visa expires on 1 september 2027", "visa fee is US$25", "visa on arrival in thailand?", "Tejal needs a visa too", "we want to discover the old town"])
def test_a_visa_for_a_country_is_no_card(text):
    word = "discover" if "discover" in text else "visa"
    assert mirror._is_unrecognised_card_issuer(text, text.index(word), text.index(word) + len(word))


@pytest.mark.parametrize("text", ["pay with my visa card", "my visa ending 4242", "visa 4111 1111 1111 1111", "mastercard or visa, which is better", "i have an amex and a visa"])
def test_and_on_a_line_about_a_card_it_is_one(text):
    assert not mirror._is_unrecognised_card_issuer(text, text.index("visa"), text.index("visa") + 4)


def test_when_a_part_of_a_chat_was_written_is_never_hidden():
    """ "Earlier in this conversation (turns 1 to 24, on Wed 23 December 2026": "turns 24" was read as an age, and the day
    beside it went out as §DATE_1§ (2026-12-24)."""
    import re
    import time

    from primnox2.context import compaction, days
    now = int(time.time() * 1000)
    for first in (now, now - 6 * 86_400_000, now - 40 * 86_400_000):
        head = compaction.fitting({"first_seq": 1, "through_seq": 24, "text": "They plan a trip.", "written": days.span(first, now)}, 4_000)
        for text in (head, f"{days.mark(first)}\nmy birthday is on 3 march"):
            found = list(re.finditer(r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) \d{1,2} [A-Z][a-z]+(?: \d{4})?", text.split("\n")[0]))
            assert found and all(mirror._is_a_date_of_these_years(text, m.start(), m.end()) for m in found), text.split("\n")[0]
