# The machine that makes files

The files a chat in Primnox Web asks for are made by the person's own browser (`frontend/src/web/python`). This is the same on a small machine on
AWS Lambda MicroVMs, one for each chat and gone afterwards, for what a browser can't do: long work, more libraries, one day a Code session.
**Not connected.** The machine is built and its walls are tested, but AWS refused to start one on 2026-12-31 ("Account is not eligible for MicroVm
launch"): the account is on AWS's Free plan. `prompt.txt` is in use: the browser's part tells models the same.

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
