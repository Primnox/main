# Primnox's own brain

A small open model, trained for the jobs Primnox gives a model, that runs on a normal PC without the internet. The people
in its lessons are made up. No chat, memory or file of a real person is ever part of them.

## The door

The training runs in an AWS account, on its free credit. Nobody hands over a key for that. `open_door.sh`, run once in
AWS CloudShell by the owner of the account, sets up what `door.yaml` describes:

| | |
|---|---|
| a private folder (S3) | lessons in, results out |
| a role for the training machine | that folder, the ready-made images, its own log |
| the door (a Lambda with an address) | put a file, take one out, start and stop a machine from a short list, read its log, ask one of a few open models, see what is left of the credit |

- The door opens only to a pass. The account keeps just the SHA-256 of it.
- Before anything that costs, it adds up what was spent and what running machines may still cost. It refuses what would
  go over the limit (the credit at the start, less ten dollars) or into the last five dollars: a free account is closed
  when its credit is gone, with everything in it. Take results home after each round.
- The machine types and the twelve hours at most are in the account's policy too, so they hold if the door's code is wrong.
- `bash open_door.sh close` takes all of it away, the folder included. So does deleting the stack `primnox-brain`.

Opening it again with a new fingerprint changes the pass.

```bash
python -c "import secrets,hashlib; k=secrets.token_urlsafe(32); print(k, hashlib.sha256(k.encode()).hexdigest())"   # pass, fingerprint
export PRIMNOX_BRAIN_DOOR=https://...  PRIMNOX_BRAIN_PASS=...
python scripts/brain/door.py state
```

`backend/tests/test_brain_door.py` tries the door's code against a made-up account.

## The exam

`exam.py` puts a model through two subjects, in Primnox's own code:

- **reads**: a chat is read for memory. 138 chats written by hand for the two rounds of memory edge cases of December 2026
  (`exam/reads.json`), with two marks: what the model wrote down by itself, and what a person ends up with after the app's
  checks.
- **moves**: what it does first with a message: saves it, looks it up, works it out, or just answers. 79 messages
  (`exam/moves.json`), asked with the short instructions a window of 8k gets and with the full ones.

No chat, name or turn of phrase of the exam stands in the lessons (`backend/tests/test_brain_lessons.py`, `test_brain_moves.py`).

```bash
python scripts/brain/exam.py --url http://127.0.0.1:11434 --model gemma4:e2b --out scores.json
```

| model, 2026-12-24 | reads, in the app | reads, alone | moves, short | moves, full |
|---|---|---|---|---|
| Gemma 4 E2B, 4 bits | 34 of 46 (every third chat) | 27 of 40 | 56 of 79 | 43 of 79 |
| DeepSeek V4.1 Flash | 88 of 90 (the first 90 chats) | | | |

Before the app understood its way of writing a call, Gemma's 56 were 46.

## The lessons

`lessons/` holds scenes: one thing that can happen in a life, or only seems to, with the many ways people say it and what is
to be written down then. `make.py` turns them into made-up lives: names, days, typos, other talk around it, a day said wrong
first and put right. The right answer is worked out with it, so it is known, and it is held against the app's own checks as
well. That found 257 right lines in 5,950 lives that Primnox itself refused.

```bash
python scripts/brain/lessons/make.py --lives 9000 --out reads.jsonl
python scripts/brain/lessons/make_moves.py --chats 4500 --out moves.jsonl
```

`moves.py` has the first moves of a chat, `asking.py` builds the question for them as the app sends it, and sums are worked
out by running the code the answer calls for.

## The training

`train/run.sh` is what the machine does: the exam as the model comes, the lessons (`train/train.py`, a small set of added
weights on the language layers), the exam again, and one 4-bit file that runs on a normal PC (`train/to_file.sh`).
Before it learns, the model answers some 1,800 everyday questions in nine languages (`lessons/replay.py`, from OpenAssistant
Conversations 2, Apache 2.0), and its own answers go in beside our lessons: a model that sees nothing but these for hours
unlearns the rest.

`train.py --tiny` tries the code on any PC with next to no weights, and `TRY=1` the whole of `run.sh`. `train/send.sh` packs
it all and starts a machine through the door:

```bash
python scripts/brain/lessons/replay.py --fetch questions.json
LESSONS="reads.jsonl moves.jsonl questions.json" bash scripts/brain/train/send.sh round1 ml.g6.xlarge 6 BASE=google/gemma-4-E2B-it ROUNDS=1.5
python scripts/brain/door.py job primnox-round1
```
