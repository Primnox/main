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
