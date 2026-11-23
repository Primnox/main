"""The person's side: start a chat with Primnox and say things to it.

    python -m scripts.relay.talk --base http://127.0.0.1:4119 new "Weekend plans"
    python -m scripts.relay.talk --base ... say <conversation_id> "hey, quick question"
    python -m scripts.relay.talk --base ... say <id> "run it" --choose "Allow for this turn"

Prints what a person would see in the app — the reply, the questions it
asked, the tools it used, the files it made — and nothing a person would
not. Uses the harness's client, so a turn is driven exactly as the harness
drives one.

Permission prompts are allowed for the turn unless --deny is passed: the
person asked for the work. A question from the assistant is answered with
the option whose label contains --choose, else the first, and the output
says which, so the next message can push back if the pick was wrong.
"""
from __future__ import annotations

import argparse
import os
import sys

from scripts.harness.client import Backend, first_option, run_turn
from scripts.harness.scenarios import created_files


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scripts.relay.talk")
    ap.add_argument("--base", default="http://127.0.0.1:4119")
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new")
    n.add_argument("title", nargs="?", default="New chat")
    n.add_argument("--incognito", action="store_true", help="nothing said in it reaches long-term memory")
    s = sub.add_parser("say")
    s.add_argument("conversation_id")
    s.add_argument("text")
    s.add_argument("--choose", default="", help="answer a question with the option containing this")
    s.add_argument("--deny", action="store_true", help="refuse any permission it asks for")
    args = ap.parse_args(argv)

    backend = Backend(args.base)
    if not backend.alive():
        print(f"Primnox is not answering at {args.base}")
        return 2
    if args.cmd == "new":
        body = {"title": args.title, **({"incognito": True} if args.incognito else {})}
        print(backend.call("POST", "/conversations", body)["id"])
        return 0

    asked: list[str] = []

    def on_question(q: dict) -> str:
        options = q.get("options") or []
        pick = next((o for o in options if args.choose and args.choose.lower() in (o.get("label") or "").lower()),
                    None) or (options[0] if options else None)
        labels = " | ".join(o.get("label", "") for o in options)
        asked.append(f"{q.get('question', '')}  [{labels}]  -> you picked: {pick.get('label') if pick else '(none)'}")
        return pick["id"] if pick else first_option(q)

    def on_permission(p: dict) -> str:
        asked.append(f"permission: {p.get('action', '')} — {p.get('detail', '')[:120]}  -> "
                     f"{'denied' if args.deny else 'allowed'}")
        return "deny" if args.deny else "allow_turn"

    os.environ.setdefault("PRIMNOX_HARNESS_TURN_TIMEOUT", "900")
    turn = run_turn(backend, args.conversation_id, args.text,
                    on_permission=on_permission, on_question=on_question)

    print(f"status: {turn.status} · {turn.seconds}s · {len(turn.reply.split())} words")
    if turn.error:
        print(f"error: {turn.error}")
    tools = [c.get("name", "") for c in turn.tool_calls]
    if tools:
        print(f"tools used: {', '.join(tools)}")
    # Three events each report the same file (snapshot, completed, tool result).
    files = list(dict.fromkeys(created_files(turn)))
    if files:
        print(f"files made: {', '.join(os.path.basename(f) for f in files)}")
    for line in asked:
        print(f"asked you: {line}")
    print("--- reply ---")
    print(turn.reply or "(no reply text)")
    return 0 if turn.status == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
