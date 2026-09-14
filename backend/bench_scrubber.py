#!/usr/bin/env python3
"""Privacy Mirror benchmark, against the real DeBERTa model.

The unit tests in tests/test_privacy_mirror.py fake the model so they run in
milliseconds. This measures what the fakes stand in for. Three sections:

  LEAKS BY SHAPE   one name placed in 13 sentence shapes x 30 names — single
                   mentions in every position, and the repetition shapes the
                   model goes blind to (see _SENTENCE_END_RE in mirror.py).
                   A leak is an occurrence no span covers.
  V1 CORPUS        V1's original mixed-PII corpus: leaks, over-redactions and
                   rehydration round-trips.
  CLEAN TEXT       prose and technical text with no PII in it. Every span
                   found there is over-redaction the cloud model has to
                   reason around. Also the timing figure that matters: this is
                   what a history re-scrub costs.

Run:  venv/Scripts/python.exe bench_scrubber.py      (from backend/)
Exits 1 if any PII leaked in the V1 corpus.
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from primnox2.privacy import mirror  # noqa: E402

# Fictional throughout — a PII benchmark must never carry real PII itself.
FIRST_NAMES = ("Jake Sarah Tom Emily Priya Rahul Wei Fatima Carlos Olga Kenji Amara "
               "Liam Chloe Arjun Mei Omar Hannah Diego Zoe Aisha Mateo Ingrid Kwame "
               "Yuki Noah Leila Sven Ananya Dmitri").split()
LAST_NAMES = "Chen Patel Novak Okafor Silva Muller Tanaka Haddad".split()

# {N} a name, {n} the same name lowercased, {M} a different name, {L} a surname.
SHAPES = {
    "single_start":      "{N} called me.",
    "single_after":      "I got home late. {N} called me.",
    "single_mid":        "I spoke to {N} yesterday.",
    "single_lower":      "{n} called me.",
    "rep2_sentences":    "{N} called me. Later {N} emailed.",
    "rep3_sentences":    "{N} called me. Later {N} emailed. Also {N} texted.",
    "rep3_casemix":      "{N} called me. Later {N} emailed. Also {n} texted.",
    "rep_same_sentence": "I told {N} that {N} was right.",
    "rep_lines":         "{N}: running late\n{N}: be there in 10",
    "two_names":         "{N} called me. Later {M} emailed.",
    "paragraph":         ("Can you help me write a message to {N}? {N} has been upset since "
                          "the meeting, and I think {N} feels ignored. {N} usually replies fast."),
    "chat_log":          "{N} said the deploy failed.\nI asked {N} to check the logs.\n{N} found a typo.",
    "fullname_rep":      "{N} {L} joined last week. {N} is great.",
}

# (text, [must be redacted], [must survive])
V1_CORPUS: list[tuple[str, list[str], list[str]]] = [
    ("My name is Marcus Vetrov and my email is marcus.vetrov@example.net",
     ["Marcus", "Vetrov", "marcus.vetrov@example.net"], ["email"]),
    ("Contact me at +91 98765 43210 or on john.doe@example.co.uk",
     ["+91 98765 43210", "john.doe@example.co.uk"], ["Contact"]),
    ("Ship it to 221B Baker Street, London, NW1 6XE",
     ["221B", "Baker Street", "London", "NW1 6XE"], ["Ship it to"]),
    ("My SSN is 123-45-6789 and my DOB is 12/03/1998",
     ["123-45-6789", "12/03/1998"], ["SSN"]),
    ("Card 4111 1111 1111 1111 exp 04/27 cvv 921", ["4111 1111 1111 1111"], ["exp"]),
    ("Wire it to IBAN GB33BUKB20201555555555 please", ["GB33BUKB20201555555555"], ["Wire it to"]),
    ("export API_KEY=sk_live_51H8xQ2eZvKYlo2CabcdefghijklmnopQ",
     ["sk_live_51H8xQ2eZvKYlo2CabcdefghijklmnopQ"], ["export"]),
    ("ssh into 192.168.1.104 with password hunter2murmur99", ["192.168.1.104"], ["ssh into"]),
    ("The server at 10.0.0.53 keeps refusing connections", ["10.0.0.53"], ["refusing connections"]),
    ("Hey, I'm Sarah Chen from Acme Corp — can you draft a reply to "
     "mike@acme.io about the Q3 numbers?",
     ["Sarah", "Chen", "mike@acme.io"], ["draft a reply", "Q3 numbers"]),
    ("Book a meeting with Dr. Patel at St Mary's Hospital on Tuesday", ["Patel"], ["Book a meeting", "Tuesday"]),
    ("Explain the difference between a mutex and a semaphore", [], ["mutex", "semaphore", "difference"]),
    ("Write a python function that reverses a linked list", [], ["python", "linked list", "reverses"]),
    ("What is the time complexity of quicksort in the worst case?", [], ["quicksort", "time complexity"]),
    ("Summarise the main arguments for and against rent control", [], ["rent control", "arguments"]),
    ("Fix this error: TypeError cannot read property map of undefined", [], ["TypeError", "undefined"]),
]

CLEAN_SNIPPETS = [
    "what's the capital of australia",
    "what's the risk rating on the zircon falcon project again?",
    "the window doubles: 1→2→4→8→16 each round-trip. Then it grows linearly. Loss halves it.",
    'NAVY = HexColor("#1F2A44")\nleftMargin=0.9 * inch\ntopMargin=0.85 * inch',
    "I will review it. Will it pass? It may. May is busy. Mark the ticket done. Hope it works.",
    "Grace periods apply. The grace period is 30 days. Bill the customer. The bill is due.",
    "exit code 137. The pod was OOM killed. Scale replicas to 12. Exit code 137 again.",
]
# Real technical prose from this repository, split into paragraphs.
CLEAN_DOCS = [".claude/rules/core/TIMEZONE.md", ".claude/rules/database/TRANSACTIONS.md",
              ".claude/rules/backend-micronaut/BATCH_PROCESSING.md"]


def _clean_corpus() -> list[str]:
    root = Path(__file__).resolve().parents[1]
    blocks = list(CLEAN_SNIPPETS)
    for rel in CLEAN_DOCS:
        path = root / rel
        if path.exists():
            text = path.read_text(encoding="utf-8")
            blocks += [b for b in re.split(r"\n\s*\n", text) if len(b) > 200][:25]
    return blocks


def _fill(shape: str, i: int) -> tuple[str, list[tuple[int, int]]]:
    name = FIRST_NAMES[i]
    values = {"{N}": name, "{n}": name.lower(),
              "{M}": FIRST_NAMES[(i + 7) % len(FIRST_NAMES)],
              "{L}": LAST_NAMES[i % len(LAST_NAMES)]}
    text, occurrences = "", []
    for part in re.split(r"(\{[NnML]\})", shape):
        value = values.get(part)
        if value is None:
            text += part
        else:
            occurrences.append((len(text), len(text) + len(value)))
            text += value
    return text, occurrences


def bench_shapes() -> None:
    print(f"\nLEAKS BY SHAPE ({len(FIRST_NAMES)} names each)")
    all_leaked = all_total = 0
    started = time.perf_counter()
    for shape_name, shape in SHAPES.items():
        leaked = total = 0
        for i in range(len(FIRST_NAMES)):
            text, occurrences = _fill(shape, i)
            spans = mirror._detect_spans(text)
            for a, b in occurrences:
                total += 1
                if not any(sp["start"] <= a and b <= sp["end"] for sp in spans):
                    leaked += 1
        all_leaked += leaked
        all_total += total
        print(f"  {shape_name:<20}{leaked:>4}/{total:<4}{leaked / total:6.1%}")
    print(f"  {'ALL':<20}{all_leaked:>4}/{all_total:<4}{all_leaked / all_total:6.1%}"
          f"   ({time.perf_counter() - started:.1f}s)")


def bench_v1_corpus() -> int:
    total = caught = 0
    leaks, over, roundtrip = [], [], []
    for text, must_redact, must_survive in V1_CORPUS:
        session = mirror.ScrubSession()
        scrubbed = session.scrub(text)
        for item in must_redact:
            total += 1
            if item.lower() in scrubbed.lower():
                leaks.append((item, scrubbed))
            else:
                caught += 1
        over += [(item, scrubbed) for item in must_survive if item.lower() not in scrubbed.lower()]
        if session.rehydrate(scrubbed) != text:
            roundtrip.append(text)
    print(f"\nV1 CORPUS  pii={total}  leaked={len(leaks)}  over-redacted={len(over)}  "
          f"rehydration failures={len(roundtrip)}/{len(V1_CORPUS)}")
    for item, out in leaks:
        print(f"  LEAK {item!r} -> {out[:95]}")
    for item, out in over:
        print(f"  OVER {item!r} -> {out[:95]}")
    for text in roundtrip:
        print(f"  ROUNDTRIP {text[:80]}")
    return len(leaks)


def bench_clean() -> None:
    corpus = _clean_corpus()
    started = time.perf_counter()
    found = [(sp["text"], sp["label"]) for block in corpus for sp in mirror._detect_spans(block)]
    elapsed = time.perf_counter() - started
    print(f"\nCLEAN TEXT  blocks={len(corpus)}  chars={sum(map(len, corpus))}  "
          f"spans={len(found)}  time={elapsed:.1f}s")
    for text, label in found:
        print(f"  {label:<14}{text!r}")


def main() -> int:
    print("Loading PII model…", flush=True)
    mirror.start_model_loading()
    if not mirror.ensure_model_ready(timeout=300.0):
        print(f"model_status={mirror.model_status()} — refusing to report regex-only numbers "
              "as model numbers.")
        return 2
    bench_shapes()
    leaked = bench_v1_corpus()
    bench_clean()
    return 1 if leaked else 0


if __name__ == "__main__":
    sys.exit(main())
