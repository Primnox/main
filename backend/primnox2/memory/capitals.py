"""Names as they are written, in what is kept.

Most people type "my girlfriend riya". With the Privacy Mirror on, the model only saw a stand-in, and what came back in
its place was "riya", as typed. Kept like that it wasn't known for a name: "forget riya" goes by the words that a fact
writes with a capital, and so does what tells that somebody is being talked about (2026-12-24).
"""
from __future__ import annotations

import re

LABELS = frozenset({"FIRSTNAME", "LASTNAME", "MIDDLENAME", "CITY", "STATE"})        # what the Mirror calls people and places
# Names that are words too. "He will go" is not about Will.
_ALSO_WORDS = frozenset("will may rose mark grace hope joy faith art bill sunny june april august summer autumn dawn eve amber ruby pearl daisy lily ivy olive jasmine heather holly iris violet crystal chance rich frank ernest earnest drew sue pat gene ray dean chase "
                        "van jack nick rob bob don ken guy max miles pierce reading nice mobile bath orange".split())


def with_capitals(text: str, names) -> str:
    """`text` with these names, where they stand in small letters, written with a capital."""
    for name in names:
        low = name.lower()
        if len(low) > 1 and low not in _ALSO_WORDS and low in text:
            text = re.sub(rf"(?<![\w@/\\.#-]){re.escape(low)}(?![\w@/\\-])(?!\.\w)", lambda m: m.group(0).title(), text)
    return text
