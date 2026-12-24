"""Load a pack's conversations through the HTTP API.

    python sdl/api_inject.py --from ./sdl-out/office-500 --host http://localhost:4109

One conversation per chat thread, each message a real turn, so search and
retrieval can be tried from the outside. The pack's files are descriptions
without bytes, so there is nothing to upload: `inject.py` loads the rest.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from primnox2 import local_key  # noqa: E402


def _client(base_url: str) -> httpx.AsyncClient:
    """The installed app answers only who has its key; one started with run.py asks for none."""
    home = Path(os.getenv("PRIMNOX2_HOME") or Path.home() / "Documents" / "Primnox2")
    at = httpx.URL(base_url)
    ours = at.host in ("127.0.0.1", "localhost")
    return httpx.AsyncClient(headers=local_key.headers(local_key.read(home, at.port or 80)) if ours else {})


async def inject_conversations(base_url: str, chats: list[dict]) -> dict:
    async with _client(base_url) as client:
        stats = {"conversations": 0, "turns": 0, "errors": 0}

        # One conversation per chat thread
        threads = {}
        for chat in chats:
            thread = chat["thread"]
            if thread not in threads:
                threads[thread] = []
            threads[thread].append(chat)

        for thread_id, messages in sorted(threads.items()):
            try:
                resp = await client.post(
                    f"{base_url}/conversations",
                    json={"title": f"Thread {thread_id[-3:]}",
                          "incognito": False})
                if resp.status_code != 200:
                    stats["errors"] += 1
                    continue
                conv = resp.json()
                conv_id = conv["id"]
                stats["conversations"] += 1

                # Add each message as a turn
                for msg in sorted(messages, key=lambda m: m["month"]):
                    resp = await client.post(
                        f"{base_url}/conversations/{conv_id}/turns",
                        json={"text": msg["text"]})
                    if resp.status_code == 200:
                        stats["turns"] += 1
                    else:
                        stats["errors"] += 1
            except Exception as e:
                print(f"Error creating conversation from {thread_id}: {e}")
                stats["errors"] += 1

        return stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Load an SDL pack's chats through the API")
    ap.add_argument("--from", dest="source", required=True,
                    help="a directory generate.py wrote")
    ap.add_argument("--host", default="http://localhost:4109",
                    help="Primnox API URL")
    args = ap.parse_args(argv)

    source = Path(args.source) / "chats.jsonl"
    if not source.exists():
        raise SystemExit(f"{args.source} does not have chats.jsonl")
    chats = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]

    print(f"Loading {len(chats)} messages from {args.source} into {args.host}")
    stats = asyncio.run(inject_conversations(args.host, chats))
    print(f"  Conversations: {stats['conversations']}\n  Turns: {stats['turns']}\n  Errors: {stats['errors']}")
    return 1 if stats["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
