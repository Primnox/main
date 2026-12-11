"""Memory never keeps card or bank numbers, government ID numbers, criminal
history or immigration status, and does not trip on ordinary facts."""
from __future__ import annotations

import pytest

from primnox2.memory import never_save, service


@pytest.mark.parametrize("text", [
    "My Visa card is 4111 1111 1111 1111",
    "card 4242424242424242 expires next year",
    "Account number: 12345678901",
    "My IBAN is GB82 WEST 1234 5698 7654 32",
    "SSN 123-45-6789",
    "My Aadhaar is 2345 6789 0123",
    "passport number: K1234567",
    "The user has a criminal record from 2011",
    "The user's immigration status is pending",
])
def test_refused(text):
    assert never_save.reason(text), text


@pytest.mark.parametrize("text", [
    "The user lives in Pune and works as a designer",
    "Order number 4111 was delivered",
    "Phone: +91 98765 43210",
    "The user prefers metric units",
    "The user has an Aadhaar card",
    "The user's bank is HDFC",
    "Allergic to shellfish",
    "Born on 1998-04-12",
])
def test_allowed(text):
    assert never_save.reason(text) is None, text


def test_remember_refuses_with_a_readable_reason():
    with pytest.raises(service.MemoryRejected) as e:
        service.remember("My card is 4111 1111 1111 1111")
    assert "payment card" in str(e.value)
    assert "Nothing was saved" in str(e.value)


def test_remember_still_saves_an_ordinary_fact():
    out = service.remember("The user plays the violin")
    assert out["stored"]
