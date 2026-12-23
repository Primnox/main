"""Web lookups of one reply, started together.

Several reads in one reply already run in one step (kernel/scheduler.py `_batch`), but one after another: five
pages at two seconds each kept the person waiting ten, nearly all of it spent waiting for other computers. The ones
after the first are started here at the same moment, and `runtime.execute` picks up each answer when its turn comes.
So the order on screen, the checks and what the model is sent are all as before.

Only what would run without a question anyway, and only outside Code sessions: a project's rules and hooks there have
the last word on each call, and they are asked when the call's turn comes (coding/hooks.py)."""
from __future__ import annotations

import contextvars
import json
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import nullcontext

from ..storage import db
from .registry import ToolContext, get

# What mostly waits for the network. Reading the person's own files takes milliseconds: nothing to win there.
TOGETHER = frozenset({"web_search", "fetch_url"})

AT_ONCE = 4
# Of those, searches: engines answer a burst with a block (integrations/web.py `_search_results`).
_searches = threading.Semaphore(2)


def _key(name: str, arguments: dict) -> str:
    return name + ":" + json.dumps(arguments, sort_keys=True, default=str)


class Ahead:
    def __init__(self) -> None:
        self._started: dict[str, Future] = {}
        self._pool: ThreadPoolExecutor | None = None

    def start(self, name: str, arguments: dict, run) -> None:
        key = _key(name, arguments)
        if key in self._started:
            return
        if self._pool is None:
            self._pool = ThreadPoolExecutor(max_workers=AT_ONCE, thread_name_prefix="primnox-web")
        self._started[key] = self._pool.submit(contextvars.copy_context().run, run)

    def take(self, name: str, arguments: dict) -> Future | None:
        """The answer on its way, if this call was started. Once: asked again, it is run again."""
        return self._started.pop(_key(name, arguments), None) if self._started else None

    def close(self) -> None:
        """What hasn't begun never does; what is on its way is left to finish, and its answer dropped."""
        for f in self._started.values():
            f.cancel()
        self._started.clear()
        if self._pool is not None:
            self._pool.shutdown(wait=False, cancel_futures=True)
            self._pool = None


def start(calls: list[dict], ctx: ToolContext) -> Ahead | None:
    """`calls`: the ones after the first, which runs on the turn's own thread at the same time."""
    from .runtime import _benchmark_refusal, needs_permission

    ahead: Ahead | None = None
    for call in calls:
        name, arguments = call["name"], call.get("arguments")
        if name not in TOGETHER or not isinstance(arguments, dict):
            continue
        spec = get(name)
        if (spec is None or needs_permission(spec) or spec.always_ask or spec.precheck or spec.persistent
                or spec.validate(arguments) or _benchmark_refusal(name, arguments, ctx)):
            continue                    # `execute` says why, in its turn

        def run(spec=spec, arguments=arguments) -> dict:
            try:
                with _searches if spec.name == "web_search" else nullcontext():
                    if ctx.should_cancel():     # stopped while this one waited for its turn
                        return {"status": "error", "summary": "Cancelled before the tool ran.", "output": ""}
                    return spec.handler(arguments, ctx)
            finally:
                # One connection per thread, and this thread ends with the step (storage/db.py).
                db.close_connection()

        ahead = ahead or Ahead()
        ahead.start(name, arguments, run)
    return ahead
