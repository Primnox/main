"""Who sends what to whom, in order: a handshake, a request and its reply.

The actors are fixed columns and each message is one step down the page. As
with the diagram engine, what is sent comes from the model; the engine keeps
every message between two actors that exist and fixes the order, which is
what a prediction ("who sends next?") is checked against.
"""
from __future__ import annotations

from .base import Engine, EngineError, Step

MAX_ACTORS = 4
MAX_NAME = 16
MAX_MESSAGE = 28


class SequenceEngine(Engine):
    name = "sequence"
    ops = frozenset({"send"})

    def initial(self, actors: list | None = None) -> dict | EngineError:
        if not isinstance(actors, list) or len(actors) < 2:
            return EngineError("A sequence needs at least two actors, like "
                               "{\"actors\": [\"Client\", \"Server\"]}.")
        names = [" ".join(str(a).split()) for a in actors]
        if len(names) > MAX_ACTORS:
            return EngineError(f"Use at most {MAX_ACTORS} actors; a page wider than that can't be read.")
        long = [n for n in names if not n or len(n) > MAX_NAME]
        if long:
            return EngineError(f"Actor names are 1 to {MAX_NAME} characters; {long[0]!r} isn't.")
        repeated = sorted({n for n in names if names.count(n) > 1})
        if repeated:
            return EngineError(f"Actor names must be unique; {', '.join(repeated)} appears twice.")
        return {"actors": names, "messages": []}

    def op_send(self, state: dict, message, **ends) -> list[Step] | EngineError:
        src, dst = ends.get("from"), ends.get("to")
        unknown = sorted(set(ends) - {"from", "to"})
        if unknown:
            return EngineError(f"send takes from, to and message; got {', '.join(unknown)}.", "send")
        actors = state["actors"]
        for end, value in (("from", src), ("to", dst)):
            if value not in actors:
                return EngineError(f"send's {end} must be one of the actors ({', '.join(actors)}); "
                                   f"got {value!r}.", "send")
        if src == dst:
            return EngineError(f"A message goes from one actor to another; both ends are {src}.", "send")
        message = " ".join(str(message or "").split())
        if not message:
            return EngineError("Each send needs a message, the words written on the arrow.", "send")
        if len(message) > MAX_MESSAGE:
            return EngineError(f"The message is {len(message)} characters; keep it to {MAX_MESSAGE} "
                               f"or fewer, like \"SYN-ACK\" or \"GET /index.html\".", "send")
        k = len(state["messages"])
        nxt = {**state, "messages": state["messages"] + [{"from": src, "to": dst, "message": message}]}
        return [Step(nxt, "send", f"{src} sends {message} to {dst}.",
                     (f"s:{src}", f"s:{dst}", f"m{k}:a", f"m{k}:b"),
                     {"from": src, "to": dst, "message": message, "index": k})]
