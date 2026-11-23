"""The model's side of the relay: take the next request, answer it.

    python -m scripts.relay.brain --dir Q next          # waits, then prints one request
    python -m scripts.relay.brain --dir Q reply <id>    # the reply text comes on stdin

`next` prints only what the reader has not already seen. A turn with tool
calls sends the same conversation back again and again, one message longer
each time, so printing every request in full would bury the new part — and
the system prompt, ~5,000 tokens, under a pile of copies of itself. It prints
the system prompt the first time a version appears, and for the messages,
the part after the longest prefix an earlier request already showed.

`next` also returns on its own after --wait seconds with IDLE, and with STOP
once a file named STOP exists in the queue, so the reader can loop on it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

STATE = ".brain_state.json"


def _digest(message: dict) -> str:
    return hashlib.sha256(json.dumps(message, sort_keys=True).encode()).hexdigest()[:16]


def _load_state(queue: Path) -> dict:
    try:
        return json.loads((queue / STATE).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"systems_shown": [], "shown": {}}


def _save_state(queue: Path, state: dict) -> None:
    (queue / STATE).write_text(json.dumps(state), encoding="utf-8")


def _system_delta(queue: Path, previous: str, system: str) -> str | None:
    """The changed lines against the last system prompt shown, or None when
    they differ so much that reading it whole is clearer. With the tool
    shortlist on, the prompt changes every request — but only in its tool
    list and a dated line or two, not in its ~4,000 tokens of instructions."""
    import difflib
    try:
        before = (queue / f"system_{previous}.txt").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    lines = [ln for ln in difflib.unified_diff(before, system.splitlines(), lineterm="", n=0)
             if not ln.startswith(("---", "+++", "@@"))]
    delta = "\n".join(lines)
    return delta if len(delta) < 0.5 * len(system) else None


def _pending(queue: Path) -> list[Path]:
    return sorted(queue.glob("req_*.json"))


def next_request(queue: Path, wait_s: float) -> int:
    deadline = time.time() + wait_s
    while True:
        if (queue / "STOP").exists():
            print("STOP — the run is over. Stop looping.")
            return 0
        pending = [p for p in _pending(queue)
                   if not (queue / f"res_{p.stem[4:]}.txt").exists()]
        if pending:
            break
        if time.time() >= deadline:
            print("IDLE — nothing yet. Run `next` again.")
            return 0
        time.sleep(0.5)

    record = json.loads(pending[0].read_text(encoding="utf-8"))
    state = _load_state(queue)
    out: list[str] = [f"REQUEST {record['id']}"]

    digest = record.get("system_hash")
    if digest and digest not in state["systems_shown"]:
        system = (queue / f"system_{digest}.txt").read_text(encoding="utf-8")
        previous = state.get("last_system")
        delta = _system_delta(queue, previous, system) if previous else None
        if delta is not None:
            out += [f"=== SYSTEM PROMPT {digest}: the same as {previous} except these lines "
                    f"(- removed, + added) ===", delta, "=== END CHANGES ==="]
        else:
            out += [f"=== SYSTEM PROMPT {digest} (new — read it; it defines how you answer and the tool syntax) ===",
                    system, "=== END SYSTEM PROMPT ==="]
        state["systems_shown"].append(digest)
    elif digest:
        out.append(f"(system prompt {digest}: the same one you already read)")
    if digest:
        state["last_system"] = digest

    hashes = [_digest(m) for m in record["messages"]]
    best_id, best_len = None, 0
    for shown_id, shown_hashes in state["shown"].items():
        n = 0
        for a, b in zip(hashes, shown_hashes):
            if a != b:
                break
            n += 1
        if n > best_len:
            best_id, best_len = shown_id, n
    # The newest message is always shown. A rerun sends the same opening
    # message as an earlier conversation; matched in full, nothing was shown,
    # and the brain answered an empty conversation ("Ready when you are.").
    best_len = max(0, min(best_len, len(hashes) - 1))
    if best_id and best_len:
        out.append(f"(messages 1-{best_len} are the same as in request {best_id}; "
                   f"only what follows is new)")
    out.append(f"=== CONVERSATION ({len(record['messages'])} messages) ===")
    for i, message in enumerate(record["messages"][best_len:], start=best_len + 1):
        out.append(f"--- [{i}] {message['role'].upper()} ---")
        out.append(message["content"])
    out.append("=== END ===")
    if record.get("format"):
        out.append("=== REQUIRED: reply with ONLY one JSON object matching this JSON schema — "
                   "no prose, no code fence ===")
        out.append(json.dumps(record["format"], separators=(",", ":")))
    out.append(f"Answer as the assistant's NEXT message, then run:\n"
               f"python -m scripts.relay.brain --dir {queue} reply {record['id']} <<'PRIMNOX_REPLY'\n"
               f"<your reply>\nPRIMNOX_REPLY")
    state["shown"][record["id"]] = hashes
    _save_state(queue, state)
    print("\n".join(out))
    return 0


def reply(queue: Path, request_id: str) -> int:
    if not (queue / f"req_{request_id}.json").exists():
        late = (queue / f"expired_{request_id}.json").exists()
        print(f"request {request_id} is {'expired — too slow, the turn already failed' if late else 'not pending'}")
        return 1
    text = sys.stdin.read().rstrip("\n")
    tmp = queue / f".res_{request_id}.txt"
    tmp.write_text(text, encoding="utf-8")
    tmp.rename(queue / f"res_{request_id}.txt")
    print(f"sent {len(text)} characters for {request_id}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scripts.relay.brain")
    ap.add_argument("--dir", required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("next")
    n.add_argument("--wait", type=float, default=420.0)
    r = sub.add_parser("reply")
    r.add_argument("request_id")
    args = ap.parse_args(argv)
    queue = Path(args.dir)
    if args.cmd == "next":
        return next_request(queue, args.wait)
    return reply(queue, args.request_id)


if __name__ == "__main__":
    raise SystemExit(main())
