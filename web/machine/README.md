# The machine that makes files

For a chat in Primnox Web that asks for a file: a PDF, a Word, Excel or PowerPoint file, a chart. The browser runs no code a model wrote, so
a small machine on AWS Lambda MicroVMs does, one for each chat, and is gone afterwards. **Not connected to Primnox Web yet**: this is the
machine and how it is tried.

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
