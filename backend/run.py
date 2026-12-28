"""Entry point. Loopback-only, like V1 — nothing about V2 changes that.

4109 unless PRIMNOX2_PORT says otherwise: a second checkout's backend beside
the installed app, which then needs VITE_PRIMNOX_API pointed at it."""
import os

import uvicorn

if __name__ == "__main__":
    # Quitting waits this long for requests in progress. Without an end to it a question of Claude Code's that nobody had
    # answered (coding/shared_memory.py) kept Primnox from closing at all.
    uvicorn.run("primnox2.app:app", timeout_graceful_shutdown=3, host="127.0.0.1", port=int(os.getenv("PRIMNOX2_PORT") or 4109),
                reload=False, log_level="info")
