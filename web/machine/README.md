# Where web chats' files are made

On AWS Lambda for whoever chose that (`lambda/`), and in the person's own browser for everybody else and whenever Lambda can't
(`frontend/src/web/python`). The same script runs in both.

## On Lambda

The owner's wish of 2027-01-01. One function in Hyderabad, asked by the browser itself with a slip that Primnox's server signs for that person and
that script (`web/server/src/machine.ts`), so nothing of a chat passes the server.

| File | What it is |
|---|---|
| `lambda/handler.py` | What runs there |
| `lambda/build.sh`, `requirements.txt`, `fonts.py` | Puts it together: 232 MB of the 250 that Lambda takes |
| `lambda/stack.yaml`, `deploy.sh` | All there is on AWS, and how it gets there |
| `lambda/test_handler.py` | What a stranger's script can do in there |

**What keeps a script in.** Lambda's tenant isolation: each chat has a machine of its own, and it never serves another, not
even one of the same person. Its network has no way out and looks up no
names. Its role may do nothing, not even write a log, and the script can't read its key. What a script leaves behind goes when it is done.

**What it costs**, by AWS's prices for Hyderabad in January 2027: $0.0000166667 a GB-second after the first 400,000 each month, and $0.00033 for a new
machine of 2 GB. So 0.03 to 0.08 US cents for a file. At most 60 files a person and 600 in all a day (`FILES_PERSON_DAY`, `FILES_ALL_DAY`): about $2.40 a
day if every one of them ran until it was stopped. Admin › Server can pause it.

**To switch it on:** `build.sh`, `deploy.sh`; in AWS's pages, IAM › Users › primnox-files-asker › Create access key; the four `FILES_…` settings on
Render; migration 0021. To switch it off, take the settings away.

**It ends with the account.** AWS closes an account on its Free plan when the plan ends (2027-02-24 for this one) unless it is upgraded, which can't be
undone. Files are then made in the browser again, by themselves.

## MicroVMs, for later


The files a chat in Primnox Web asks for are made by the person's own browser (`frontend/src/web/python`). This is the same on a small machine on
AWS Lambda MicroVMs, one for each chat and gone afterwards, for what a browser can't do: long work, more libraries, one day a Code session.
**Not connected.** The machine is built and its walls are tested, but AWS refused to start one on 2026-12-31 ("Account is not eligible for MicroVm
launch"). It had limited the account ten minutes before, over a sign-in it didn't know, and all of Lambda with it; whether the Free plan allows
MicroVMs is not known. `prompt.txt` is in use: the browser's part tells models the same.

| File | What it is |
|---|---|
| `runner.py` | What runs on the machine. A browser sends it a script and files over a WebSocket and gets back what the script made |
| `prompt.txt` | What a model is told, so that it writes such a script |
| `Dockerfile`, `requirements.txt` | What is on the machine. Fonts for Indian languages among it |
| `test_runner.py` | What a stranger's script can reach from in there: `python -m pytest web/machine`, as root on Linux |
| `build.sh` | Builds it on AWS, in Singapore, beside the server on Render |
| `try_live.py` | Starts one real machine, uses it as a browser would, and ends it |

**What keeps a script in.** It has no network at all, though these machines have the internet by default; it isn't root, sees no other program
and can't leave one running; it has two minutes. The machine has no AWS role and no key, so there is nothing to take.

**What it costs.** By AWS's prices of December 2026, about half a cent to a cent for a file that takes a minute, and a few cents a month for the
machine's image. Not measured yet.
