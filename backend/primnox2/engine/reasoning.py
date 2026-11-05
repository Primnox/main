"""Reasoning and decision-making — arithmetic, opinions and choices.

Arithmetic is evaluated exactly (a whitelisted AST, never `eval`). Opinions
and decisions are scored against written rules and against what the user has
said matters to them, and every verdict carries the reason it was reached.
"""
from __future__ import annotations

import ast
import math
import operator
import re
from dataclasses import dataclass

from .lexicon import OPINION_RULES
from .memory import MemoryStore
from .text import keyset, normalize, overlap

# ── arithmetic ───────────────────────────────────────────────────────────
_WORD_OPS = [
    (r"\bmultiplied by\b|\btimes\b|×|(?<=\d)\s*x\s*(?=\d)", "*"),
    (r"\bdivided by\b|\bover\b|÷", "/"),
    (r"\bplus\b|\badd\b", "+"),
    (r"\bminus\b|\bsubtract\b", "-"),
    (r"\bto the power of\b|\^", "**"),
    (r"\bsquared\b", "**2"),
    (r"\bcubed\b", "**3"),
]
_PERCENT_OF = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent)\s*of\s*(\d+(?:\.\d+)?)")
_SQRT = re.compile(r"\b(?:square root|sqrt) of\s*(\d+(?:\.\d+)?)|\bsqrt\s*\(?\s*(\d+(?:\.\d+)?)\s*\)?")

_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
        ast.Pow: operator.pow}
_UN = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCS = {"sqrt": math.sqrt}


class MathError(ValueError):
    pass


def extract_expression(text: str) -> str | None:
    s = normalize(text)
    s = _PERCENT_OF.sub(lambda m: f"({m.group(1)}/100*{m.group(2)})", s)
    s = _SQRT.sub(lambda m: f"sqrt({m.group(1) or m.group(2)})", s)
    for pattern, op in _WORD_OPS:
        s = re.sub(pattern, f" {op} ", s)
    # keep sqrt(...) calls as a unit while pulling out the arithmetic span
    s = s.replace("sqrt(", "§(")
    candidates = [c.strip() for c in re.findall(r"[\d.\s+\-*/()%§]*\d[\d.\s+\-*/()%§]*", s)]
    candidates = [c for c in candidates if re.search(r"\d", c)]
    if not candidates:
        return None
    expr = max(candidates, key=len).replace("§(", "sqrt(")
    expr = expr.strip(" +*/%")
    if not re.search(r"[+\-*/%]|sqrt", expr):
        return None
    return expr


def safe_eval(expr: str) -> float:
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise MathError("that doesn't parse as arithmetic") from exc

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 64 or abs(left) > 1e6):
                raise MathError("that power is too big to be useful")
            try:
                return _BIN[type(node.op)](left, right)
            except ZeroDivisionError as exc:
                raise MathError("division by zero — no answer exists") from exc
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UN:
            return _UN[type(node.op)](ev(node.operand))
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in _FUNCS and len(node.args) == 1):
            value = ev(node.args[0])
            if value < 0:
                raise MathError("no real square root of a negative number")
            return _FUNCS[node.func.id](value)
        raise MathError("only plain arithmetic is supported")

    return ev(tree)


def fmt_number(value: float) -> str:
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        value = int(value)
    if isinstance(value, int):
        return f"{value:,}"
    return f"{value:,.6g}" if abs(value) >= 1e-4 else f"{value:.3e}"


# ── opinions ─────────────────────────────────────────────────────────────
_LOW_COST = ("try", "start", "learn", "go", "ask", "call", "apply", "text", "join", "visit",
             "read", "watch", "sign up", "talk", "practice", "post", "share", "build", "make")
_HIGH_STAKES = ("buy", "spend", "quit", "move", "break up", "leave", "sell", "borrow", "loan",
                "invest", "tattoo", "marry", "drop")


@dataclass
class Verdict:
    stance: int          # -1 against, 0 it depends, +1 for
    reason: str
    basis: str           # what the verdict rests on: rule | goal | preference | heuristic


def opinion(topic: str, memory: MemoryStore) -> Verdict | None:
    t = normalize(topic)
    if not t:
        return None
    for keys, stance, reason in OPINION_RULES:
        if any(k in t for k in keys):
            return Verdict(stance, reason, "rule")
    topic_keys = keyset(t)
    for goal in memory.values("goal"):
        if overlap(topic_keys, keyset(goal)) >= 0.3:
            return Verdict(1, f"it lines up with what you said you want — {goal}", "goal")
    for value in memory.values("dislikes"):
        if keyset(value) & topic_keys:
            return Verdict(-1, f"you've told me you're not into {value}", "preference")
    for value in memory.values("likes"):
        if keyset(value) & topic_keys:
            return Verdict(1, f"it's right up your street — you're into {value}", "preference")
    if any(re.search(rf"\b{re.escape(w)}\b", t) for w in _HIGH_STAKES):
        return Verdict(0, "it's a big, hard-to-undo call — sleep on it, price out the worst case, "
                          "and if it still looks good in two days, go", "heuristic")
    if any(re.search(rf"\b{re.escape(w)}\b", t) for w in _LOW_COST):
        return Verdict(1, "low downside, decent upside — the cost of trying is small and you learn "
                          "something either way", "heuristic")
    return None


def decide(options: list[str], memory: MemoryStore) -> tuple[str, list[str], bool]:
    """Pick between options. Returns (choice, reasons, close_call)."""
    scores: list[tuple[float, str, list[str]]] = []
    for i, opt in enumerate(options):
        score, reasons = 0.0, []
        v = opinion(opt, memory)
        if v:
            score += v.stance * (2.0 if v.basis in ("rule", "goal") else 1.5)
            if v.stance:
                reasons.append(v.reason)
        if any(re.search(rf"\b{re.escape(w)}\b", normalize(opt)) for w in _LOW_COST):
            score += 0.3
        score -= 0.05 * i            # the first option named is often the one wanted
        scores.append((score, opt, reasons))
    scores.sort(key=lambda s: -s[0])
    best, second = scores[0], scores[1]
    close = abs(best[0] - second[0]) < 0.5
    return best[1], best[2], close
