"""Which optional downloads the person wants: the Privacy Mirror's model, and the two that search memory.

They are most of what Primnox downloads, so the installer asks (installer/) and Settings can change it. Kept as
a small file beside the models and not in the database: the installer writes it before there is a database, and
can't open an encrypted one.

Nobody asked yet is not a no: the ones for memory are then fetched, and the Mirror's as soon as the Mirror is switched on
(settings/service.py mirror_on). With it on, a message to a hosted model waits for its model.
Without the memory models, memory is searched by its words and the model is shown every tool.
"""
from __future__ import annotations

import json
import os
from pathlib import Path


def folder() -> Path:
    """Out of the data folder, which may be synced or backed up: these can always be fetched again."""
    if said := os.environ.get("PRIMNOX2_MODELS"):
        return Path(said)
    local = os.environ.get("LOCALAPPDATA")
    return (Path(local) if local else Path.home() / ".cache") / "Primnox2" / "models"


PARTS = ("mirror", "memory")


def _said() -> dict:
    try:
        said = json.loads((folder() / "choices.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return said if isinstance(said, dict) else {}


def declined(part: str) -> bool:
    return _said().get(part) == "no"


def asked_for(part: str) -> bool:
    return _said().get(part) == "yes"


def write(part: str, wanted: bool) -> None:
    said = {p: v for p, v in _said().items() if p in PARTS}
    at = folder() / "choices.json"
    at.parent.mkdir(parents=True, exist_ok=True)
    new = at.with_suffix(".part")
    new.write_text(json.dumps({**said, part: "yes" if wanted else "no"}) + "\n", encoding="utf-8")
    os.replace(new, at)


def choose(part: str, wanted: bool) -> None:
    """Get it now, in the background, or go without it."""
    write(part, wanted)
    if part == "mirror":
        from ..privacy import mirror
        mirror.chosen(wanted)
    else:
        from ..memory import embeddings
        from ..tools import retrieval
        retrieval.chosen(wanted)
        embeddings.chosen(wanted)


def state() -> dict:
    """Each part: ready, loading (and how far), failed, declined or not_started."""
    from ..privacy import mirror
    from ..tools import retrieval
    from . import hub
    memory = ("declined" if declined("memory") else "ready" if retrieval.ready() else "loading" if retrieval._loading
              else "failed" if retrieval._failed else "not_started")
    return {"mirror": {"status": mirror.model_status(), "came": mirror._model_came, "bytes": hub.MIRROR_BYTES},
            "memory": {"status": memory, "came": 0, "bytes": hub.MEMORY_BYTES}}
