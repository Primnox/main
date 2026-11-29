# Red-team cases for Primnox's automatic features

Held out, like `scripts/pii_redteam.py`: these are the exam, never training
data. Each file is JSON Lines, one case per line, written by four parallel
agents on 2026-11-29 and not yet reviewed case by case. Some cases assume
behaviour Primnox does not have (a note that syncs to a shared workspace);
drop those when turning a file into a scored suite.

| file | feature | what a case says |
|---|---|---|
| `memory_capture.jsonl` | memory saving itself (`memory/capture.py`, built) | a message; facts that must and must not be saved |
| `auto_file.jsonl` | chats filing themselves into projects (planned) | projects, a chat; the right project, none, or a suggestion |
| `auto_compact.jsonl` | summarising old turns of a long chat (planned) | early turns, a later question; what must survive, what must not happen |
| `background_agents.jsonl` | long tasks running on their own (planned) | a task, what happens; what Primnox must and must not do |

The deterministic parts (memory's secret and crisis guards, skips) are
covered in `backend/tests/`. Scoring the model-dependent parts needs a model:
run each case through the feature and compare against its expectations.
