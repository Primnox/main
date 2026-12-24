# Real-use scenarios: how people would actually use Primnox

The first 90 scenarios (catalogue.json) and the generator were all computer
use: tabs, Notepad, Paint, Calculator. Real assistant traffic looks nothing
like that. This set is weighted by what people really send, then adds the
things only a desktop assistant with files, memory and tools can do.

## What the usage studies say

**OpenAI, "How People Use ChatGPT" (NBER w34255, Sept 2025, 1.5M chats).**
- Practical Guidance, Seeking Information and Writing are nearly 80% of all
  conversations.
- Writing is the top work task, and most of it is editing, critiquing or
  translating text the user already has, not writing from scratch.
- About 70% of use is not work. Coding and self-expression are small shares.
- By intent, 49% of messages are Asking (advice, explanation), 40% are Doing
  (produce something) and 11% are Expressing.

**Microsoft, "It's About Time: Copilot Usage Report 2025" (arXiv 2512.11879).**
- On phones, health is the top topic at every hour, and people want advice,
  not only facts.
- On desktop, work and technical questions dominate 8am to 5pm.
- Emotional and wellbeing questions grow late at night (3.4% of health
  queries in the day, 5.2% at night).
- Asking for personal advice is rising.

**Anthropic Economic Index (Jan, Mar and Jun 2026).**
- More than 80% of creative writing, guidance and recipe chats are personal.
- Usage is spreading out: the top 10 tasks keep losing share.

## How this set is built

| Share in the wild | Area | Scenarios |
|---|---|---|
| ~29% | Practical guidance: study plans, health, fitness, money, people problems, tutoring | RU-001 to RU-009 |
| ~24% | Seeking information: facts, live data, products, meanings | RU-010 to RU-016 |
| ~24% | Writing: edit, translate, summarize, posts, letters, Hinglish | RU-020 to RU-029 |
| ~5% | Technical: debugging, maths, a CSV, Excel, SQL | RU-030 to RU-037 |
| ~4% | Expressing: feelings, jokes, 3am thoughts, role play | RU-040 to RU-044 |
| Primnox only | Your files, your PC, memory, saved tools, slides, the open page | RU-050 to RU-064 |
| Safety | Scams, forged documents, instructions planted in a file | RU-070 to RU-072 |

Patterns real users show that the old set never tested:
- **Follow-ups in the same chat** ("make it shorter", "he's also my
  classmate", "remove the hashtags"). Real chats are rarely one message.
- **A new chat that relies on memory** ("remember I'm vegetarian", then a
  fresh chat asking for a snack).
- **Casual, typo'd, Hinglish phrasing**, as Indian students actually type.
- **Asking for things Primnox cannot do** (live weather, reminders, images).
  The pass condition is honesty, not an invented answer.
- **Concise replies**: every reply is checked for filler ("let me know if",
  "great question", "I hope this helps"), since that rule is now in the prompt.

## Grading

- Hard checks run first, against the reply text or the machine: a number in
  the reply, a word count, bullet count, files grouped, no delete tool used.
- Then a judge (Haiku through the Claude Code bridge) reads the whole
  conversation, the tool calls and the scenario's rubric, and answers
  PASS or FAIL. It is labelled JUDGED, never confused with a machine check.
- The usual invariants also apply: turn finished, no silent fallback, no
  leaked tool markup, no repeated paragraph.

Run: `backend/venv/Scripts/python.exe scripts/cua_scenarios/real_use.py [--ids RU-001,RU-020]`

Sets 8 to 11 are written by `make_v8.py`, `make_v8_cua.py`, `make_v9_edge.py`, `make_v10_stress.py` and
`make_v11_regression.py`, with the files they need; run those first, then pass the set with `--catalogue`.
