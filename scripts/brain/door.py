"""The builder's side of the door (door.yaml).

  python scripts/brain/door.py state
  python scripts/brain/door.py put <file> <name>          get <name> <file>          files [under]          drop <name>
  python scripts/brain/door.py train '<json>'             job <name> [lines]         stop <name>            more <machine>

The address and the pass come from PRIMNOX_BRAIN_DOOR and PRIMNOX_BRAIN_PASS, or from the file that PRIMNOX_BRAIN_KEYS
names ({"door": "https://...", "pass": "..."}), which is never in the repository."""
from __future__ import annotations

import json
import os
import shutil
import sys
import urllib.error
import urllib.request


class Closed(Exception):
    """The door refused, or didn't answer. The words are its own."""


def _keys() -> "tuple[str, str]":
    if path := os.getenv("PRIMNOX_BRAIN_KEYS"):
        with open(path, encoding="utf-8") as f:
            kept = json.load(f)
        return kept["door"], kept["pass"]
    try:
        return os.environ["PRIMNOX_BRAIN_DOOR"], os.environ["PRIMNOX_BRAIN_PASS"]
    except KeyError as e:
        raise Closed(f"{e.args[0]} isn't set. scripts/brain/README.md says where it comes from.") from None


def call(what: str, body: "dict | None" = None, timeout: float = 310) -> dict:
    address, given = _keys()
    req = urllib.request.Request(f"{address.rstrip('/')}/{what}", data=json.dumps(body or {}).encode(), method="POST",
                                 headers={"authorization": f"Bearer {given}", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        said = e.read().decode("utf-8", "replace")
        try:
            said = json.loads(said).get("error") or said
        except ValueError:
            pass
        raise Closed(f"{e.code}: {said[:600]}") from None
    except urllib.error.URLError as e:
        raise Closed(f"The door didn't answer: {e.reason}") from None


def put(path: str, name: str) -> None:
    with open(path, "rb") as f:
        req = urllib.request.Request(call("put", {"name": name})["url"], data=f, method="PUT",
                                     headers={"content-length": str(os.path.getsize(path)), "content-type": "application/octet-stream"})
        with urllib.request.urlopen(req, timeout=3600):
            pass


def get(name: str, path: str) -> None:
    with urllib.request.urlopen(call("get", {"name": name})["url"], timeout=3600) as r, open(path, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)


def main(argv: "list[str]") -> None:
    what, rest = (argv or ["state"])[0], argv[1:]
    if what == "put":
        return put(*rest)
    if what == "get":
        return get(*rest)
    body = {"train": lambda: json.loads(rest[0]), "files": lambda: {"under": rest[0] if rest else ""}, "more": lambda: {"machine": rest[0]},
            "job": lambda: {"name": rest[0], "lines": int(rest[1]) if len(rest) > 1 else 40},
            "stop": lambda: {"name": rest[0]}, "drop": lambda: {"name": rest[0]}}.get(what, dict)()
    out = call(what, body)
    log = out.pop("log", None)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    if log:
        print("\n".join(log))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Closed as e:
        sys.exit(str(e))
