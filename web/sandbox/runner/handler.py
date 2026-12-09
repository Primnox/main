"""Lambda entry for the runner. Invoked only by the gate, never from the web.

Logs carry status, duration and byte counts — never code, output or files.
"""

from __future__ import annotations

import json
import time

from runner_core import JobError, run_job


def lambda_handler(event, _context):
    started = time.monotonic()
    try:
        result = run_job(event.get("code", ""), event.get("files") or [])
        print(
            json.dumps(
                {
                    "msg": "job done",
                    "ok": result["ok"],
                    "timed_out": result["timed_out"],
                    "files": len(result["files"]),
                    "out_bytes": sum(f["bytes"] for f in result["files"]),
                    "ms": int((time.monotonic() - started) * 1000),
                }
            )
        )
        return {"status": 200, "body": result}
    except JobError as exc:
        print(json.dumps({"msg": "job refused", "code": exc.code}))
        status = 413 if exc.code == "output_too_large" else 400
        return {"status": status, "body": {"error": {"code": exc.code, "message": exc.message}}}
