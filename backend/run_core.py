"""Entry point pinned to Primnox Core, the built-in engine (primnox2/engine/).

Same runtime as run.py, but every reply comes from the hand-written engine: no
model weights, no API key, no network. Memory lives in the data directory as
primnox_core_memory.json.
"""
import os

os.environ["PRIMNOX_PROVIDER"] = "core"

import uvicorn

if __name__ == "__main__":
    uvicorn.run("primnox2.app:app", host="127.0.0.1", port=4109, reload=False, log_level="info")
