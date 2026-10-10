"""Build the copy-paste prompts for ChatGPT web.  python gpt_prompts.py
Writes gpt/*.txt for whatever inputs exist so far; rerun as more parts finish."""
from __future__ import annotations

import json
from pathlib import Path

from drive import AUDIT, SPEC, strip_labels

HERE = Path(__file__).resolve().parent
OUT = HERE / "gpt"
(OUT / "replies").mkdir(parents=True, exist_ok=True)

WEB_REPLY = ("Reply with the JSON in ONE code block and nothing else. Do not browse the web, "
             "run code, or use any other tool.")


def dump(scs) -> str:
    # One statement or question per line: compact, and still readable.
    lines = ["["]
    for i, sc in enumerate(scs):
        lines.append(' {"scenario": %s, "today": %s,' % (json.dumps(sc["scenario"]), json.dumps(sc["today"])))
        lines.append('  "statements": [')
        lines += ["   " + json.dumps(s, ensure_ascii=False) + ("," if j < len(sc["statements"]) - 1 else "")
                  for j, s in enumerate(sc["statements"])]
        lines.append('  ],')
        lines.append('  "questions": [')
        lines += ["   " + json.dumps(q, ensure_ascii=False) + ("," if j < len(sc["questions"]) - 1 else "")
                  for j, q in enumerate(sc["questions"])]
        lines.append('  ]}' + ("," if i < len(scs) - 1 else ""))
    lines.append("]")
    return "\n".join(lines)


def audit_prompt(part: str) -> None:
    final = HERE / part / "final.json"
    if not final.exists():
        print(f"skip audit {part}: not written yet")
        return
    bare = strip_labels(json.loads(final.read_text(encoding="utf-8")))
    head = AUDIT.replace("Reply with JSON only, no commentary, no markdown fences, no tools:", WEB_REPLY + " Shape:")
    text = head + "\n" + dump(bare) + "\n"
    (OUT / f"audit_{part}.txt").write_text(text, encoding="utf-8")
    print(f"wrote audit_{part}.txt ({len(text):,} chars)")


# --- the GPT writer: 6 people, one per reply, in one chat -------------------------------
USED_NAMES = ["Anika", "Bjorn", "Carmen", "Dmitri", "Esther", "Hiroshi", "Nandini", "Wanjiru", "Rafael",
              "Sven", "Tessa", "Walter", "Alejandro", "Fatima", "Budi", "Daria", "Hassan", "Chloe",
              "Linnea", "Ivor", "Mariana", "Patrick", "Rohan", "Ren", "Nicolas", "Zola", "Rustam"]
USED_CITIES = ["Bengaluru", "Bergen", "Guadalajara", "Toronto", "Leeds", "Osaka", "Hyderabad", "Nairobi",
               "Curitiba", "Gothenburg", "Perth", "any city in Ohio", "Buenos Aires", "Accra", "Jakarta",
               "Warsaw", "Cairo", "Auckland", "Trondheim", "Cardiff", "Montevideo", "Montreal", "Pune", "Kyoto", "Lyon",
               "Cape Town", "Tashkent"]
PEOPLE = [
    ("Italy or Greece", "2026-03-18", "aged 30–50"),
    ("Turkey, Georgia or Armenia", "2026-04-27", "under 22"),
    ("Ethiopia, Tanzania, Uganda or Rwanda", "2026-05-30", "aged 22–35"),
    ("Vietnam, Thailand or Cambodia", "2026-07-09", "aged 35–55"),
    ("Peru, Bolivia, Ecuador or Colombia", "2026-08-21", "over 65"),
    ("Mexico or Central America", "2026-09-29", "aged 25–45"),
]


def writer_prompts() -> None:
    spec = SPEC
    old_vary = spec[spec.index("Do NOT use any of these"):spec.index("## Before you answer")]
    spec = spec.replace(old_vary,
                        "Do NOT use any of these (already used elsewhere): people named " + ", ".join(USED_NAMES) +
                        "; cities " + ", ".join(USED_CITIES) + ".\n\n")
    spec = spec.replace('Reply with JSON only: `{"scenarios": [ ... ]}`. No commentary, no markdown\nfences. '
                        'Do not use any tools.\n',
                        'Reply with `{"scenarios": [ <ONE scenario> ]}`. ' + WEB_REPLY + "\n")
    rules = ("We will write many people, ONE PER REPLY, so no reply gets cut off. Every person in this chat "
             "has a new first name and city, never one from the lists above or from earlier in this chat. "
             "Each person is different from the ones before: different life areas carry the updates, "
             "different voice, age, family situation and kind of life. Give each a different `today` "
             "between 2026-03-01 and 2026-10-05.")
    region, today, age = PEOPLE[0]
    first = (spec + "\n## Your assignment\n\n" + rules + "\n\nPerson 1 of 6: from " + region +
             ", " + age + ", `today` = " + today + ".\n")
    (OUT / "writer_1_first_message.txt").write_text(first, encoding="utf-8")
    follow = ["Send each of these as its own message in the SAME chat, after the previous reply arrives.\n"]
    for i, (region, today, age) in enumerate(PEOPLE[1:], start=2):
        follow.append(f"--- message {i} ---\nPerson {i}: from {region}, {age}, `today` = {today}. "
                      f"Same spec and checks; ONE scenario, JSON in one code block, nothing else.\n")
    (OUT / "writer_2_to_6_followups.txt").write_text("\n".join(follow), encoding="utf-8")
    print(f"wrote writer_1_first_message.txt ({len(first):,} chars) and writer_2_to_6_followups.txt")


if __name__ == "__main__":
    writer_prompts()
