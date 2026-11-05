"""Long-term memory — a structured, JSON-backed store of what the engine
knows about its user.

Not a vector database and not embeddings: facts are stored as
(relation, key, value) records, so "what do I like?" is a lookup, a
contradiction ("I don't like jazz anymore") is detected by rule, and every
memory can be shown, edited or forgotten exactly.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime, timedelta
from pathlib import Path

from .text import keyset, normalize, overlap

SCHEMA_VERSION = 1
_MAX_EPISODES = 300
_MAX_MOODS = 300
_MAX_FACTS = 2000

# A relation and the one it contradicts. Learning one removes the other for the
# same value — "I love jazz" after "I hate jazz" is a change of mind, not two
# facts that both stay true.
OPPOSITES = {"likes": "dislikes", "dislikes": "likes"}
PRIORITIES = ("urgent", "high", "normal", "low")


def _iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat()


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts)
    except ValueError:
        return None


def _empty() -> dict:
    return {"version": SCHEMA_VERSION, "profile": {}, "facts": [], "projects": {},
            "tasks": [], "episodes": [], "moods": [], "counters": {"turns": 0, "next_id": 1}}


class MemoryStore:
    """Everything the engine remembers. `path=None` keeps it in memory only."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else None
        self._lock = threading.RLock()
        self.data = _empty()
        if self.path and self.path.is_file():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and loaded.get("version") == SCHEMA_VERSION:
                    base = _empty()
                    base.update(loaded)
                    self.data = base
            except (OSError, json.JSONDecodeError):
                # A corrupt file is kept aside, never silently overwritten.
                self.path.replace(self.path.with_suffix(".corrupt.json"))

    # ── persistence ──────────────────────────────────────────────────────
    def save(self) -> None:
        if not self.path:
            return
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".mem-", dir=str(self.path.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(self.data, fh, ensure_ascii=False, indent=1)
                os.replace(tmp, self.path)
            except BaseException:
                if os.path.exists(tmp):
                    os.unlink(tmp)
                raise

    def _next_id(self, prefix: str) -> str:
        n = self.data["counters"]["next_id"]
        self.data["counters"]["next_id"] = n + 1
        return f"{prefix}{n}"

    # ── profile ──────────────────────────────────────────────────────────
    @property
    def profile(self) -> dict:
        return self.data["profile"]

    def set_profile(self, key: str, value: str) -> bool:
        """Returns True when this changed what was known."""
        with self._lock:
            old = self.profile.get(key)
            self.profile[key] = value
            return old != value

    @property
    def name(self) -> str | None:
        return self.profile.get("name")

    # ── facts ────────────────────────────────────────────────────────────
    def add_fact(self, relation: str, value: str, *, now: datetime, key: str = "",
                 text: str = "", explicit: bool = False) -> tuple[dict, bool]:
        """File a fact. Returns (fact, is_new). Repeats strengthen; opposites
        and changed attributes replace what they contradict."""
        value = value.strip()
        norm = normalize(value)
        with self._lock:
            facts = self.data["facts"]
            opposite = OPPOSITES.get(relation)
            if opposite:
                facts[:] = [f for f in facts
                            if not (f["relation"] == opposite and normalize(f["value"]) == norm)]
            for f in facts:
                same_attr = key and f["relation"] == relation and f.get("key") == key
                same_val = (f["relation"] == relation and f.get("key", "") == key
                            and normalize(f["value"]) == norm)
                if same_val or same_attr:
                    changed = normalize(f["value"]) != norm
                    f["value"] = value
                    f["mentions"] = f.get("mentions", 1) + (0 if changed else 1)
                    f["updated"] = _iso(now)
                    f["explicit"] = f.get("explicit", False) or explicit
                    if text:
                        f["text"] = text
                    return f, changed
            fact = {"id": self._next_id("f"), "relation": relation, "key": key, "value": value,
                    "text": text, "explicit": explicit, "mentions": 1,
                    "created": _iso(now), "updated": _iso(now)}
            facts.append(fact)
            if len(facts) > _MAX_FACTS:
                facts.sort(key=lambda f: (f.get("explicit", False), f.get("mentions", 1), f["updated"]))
                del facts[: len(facts) - _MAX_FACTS]
            return fact, True

    def facts(self, relation: str | None = None) -> list[dict]:
        rows = self.data["facts"]
        return [f for f in rows if relation is None or f["relation"] == relation]

    def values(self, relation: str) -> list[str]:
        rows = sorted(self.facts(relation), key=lambda f: (-f.get("mentions", 1), f["updated"]))
        return [f["value"] for f in rows]

    def attribute(self, key: str) -> str | None:
        for f in self.facts("attribute"):
            if f.get("key") == key:
                return f["value"]
        return None

    def search(self, query: str, limit: int = 8) -> list[dict]:
        """Facts ranked by word overlap with the query, then by how often and
        how recently they came up."""
        q = keyset(query)
        scored = []
        for f in self.data["facts"]:
            hay = keyset(" ".join((f["relation"], f.get("key", ""), f["value"], f.get("text", ""))))
            score = overlap(q, hay)
            if score > 0:
                scored.append((score + 0.02 * f.get("mentions", 1), f["updated"], f))
        scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
        return [f for _, _, f in scored[:limit]]

    def forget(self, query: str) -> list[dict]:
        """Remove facts matching the query. Returns what was removed."""
        q = keyset(query)
        norm = normalize(query)
        with self._lock:
            keep, gone = [], []
            for f in self.data["facts"]:
                hay = keyset(f["value"] + " " + f.get("key", ""))
                hit = (q and q <= keyset(f["value"] + " " + f.get("key", "") + " " + f["relation"])) \
                    or overlap(q, hay) >= 0.6 or (norm and norm in normalize(f["value"]))
                (gone if hit else keep).append(f)
            self.data["facts"] = keep
            if "name" in self.profile and normalize(self.profile["name"]) in norm.split():
                gone.append({"relation": "name", "value": self.profile.pop("name")})
            return gone

    # ── projects ─────────────────────────────────────────────────────────
    def touch_project(self, name: str, *, now: datetime, note: str = "",
                      next_step: str = "", status: str = "", description: str = "") -> dict:
        key = normalize(name)
        with self._lock:
            projects = self.data["projects"]
            match = self.find_project(name)
            if match:
                key = normalize(match["name"])
            p = projects.setdefault(key, {"name": name.strip(), "status": "active",
                                          "notes": [], "next_step": "",
                                          "created": _iso(now), "last_touched": _iso(now)})
            p["last_touched"] = _iso(now)
            if note and (not p["notes"] or p["notes"][-1]["note"] != note):
                p["notes"].append({"at": _iso(now), "note": note})
                p["notes"] = p["notes"][-30:]
            if next_step:
                p["next_step"] = next_step
            if status:
                p["status"] = status
            if description and not p.get("description"):
                p["description"] = description[:200]
            return p

    def find_project(self, name: str) -> dict | None:
        key = normalize(name)
        projects = self.data["projects"]
        if key in projects:
            return projects[key]
        q = keyset(name)
        best, best_score = None, 0.0
        for p in projects.values():
            score = overlap(q, keyset(p["name"]))
            if score > best_score:
                best, best_score = p, score
        return best if best_score >= 0.5 else None

    def active_projects(self) -> list[dict]:
        rows = [p for p in self.data["projects"].values() if p.get("status") != "done"]
        return sorted(rows, key=lambda p: p["last_touched"], reverse=True)

    # ── tasks ────────────────────────────────────────────────────────────
    def add_task(self, text: str, *, now: datetime, due: datetime | None = None,
                 priority: str = "normal", minutes: int | None = None, fixed: bool = False) -> dict:
        with self._lock:
            for t in self.open_tasks():
                if normalize(t["text"]) == normalize(text):
                    if due:
                        t["due"] = _iso(due)
                        t["fixed"] = fixed
                    return t
            task = {"id": self._next_id("t"), "text": text.strip(), "priority": priority,
                    "due": _iso(due) if due else None, "fixed": fixed, "done": False, "minutes": minutes,
                    "created": _iso(now), "done_at": None}
            self.data["tasks"].append(task)
            return task

    def open_tasks(self) -> list[dict]:
        return [t for t in self.data["tasks"] if not t["done"]]

    def complete_task(self, query: str, *, now: datetime) -> dict | None:
        q = keyset(query)
        best, best_score = None, 0.0
        for t in self.open_tasks():
            score = overlap(q, keyset(t["text"]))
            if score > best_score:
                best, best_score = t, score
        if best and best_score >= 0.34:
            best["done"] = True
            best["done_at"] = _iso(now)
            return best
        return None

    # ── episodes and moods ───────────────────────────────────────────────
    def log_episode(self, *, now: datetime, intent: str, topic: str = "", text: str = "") -> None:
        with self._lock:
            eps = self.data["episodes"]
            eps.append({"at": _iso(now), "intent": intent, "topic": topic, "text": text[:200]})
            del eps[: max(0, len(eps) - _MAX_EPISODES)]
            self.data["counters"]["turns"] += 1

    def episodes(self) -> list[dict]:
        return self.data["episodes"]

    def log_mood(self, emotion: str, intensity: float, *, now: datetime) -> None:
        with self._lock:
            moods = self.data["moods"]
            moods.append({"at": _iso(now), "emotion": emotion, "intensity": round(intensity, 2)})
            del moods[: max(0, len(moods) - _MAX_MOODS)]

    def recent_moods(self, now: datetime, hours: float = 72) -> list[dict]:
        cutoff = now - timedelta(hours=hours)
        return [m for m in self.data["moods"] if (_parse(m["at"]) or now) >= cutoff]

    # ── associative recall ───────────────────────────────────────────────
    def associate(self, query: str, *, kinds: tuple[str, ...] = ("fact", "project"),
                  k: int = 3, min_similarity: float = 0.2):
        """Memories that the query brings to mind, by attention over every
        stored fact and project (assoc.py). Only rows whose text changed are
        rewritten, so recall stays fast however much is remembered."""
        from .assoc import AssociativeMemory

        layer = getattr(self, "_assoc", None)
        if layer is None:
            layer = self._assoc = AssociativeMemory()
        wanted: dict[str, tuple[str, tuple[str, dict]]] = {}
        for f in self.data["facts"]:
            gloss = _RELATION_GLOSS.get(f["relation"], "")
            wanted[f"fact:{f['id']}"] = (f"{gloss} {f.get('key', '')} {f['value']} {f.get('text', '')}", ("fact", f))
        for p in self.data["projects"].values():
            notes = " ".join(n["note"] for n in p["notes"][-5:])
            wanted[f"project:{normalize(p['name'])}"] = (
                f"{p['name']} {p.get('description', '')} {notes} {p.get('next_step', '')}", ("project", p))
        if not len(layer):
            layer.load(wanted)
        for key in layer.keys():
            if key not in wanted:
                layer.remove(key)
        for key, (text, payload) in wanted.items():
            if layer.text_of(key) != text:
                layer.write(key, text, payload)
            else:
                layer.set_payload(key, payload)
        hits = layer.read(query, k=k * 3, min_similarity=min_similarity)
        return [h for h in hits if h.payload[0] in kinds][:k]

    @property
    def turns(self) -> int:
        return self.data["counters"]["turns"]

    def summary(self) -> dict:
        return {"profile": dict(self.profile), "facts": len(self.data["facts"]),
                "projects": len(self.data["projects"]), "open_tasks": len(self.open_tasks()),
                "turns": self.turns}


# How a relation reads in a sentence — so "like" in a question meets a
# `likes` fact, and the bare label "attribute" never pollutes a memory.
_RELATION_GLOSS = {"likes": "like", "dislikes": "dislike", "allergic_to": "allergic", "goal": "want",
                   "has": "have", "works_on": "working on", "note": "", "attribute": ""}


def parse_ts(ts: str | None) -> datetime | None:
    return _parse(ts)
