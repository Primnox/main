"""What the person marked with the marker in a chat's replies, told to the model with their next message.

A mark is a place and never words (frontend/src/lib/marks.ts), kept on the device it was made on, and nothing told the model
of it: "explain what I marked" was answered with "I can't see any marks" (2027-01-02). So the interface reads the words off
the page as a message is sent, and they go along with that one message.

They stand there as said by Primnox, not as the person's: they are words out of a reply. Kept with the message, like an
answer on a card is (told.py), memory would have read them as something the person said about themselves. So they are in no
table that is read again, and each message brings what is marked at that moment. A mark taken off is gone from the next one.
"""
from __future__ import annotations

MOST = 20                       # passages
LONGEST = 400                   # characters of one; what stands in the middle of a longer one is left out
IN_ALL = 2_400

LINE = ("\n\n[From Primnox, not written by the user: with the marker they have marked these words in your replies above, in this order. "
        "They can see the marks. Use this when they ask about what they marked or highlighted, or where it bears on their message; "
        "otherwise leave it unmentioned.\n{}]")


def clean(given: object) -> "list[str]":
    """The passages out of a request, as far as they are any: each on one line, none endless, and not more than fit."""
    out: "list[str]" = []
    room = IN_ALL
    for words in given if isinstance(given, list) else []:
        if not isinstance(words, str):
            continue
        words = " ".join(words.split())
        if len(words) > LONGEST:
            words = f"{words[:LONGEST // 2].rstrip()} […] {words[-LONGEST // 2:].lstrip()}"
        if not words or words in out:
            continue
        if len(out) == MOST or len(words) > room:
            break
        out.append(words)
        room -= len(words)
    return out


def aside(passages: "list[str]") -> str:
    """The same, below the person's message. "" when nothing is marked."""
    return LINE.format("\n".join(f"- “{p}”" for p in passages)) if passages else ""
