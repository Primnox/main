"""Entry point. Loopback-only, like V1 — nothing about V2 changes that.

4109 unless PRIMNOX2_PORT says otherwise: a second checkout's backend beside
the installed app, which then needs VITE_PRIMNOX_API pointed at it."""
import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run("primnox2.app:app", host="127.0.0.1", port=int(os.getenv("PRIMNOX2_PORT") or 4109),
                reload=False, log_level="info")
