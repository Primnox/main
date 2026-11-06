"""Maths: a formula worked line by line, and a function sketched on axes.

The model gives the starting expression and names the moves: expand, factor,
simplify, solve, differentiate, the same arithmetic on both sides of an
equation, plot. sympy makes every move, so each line on the board is right by
construction and the model never writes the maths itself. A move that changes
nothing is an error, so every step teaches something.

A plot is sketched the way it is taught by hand: axes, then where the curve
crosses the x-axis, where it crosses the y-axis, where it turns, and only
then the curve through them. That order puts each of those before the learner
can read it off the picture, so each can be asked as a prediction.

Expressions arrive as text from the model, so they are never handed to
sympy's own parser, which evaluates Python. `parse` reads a small grammar of
numbers, single letters, a few named functions and arithmetic, and builds the
expression from those pieces alone.

A step that can be predicted carries its question and a few wrong answers:
the classic slips for that move (the middle term of an expansion dropped, a
sign flipped in a factor, the power rule half applied), each checked to be
really wrong, so a prediction has exactly one right answer.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

import sympy as sp

from .base import Engine, EngineError, Step

MAX_INPUT = 80
MAX_LINE = 60          # characters in a worked line; past this the board can't be read
MAX_POWER = 12
MAX_ROOT_TEXT = 16     # an answer longer than this isn't a teaching example
MAX_SOLVE_DEGREE = 4
MAX_MARKS = 6
MAX_SPAN = 200
SAMPLES = 161
WRONG_SHOWN = 2
DOESNT_CROSS = "It doesn't cross the x-axis"

FUNCTIONS = {"sin": sp.sin, "cos": sp.cos, "tan": sp.tan, "exp": sp.exp, "log": sp.log,
             "ln": sp.log, "sqrt": sp.sqrt, "abs": sp.Abs}
CONSTANTS = {"pi": sp.pi, "e": sp.E}
_TOKEN = re.compile(r"\s*(?:(\d+\.\d*|\.\d+|\d+)|([A-Za-z]+)|(\*\*|[-+*/^()]))")
_UNICODE = {"−": "-", "–": "-", "×": "*", "·": "*", "÷": "/", "π": "pi", "√": "sqrt",
            "²": "^2", "³": "^3", "⁴": "^4"}
_SUPERSCRIPT = str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻")
BOTH_SIDES = ("add", "subtract", "multiply", "divide")
REWRITES = ("expand", "factor", "simplify")
TRANSFORMS = REWRITES + ("solve", "differentiate") + BOTH_SIDES
PLOT_STEPS = ("axes", "crosses", "y_intercept", "turning", "curve")


class _Bad(ValueError):
    """A problem reading an expression, worded for the model."""


@dataclass(frozen=True)
class NoChange(EngineError):
    """A move that leaves the line as it was."""


# ── reading what the model wrote ─────────────────────────────────────────────
def _symbol(name: str) -> sp.Symbol:
    return sp.Symbol(name, real=True)


def parse(text) -> sp.Expr | tuple[sp.Expr, sp.Expr]:
    """An expression, or (left, right) for an equation. Raises _Bad."""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        text = str(text)
    if not isinstance(text, str) or not text.strip():
        raise _Bad("Give the expression as text, like \"(x + 2)(x - 3)\" or \"2x + 3 = 11\".")
    for a, b in _UNICODE.items():
        text = text.replace(a, b)
    if len(text) > MAX_INPUT:
        raise _Bad(f"That expression is {len(text)} characters; keep it to {MAX_INPUT} or fewer.")
    sides = text.split("=")
    if len(sides) > 2:
        raise _Bad("An equation has one = sign.")
    parsed = [_parse_side(s) for s in sides]
    return (parsed[0], parsed[1]) if len(parsed) == 2 else parsed[0]


def _parse_side(text: str) -> sp.Expr:
    text = text.strip()
    if not text:
        raise _Bad("One side of the equation is empty.")
    tokens: list[tuple[str, str]] = []
    pos = 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m or m.end() == pos:
            raise _Bad(f"Can't read {text[pos:].strip()[:12]!r}. Use numbers, letters like x, "
                       f"+ - * / ^ and brackets.")
        pos = m.end()
        number, word, op = m.groups()
        if number:
            tokens.append(("num", number))
        elif word:
            tokens.extend(_split_word(word))
        else:
            tokens.append(("open" if op == "(" else "close" if op == ")" else "op",
                           "**" if op == "^" else op))
    code: list[str] = []
    names: dict[str, object] = {"_N": sp.Rational}
    prev = None
    for i, (kind, value) in enumerate(tokens):
        # 2x, 3(x + 1), (x + 1)(x - 1), x sin(x): the multiplication a page leaves out.
        if prev in ("num", "var", "close") and kind in ("num", "var", "func", "open"):
            code.append("*")
        if kind == "num":
            code.append(f"_N('{value}')")
        elif kind == "var":
            names[value] = CONSTANTS[value] if value in CONSTANTS else _symbol(value)
            code.append(value)
        elif kind == "func":
            if i + 1 >= len(tokens) or tokens[i + 1][0] != "open":
                raise _Bad(f"Write {value} with brackets, like {value}(x).")
            names[value] = FUNCTIONS[value]
            code.append(value)
        else:
            code.append(value)
        prev = kind
    try:
        # Unevaluated, so 9^9^9 is a tree to inspect rather than a number to compute.
        with sp.evaluate(False):
            expr = eval(" ".join(code), {"__builtins__": {}}, names)  # noqa: S307 - every token is whitelisted above
    except (SyntaxError, TypeError, ZeroDivisionError, ValueError):
        raise _Bad(f"Can't read {text!r} as maths; check the brackets and signs.") from None
    if not isinstance(expr, sp.Basic):
        raise _Bad(f"Can't read {text!r} as maths.")
    for p in expr.atoms(sp.Pow):
        if p.exp.is_number and (not p.exp.is_finite or abs(float(p.exp)) > MAX_POWER):
            raise _Bad(f"Keep powers to {MAX_POWER} or less.")
    return _settle(expr)


def _split_word(word: str) -> list[tuple[str, str]]:
    """sin, pi and e are names; xy is x times y; anything longer isn't maths here."""
    if word in FUNCTIONS:
        return [("func", word)]
    if word in CONSTANTS:
        return [("var", word)]
    if len(word) <= 3:
        return [("var", ch) for ch in word]
    raise _Bad(f"Use single letters for variables, like x or t; {word!r} isn't one "
               f"(functions: {', '.join(FUNCTIONS)}).")


def _settle(e):
    """Evaluate everything except a number times a sum: sympy would turn
    2(x + 3) into 2x + 6 on sight, and then there is nothing left to expand."""
    if not isinstance(e, sp.Basic) or e.is_Atom or not e.args:
        return e
    args = [_settle(a) for a in e.args]
    if isinstance(e, sp.Mul):
        coeff = sp.Mul(*[a for a in args if a.is_Number])
        rest = [a for a in args if not a.is_Number]
        if coeff != 1 and len(rest) == 1 and isinstance(rest[0], sp.Add):
            return sp.Mul(coeff, rest[0], evaluate=False)
    return e.func(*args)


# ── writing it back out ──────────────────────────────────────────────────────
def plain(expr) -> str:
    """Readable text: x² − x − 6, (x − 3)(x + 2), 5x/2. For captions, choices,
    screen readers and the ask bar; the board typesets `tex`."""
    s = str(expr)
    s = re.sub(r"\*\*\(?(-?\d+)\)?", lambda m: m.group(1).translate(_SUPERSCRIPT), s)
    s = s.replace("**", "^")
    s = re.sub(r"(?<![\w.])(\d+)\*(?=[A-Za-z(])", r"\1", s)   # 2*x → 2x, 3*(x + 1) → 3(x + 1)
    s = s.replace(")*(", ")(")
    s = re.sub(r"(?<=[A-Za-z'])\*(?=\()", "", s)              # x*(x + 1) → x(x + 1)
    s = s.replace("*", "·")
    s = re.sub(r"\bpi\b", "π", s)
    s = re.sub(r"\bE\b", "e", s)
    s = s.replace("sqrt", "√")
    s = re.sub(r"√\((\w+)\)", r"√\g<1>", s)                 # √(3) → √3
    s = s.replace(" - ", " − ")
    return re.sub(r"(^|[(\s])-", "\\1−", s)


def tex(expr) -> str:
    return sp.latex(expr)


def value_text(v) -> str:
    """An exact value when it's short (−2, 3/2, √2, π/2), else two decimals."""
    v = sp.sympify(v)
    text = plain(v)
    if len(text) <= 8 and not isinstance(v, sp.Float) and not v.atoms(sp.Function):
        return text
    return f"≈ {float(v):.2f}".replace("-", "−")


def equals(name: str, v) -> str:
    """x = 2, or x ≈ 1.41 when the value is rounded."""
    text = value_text(v)
    return f"{name} {text}" if text.startswith("≈") else f"{name} = {text}"


def point_text(x, y) -> str:
    return f"({value_text(x)}, {value_text(y)})"


def _num(v) -> str:
    v = float(v)
    return (str(int(v)) if v == int(v) else f"{v:g}").replace("-", "−")


# ── a line of working ────────────────────────────────────────────────────────
# A line is an expression, an equation, or the answers of a solve. Its parts
# are kept as srepr text so the state stays plain JSON; read back unevaluated
# and settled, they are the same tree.
def _line(kind: str, parts: list, note: str = "", var: str = "") -> dict:
    if kind == "answers":
        sym = _symbol(var)
        text = " or ".join(f"{var} = {plain(v)}" for v in parts) if parts else "no real solution"
        latex = r" \;\text{or}\; ".join(f"{tex(sym)} = {tex(v)}" for v in parts) \
            if parts else r"\text{no real solution}"
    elif kind == "equation":
        text = f"{plain(parts[0])} = {plain(parts[1])}"
        latex = f"{tex(parts[0])} = {tex(parts[1])}"
    else:
        text, latex = plain(parts[0]), tex(parts[0])
    return {"kind": kind, "parts": [sp.srepr(p) for p in parts], "var": var,
            "text": text, "tex": latex, "note": note}


def _read(srepr: str):
    with sp.evaluate(False):
        e = sp.sympify(srepr)
    return _settle(e)


def _load(line: dict) -> list:
    return [_read(p) for p in line["parts"]]


def _named(lhs, rhs) -> bool:
    """y = …, f(x) = …: one name on the left, so the right side is the function."""
    return isinstance(lhs, sp.Symbol) and lhs not in rhs.free_symbols


def _function_of(line: dict):
    """What a plot draws: an expression, the right side of y = …, or left
    minus right for any other equation, whose zeros are its solutions."""
    parts = _load(line)
    if line["kind"] == "expression":
        return parts[0]
    if line["kind"] == "equation":
        lhs, rhs = parts
        return rhs if _named(lhs, rhs) else lhs - rhs
    return None


def _variable(expr, wanted=None) -> sp.Symbol | EngineError:
    free = sorted(expr.free_symbols, key=lambda s: s.name)
    if wanted is not None:
        if not isinstance(wanted, str) or wanted not in [s.name for s in free]:
            have = ", ".join(s.name for s in free) or "none"
            return EngineError(f"There's no {wanted!r} in {plain(expr)} (letters in it: {have}).")
        return _symbol(wanted)
    if len(free) != 1:
        have = ", ".join(s.name for s in free) or "no letters"
        return EngineError(f"{plain(expr)} has {have}; say which letter to use.")
    return free[0]


def _differs(a, b) -> bool:
    try:
        return sp.simplify(a - b) != 0
    except Exception:  # noqa: BLE001 - a candidate sympy can't compare is never offered
        return False


# ── the engine ───────────────────────────────────────────────────────────────
class MathsEngine(Engine):
    name = "maths"
    ops = frozenset(TRANSFORMS + ("plot",))

    def initial(self, expression=None) -> dict | EngineError:
        try:
            parsed = parse(expression)
        except _Bad as bad:
            return EngineError(str(bad))
        if isinstance(parsed, tuple):
            if sp.expand(parsed[0] - parsed[1]) == 0:
                return EngineError("Both sides of that equation are the same.")
            first = _line("equation", list(parsed))
        else:
            first = _line("expression", [parsed])
        if len(first["text"]) > MAX_LINE:
            return EngineError(f"{first['text']} is too long to read on the board; pick a smaller example.")
        return {"start": first, "lines": [], "plot": None}

    # The first move also writes the starting line, as a step of its own, so
    # the learner sees the problem before anything is done to it.
    @staticmethod
    def _begin(state: dict, first: dict | None = None) -> tuple[dict, list[Step]]:
        if state["lines"]:
            return state, []
        line = first or state["start"]
        nxt = {**state, "lines": [line]}
        what = "the equation " if line["kind"] == "equation" else ""
        return nxt, [Step(nxt, "start", f"Start with {what}{line['text']}.", ("f:0",), {"line": line["text"]})]

    @staticmethod
    def _working(state: dict, op: str) -> tuple[dict, list[Step], dict] | EngineError:
        if state.get("plot"):
            return EngineError(f"{op} can't come after plot; plot is the last move.", op)
        state, before = MathsEngine._begin(state)
        last = state["lines"][-1]
        if last["kind"] == "answers":
            return EngineError(f"{op} can't follow solve: solve gives the answers, the end of the working.", op)
        return state, before, last

    @staticmethod
    def _add(state: dict, before: list[Step], line: dict, op: str, event: str,
             question: str, wrong: list[str]) -> list[Step] | EngineError:
        last = state["lines"][-1]
        if line["text"] == last["text"]:
            return NoChange(f"{op} doesn't change {last['text']}; choose a move that does something "
                               f"to it.", op)
        if len(line["text"]) > MAX_LINE:
            return EngineError(f"{op} gives a line too long to read ({len(line['text'])} characters); "
                               f"pick a smaller example.", op)
        k = len(state["lines"])
        nxt = {**state, "lines": state["lines"] + [line]}
        wrong = [w for w in dict.fromkeys(wrong) if w != line["text"]][:WRONG_SHOWN]
        return before + [Step(nxt, op, event, (f"f:{k}",),
                              {"result": line["text"], "question": question, "wrong": wrong})]

    # ── expand, factor, simplify ──
    def _rewrite(self, state: dict, op: str, fn) -> list[Step] | EngineError:
        got = self._working(state, op)
        if isinstance(got, EngineError):
            return got
        state, before, last = got
        parts = _load(last)
        new = [fn(p) for p in parts]
        line = _line(last["kind"], new, op)
        return self._add(state, before, line, op, f"{op.title()}: {last['text']} becomes {line['text']}.",
                         f"{op.title()} {last['text']}. What do you get?",
                         _wrong_rewrites(op, parts, new, last["kind"]))

    def op_expand(self, state: dict) -> list[Step] | EngineError:
        return self._rewrite(state, "expand", sp.expand)

    def op_factor(self, state: dict) -> list[Step] | EngineError:
        return self._rewrite(state, "factor", sp.factor)

    def op_simplify(self, state: dict) -> list[Step] | EngineError:
        return self._rewrite(state, "simplify", sp.simplify)

    # ── the same to both sides ──
    def _both_sides(self, state: dict, op: str, value) -> list[Step] | EngineError:
        got = self._working(state, op)
        if isinstance(got, EngineError):
            return got
        state, before, last = got
        if last["kind"] != "equation":
            return EngineError(f"{op} works on both sides of an equation, and {last['text']} isn't one. "
                               f"Start from an equation like \"2x + 3 = 11\".", op)
        if value is None:
            return EngineError(f"{op} needs a value, like {{\"value\": \"3\"}}.", op)
        try:
            v = parse(value)
        except _Bad as bad:
            return EngineError(f"{op}'s value: {bad}", op)
        if isinstance(v, tuple):
            return EngineError(f"{op}'s value is a number or expression, not an equation.", op)
        if op in ("multiply", "divide") and v == 0:
            return EngineError(f"Can't {op} both sides by 0.", op)
        lhs, rhs = _load(last)
        do = {"add": lambda s: s + v, "subtract": lambda s: s - v,
              "multiply": lambda s: _settle(s * v), "divide": lambda s: _settle(s / v)}
        undo = {"add": "subtract", "subtract": "add", "multiply": "divide", "divide": "multiply"}
        new = [do[op](lhs), do[op](rhs)]
        if sp.expand(new[0] - new[1]) == 0:
            return EngineError(f"{op} {plain(v)} makes both sides the same; the equation would say nothing.", op)
        sign = {"add": "+", "subtract": "−", "multiply": "×", "divide": "÷"}[op]
        line = _line("equation", new, f"{sign} {plain(v)} both sides")
        wrong = [_line("equation", [do[undo[op]](lhs), do[undo[op]](rhs)])["text"],  # the opposite done
                 _line("equation", [new[0], rhs])["text"],                          # one side forgotten
                 _line("equation", [lhs, new[1]])["text"]]
        p, eq = plain(v), last["text"]
        phrase, question = {
            "add": (f"Add {p} to both sides", f"Add {p} to both sides of {eq}."),
            "subtract": (f"Subtract {p} from both sides", f"Subtract {p} from both sides of {eq}."),
            "multiply": (f"Multiply both sides by {p}", f"Multiply both sides of {eq} by {p}."),
            "divide": (f"Divide both sides by {p}", f"Divide both sides of {eq} by {p}."),
        }[op]
        return self._add(state, before, line, op, f"{phrase}: {line['text']}.",
                         f"{question} What do you get?", wrong)

    def op_add(self, state: dict, value=None) -> list[Step] | EngineError:
        return self._both_sides(state, "add", value)

    def op_subtract(self, state: dict, value=None) -> list[Step] | EngineError:
        return self._both_sides(state, "subtract", value)

    def op_multiply(self, state: dict, value=None) -> list[Step] | EngineError:
        return self._both_sides(state, "multiply", value)

    def op_divide(self, state: dict, value=None) -> list[Step] | EngineError:
        return self._both_sides(state, "divide", value)

    # ── solve ──
    def op_solve(self, state: dict, **args) -> list[Step] | EngineError:
        # `for` is a Python keyword, so it arrives in **args.
        unknown = sorted(set(args) - {"for"})
        if unknown:
            return EngineError(f"solve takes for, like {{\"for\": \"x\"}}; got {', '.join(unknown)}.", "solve")
        got = self._working(state, "solve")
        if isinstance(got, EngineError):
            return got
        state, before, last = got
        parts = _load(last)
        g = parts[0] if last["kind"] == "expression" else parts[0] - parts[1]
        var = _variable(g, args.get("for"))
        if isinstance(var, EngineError):
            return EngineError(var.message, "solve")
        roots = _real_roots(g, var)
        if isinstance(roots, EngineError):
            return roots
        line = _line("answers", roots, f"solve for {var.name}", var.name)
        shown = last["text"] if last["kind"] == "equation" else f"{last['text']} = 0"
        return self._add(state, before, line, "solve", f"Solve for {var.name}: {line['text']}.",
                         f"Solve {shown}. What is {var.name}?", _wrong_answers(g, var, roots))

    # ── differentiate ──
    def op_differentiate(self, state: dict, by=None) -> list[Step] | EngineError:
        got = self._working(state, "differentiate")
        if isinstance(got, EngineError):
            return got
        state, before, last = got
        parts = _load(last)
        name = None
        if last["kind"] == "equation":
            if not _named(*parts):
                return EngineError(f"differentiate works on an expression or on y = …; {last['text']} "
                                   f"is neither.", "differentiate")
            name, f = parts[0].name, parts[1]
        else:
            f = parts[0]
        var = _variable(f, by)
        if isinstance(var, EngineError):
            return EngineError(var.message, "differentiate")
        d = sp.diff(f, var)
        note = f"d/d{var.name}"
        if name is not None:
            # y = … gives y' = …; f(x) = … gives f'(x) = …
            primed = name.replace("(", "'(", 1) if "(" in name else f"{name}'"
            line = _line("equation", [_symbol(primed), d], note)
            wrong = [f"{primed} = {plain(w)}" for w in _wrong_derivatives(f, var, d)]
        else:
            line = _line("expression", [d], note)
            wrong = [plain(w) for w in _wrong_derivatives(f, var, d)]
        return self._add(state, before, line, "differentiate",
                         f"Differentiate: the derivative of {plain(f)} is {plain(d)}.",
                         f"Differentiate {plain(f)}. What do you get?", wrong)

    # ── plot ──
    def op_plot(self, state: dict, **args) -> list[Step] | EngineError:
        unknown = sorted(set(args) - {"from", "to"})
        if unknown:
            return EngineError(f"plot takes from and to, like {{\"from\": -5, \"to\": 5}}; "
                               f"got {', '.join(unknown)}.", "plot")
        if state.get("plot"):
            return EngineError("There is already a plot; plot once, as the last move.", "plot")
        lo, hi = args.get("from", -5), args.get("to", 5)
        for end, v in (("from", lo), ("to", hi)):
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                return EngineError(f"plot's {end} must be a number; got {v!r}.", "plot")
        if not lo < hi or hi - lo > MAX_SPAN:
            return EngineError(f"plot needs from below to, at most {MAX_SPAN} apart; got {lo} to {hi}.", "plot")
        # The function the lesson is about: the first line. Later lines are the
        # same function rewritten, or its derivative.
        f = _function_of(state["lines"][0] if state["lines"] else state["start"])
        var = _variable(f) if f is not None else EngineError("plot needs an expression in one letter.")
        if isinstance(var, EngineError):
            return EngineError(f"plot draws a function of one letter, like x^2 - 4. {var.message}", "plot")
        first = None
        if not state["lines"] and state["start"]["kind"] == "expression":
            # A lesson that is only a plot starts from the function, y = …
            first = _line("equation", [_symbol("y"), f])
        state, steps = self._begin(state, first)
        sketch = _sketch(f, var, float(lo), float(hi))
        if isinstance(sketch, EngineError):
            return sketch
        fn = f"y = {plain(f)}"
        plot = {"fn": fn, "var": var.name, "from": lo, "to": hi, **sketch, "shown": []}

        def reveal(kind: str, event: str, changed: tuple, data: dict | None = None) -> None:
            nonlocal plot
            plot = {**plot, "shown": plot["shown"] + [kind]}
            steps.append(Step({**state, "plot": plot}, kind, event, changed, data or {}))

        reveal("axes", f"Draw axes, with {var.name} from {_num(lo)} to {_num(hi)}.", ("g:xaxis", "g:yaxis"))
        crosses = plot["crosses"]
        where = _crossings_text([_read(c["exact"]) for c in crosses], var.name)
        reveal("crosses",
               f"Mark where the curve will cross the x-axis: {where}." if crosses else
               f"The curve won't cross the x-axis between {var.name} = {_num(lo)} and {_num(hi)}.",
               tuple(f"g:root{k}" for k in range(len(crosses))),
               {"result": where, "question": f"Before drawing it: where does {fn} cross the x-axis?",
                "wrong": _wrong_crossings(f, var, crosses, plot)})
        y0 = plot["y_intercept"]
        if y0 is not None:
            exact = _read(y0["exact"])
            # Not asked: it's only f(0), and a lesson asks three questions at
            # most, which the crossings and the turns deserve more.
            reveal("y_intercept", f"Mark where it will cross the y-axis: {equals('y', exact)}.", ("g:yint",),
                   {"result": equals("y", exact)})
        turns = plot["turning"]
        if turns:
            if len(turns) == 1:
                event = f"Mark where it will turn: {turns[0]['text']}, a {turns[0]['how']}."
            else:
                times = {2: "twice", 3: "three times"}.get(len(turns), f"{len(turns)} times")
                event = f"Mark where it will turn, {times}: " + " and ".join(
                    f"a {t['how']} at {t['text']}" for t in turns) + "."
            reveal("turning", event, tuple(f"g:turn{k}" for k in range(len(turns))),
                   {"result": " and ".join(t["text"] for t in turns),
                    "question": f"Where does the curve of {fn} turn?", "wrong": _wrong_points(turns)})
        reveal("curve", f"Now draw the curve through the marks: {fn}.", ("g:curve",))
        return steps


# $…$, $$…$$ and \(…\), with no space just inside the dollars, as TeX writes
# them: "it costs $5 and $6" is prose and is left alone.
_TEX_SPAN = re.compile(r"\$\$?(\S(?:[^$]*?\S)?)\$\$?|\\\((.+?)\\\)")
_TEX_REWRITES = [
    (re.compile(r"\\(?:text|mathrm|mathit)\{([^{}]*)\}"), r"\1"),
    (re.compile(r"\\d?frac\{([^{}]*)\}\{([^{}]*)\}"), r"(\1)/(\2)"),
    (re.compile(r"\\sqrt\{([^{}]*)\}"), r"√(\1)"),
    (re.compile(r"\\(?:cdot|times)"), "·"),
    (re.compile(r"\\(?:left|right)|\\[,;! ]"), ""),
    (re.compile(r"\\pi\b"), "π"),
    (re.compile(r"\\([A-Za-z]+)"), r"\1"),
    (re.compile(r"\{"), "("),
    (re.compile(r"\}"), ")"),
    # Brackets a fraction or power doesn't need: x^(2), (1)/(2). After a /
    # only around a number, so −b/(2a) keeps its meaning.
    (re.compile(r"(?<=[\^√])\(([\w.]+)\)|(?<=/)\((\d+)\)|\(([\w.−-]+)\)(?=/)"), r"\1\2\3"),
    (re.compile(r"\^(-?\d+)"), lambda m: m.group(1).translate(_SUPERSCRIPT)),
    (re.compile(r"\s-\s"), " − "),
    (re.compile(r"(^|[(\s=/])-"), "\\1−"),
    (re.compile(r"\*"), "·"),
]


def plain_caption(text: str) -> str:
    """A caption's LaTeX ($x - 3 = 0$) in the board's plain form (x − 3 = 0).
    Captions are plain text, and the model writes maths the way its training
    data does. Only the notation changes, never a value: nothing here
    computes, so a caption can't gain a number the model didn't write."""
    def one(m: re.Match) -> str:
        span = (m.group(1) or m.group(2) or "").strip()
        for pattern, repl in _TEX_REWRITES:
            span = pattern.sub(repl, span)
        return span
    return _TEX_SPAN.sub(one, text)


def tidy(params: dict, ops: list[dict], *, keep_prefix: bool = False) -> list[dict] | EngineError:
    """The model's moves without the ones that change nothing. It writes the
    working as a page does, "add 5 to both sides" and then "simplify", and the
    engine has already combined the terms, so the simplify has nothing to do.
    With keep_prefix, a move that can't be made ends the working there rather
    than losing all of it, as long as one move came before it."""
    engine = MathsEngine()
    try:
        state = engine.initial(**params)
    except TypeError as exc:
        return EngineError(f"The maths engine takes expression ({exc}).")
    if isinstance(state, EngineError):
        return state
    kept: list[dict] = []
    for o in ops:
        try:
            result = engine.apply(state, o["op"], o["args"])
        except (TypeError, ValueError, IndexError, KeyError, AttributeError) as exc:
            result = EngineError(f"{o['op']} couldn't run with {o['args']!r} ({exc}).", o["op"])
        if isinstance(result, NoChange):
            continue
        if isinstance(result, EngineError):
            return kept if keep_prefix and kept else result
        kept.append(o)
        state = result[-1].state
    return kept


# ── the maths behind each move ───────────────────────────────────────────────
def _real_roots(g, var) -> list | EngineError:
    num, den = sp.fraction(sp.together(g))
    if not num.has(var):
        return EngineError(f"There's no {var.name} left to solve for in {plain(g)} = 0.", "solve")
    if sp.expand(num) == 0:
        return EngineError(f"{plain(g)} = 0 is true for every {var.name}; there's nothing to solve.", "solve")
    if not num.is_polynomial(var) or not den.is_polynomial(var):
        return EngineError("solve handles polynomial equations and fractions of them; for others, plot "
                           "the function and see where it crosses.", "solve")
    others = num.free_symbols - {var}
    degree = sp.degree(num, var)
    if others and degree > 1:
        return EngineError(f"With other letters in it, solve rearranges only when {var.name} appears "
                           f"to the first power.", "solve")
    if degree > MAX_SOLVE_DEGREE:
        return EngineError(f"Keep it to a power of {MAX_SOLVE_DEGREE} or less in {var.name}.", "solve")
    if others:
        roots = sp.solve(num, var)
    else:
        found = sp.solveset(num, var, sp.S.Reals)
        if found is sp.S.EmptySet:
            found = []
        elif not isinstance(found, sp.FiniteSet):
            return EngineError("These answers can't be listed neatly; choose an example with tidy answers.", "solve")
        roots = sorted(found, key=float)
    roots = [r for r in roots if not den.has(var) or sp.simplify(den.subs(var, r)) != 0]
    if any(len(plain(r)) > MAX_ROOT_TEXT for r in roots):
        return EngineError("The answers to this aren't tidy; choose an example whose answers are whole "
                           "numbers or simple fractions.", "solve")
    return roots


def _sketch(f, var, lo: float, hi: float) -> dict | EngineError:
    """Every point and mark the plot draws, in maths coordinates."""
    try:
        fn = sp.lambdify(var, f, modules="math")
    except Exception:  # noqa: BLE001 - lambdify fails on what it can't compile; say so
        return EngineError(f"Can't plot {plain(f)}.", "plot")

    def at(x: float) -> float | None:
        try:
            y = float(fn(x))
        except (ValueError, ZeroDivisionError, OverflowError, TypeError):
            return None
        return y if math.isfinite(y) else None

    xs = [lo + (hi - lo) * k / (SAMPLES - 1) for k in range(SAMPLES)]
    points = [[round(x, 4), None if (y := at(x)) is None else round(y, 4)] for x in xs]
    ys = sorted(p[1] for p in points if p[1] is not None)
    if len(ys) < SAMPLES // 4:
        return EngineError(f"{plain(f)} has too few values to draw between {_num(lo)} and {_num(hi)}.", "plot")
    zeros = _zeros(f, var, at, lo, hi)
    if len(zeros) > MAX_MARKS:
        return EngineError(f"It crosses the x-axis {len(zeros)} times there; plot a narrower range.", "plot")
    crosses = [{"x": float(x), "y": 0.0, "exact": sp.srepr(x), "text": point_text(x, 0)} for x in zeros]
    y_intercept = None
    if lo <= 0 <= hi and at(0.0) is not None:
        exact = sp.nsimplify(sp.simplify(f.subs(var, 0)))
        y_intercept = {"x": 0.0, "y": float(exact), "exact": sp.srepr(exact), "text": point_text(0, exact)}
    turning = _turns(f, var, lo, hi)
    # A sketch frames what it marks. The middle eight-tenths of the values,
    # widened to every marked point and the x-axis: the ends of a cubic, or
    # the run to infinity beside a pole, would squash the rest of it flat.
    low, high = ys[len(ys) // 10], ys[-1 - len(ys) // 10]
    marked = [0.0] + [t["y"] for t in turning] + ([y_intercept["y"]] if y_intercept else [])
    low, high = min(low, *marked), max(high, *marked)
    pad = (high - low) * 0.12 or 1.0
    return {"points": points, "y_from": round(low - pad, 4), "y_to": round(high + pad, 4),
            "crosses": crosses, "y_intercept": y_intercept, "turning": turning}


def _real(v) -> float | None:
    z = complex(sp.N(v))
    return z.real if abs(z.imag) < 1e-9 else None


def _turns(f, var, lo: float, hi: float) -> list[dict]:
    """Turning points of a polynomial, exactly; other curves get none rather
    than a guess."""
    if not f.is_polynomial(var) or not 2 <= sp.degree(f, var) <= MAX_SOLVE_DEGREE + 1:
        return []
    d1, d2 = sp.diff(f, var), sp.diff(f, var, 2)
    found = sp.solveset(d1, var, sp.S.Reals)
    if not isinstance(found, sp.FiniteSet) or len(found) > MAX_MARKS:
        return []
    out = []
    for x0 in found:
        x = _real(x0)
        if x is None or not lo <= x <= hi:
            continue
        bend = _real(d2.subs(var, x0))
        if bend is None or bend == 0:
            continue  # a flat inflection, not a turn
        y0 = sp.simplify(f.subs(var, x0))
        out.append({"x": x, "y": _real(y0), "exact": [sp.srepr(x0), sp.srepr(y0)],
                    "how": "low point" if bend > 0 else "high point", "text": point_text(x0, y0)})
    return sorted(out, key=lambda t: t["x"])


def _zeros(f, var, at, lo: float, hi: float) -> list:
    """Where f is zero in [lo, hi]: exactly for polynomials and fractions of
    them, otherwise by bisection on each change of sign that isn't a pole."""
    num, den = sp.fraction(sp.together(f))
    if num.is_polynomial(var) and den.is_polynomial(var) and sp.degree(num, var) <= MAX_SOLVE_DEGREE:
        found = sp.solveset(num, var, sp.S.Reals)
        if isinstance(found, sp.FiniteSet):
            keep = [r for r in found if (x := _real(r)) is not None and lo <= x <= hi
                    and (not den.has(var) or sp.simplify(den.subs(var, r)) != 0)]
            return sorted(keep, key=_real)
    roots: list[float] = []
    xs = [lo + (hi - lo) * k / (SAMPLES * 2) for k in range(SAMPLES * 2 + 1)]
    for a, b in zip(xs, xs[1:]):
        ya, yb = at(a), at(b)
        if ya is None or yb is None:
            continue
        if ya == 0:
            roots.append(a)
            continue
        if ya * yb > 0:
            continue
        for _ in range(60):
            m = (a + b) / 2
            ym = at(m)
            if ym is None:
                break
            a, b, ya = (m, b, ym) if ya * ym > 0 else (a, m, ya)
        x0 = (a + b) / 2
        y0 = at(x0)
        if y0 is not None and abs(y0) < 1e-6:  # a sign change across a pole is not a zero
            roots.append(x0)
    if at(hi) == 0:
        roots.append(hi)
    snapped: list = []
    for r in roots:
        if any(abs(r - float(s)) < 1e-6 * (hi - lo) for s in snapped):
            continue  # the same zero found from both sides of it
        exact = sp.nsimplify(round(r, 9), [sp.pi], tolerance=1e-7)
        snapped.append(exact if len(plain(exact)) <= 8 else sp.Float(round(r, 4)))
    return snapped


def _crossings_text(xs: list, var: str) -> str:
    return " and ".join(equals(var, x) for x in xs) if xs else DOESNT_CROSS


# ── wrong answers, each checked to be wrong ──────────────────────────────────
def _terms_flipped(e) -> list:
    """e with one term's sign flipped, last term first: a constant or a middle
    term is the slip people make, rarely the leading one."""
    terms = sp.Add.make_args(e)
    if len(terms) < 2:
        return [-e]
    return [e - 2 * t for t in reversed(terms)]


def _wrong_rewrites(op: str, before: list, after: list, kind: str) -> list[str]:
    if kind == "equation":
        out: list[str] = []
        for side in (0, 1):
            if plain(before[side]) == plain(after[side]):
                continue
            for c in _slips(op, after[side]):
                eq = [c, after[1]] if side == 0 else [after[0], c]
                text = _line("equation", eq)["text"]
                # Wrong means a different equation, not the same one rearranged.
                if text not in out and _differs(eq[0] - eq[1], after[0] - after[1])                         and _differs(eq[0] - eq[1], after[1] - after[0]):
                    out.append(text)
        return out
    right = after[0]
    out = []
    for c in _slips(op, right):
        text = plain(c)
        if text != plain(right) and text not in out and _differs(c, right):
            out.append(text)
    return out


def _slips(op: str, right) -> list:
    """Plausible wrong results of `op`, before checking that they're wrong."""
    cands: list = []
    letters = sorted(right.free_symbols, key=lambda s: s.name)
    if op == "expand" and len(letters) == 1 and right.is_polynomial(letters[0]):
        v = letters[0]
        terms = sp.Add.make_args(right)
        degrees = [sp.degree(t, v) for t in terms]
        middle = [t for t, d in zip(terms, degrees) if min(degrees) < d < max(degrees)]
        if middle:
            cands.append(right - sum(middle))  # (a + b)² = a² + b²: the cross term forgotten
    if op == "factor":
        factors = sp.Mul.make_args(right)

        def flip(fac):
            base, power = (fac.base, fac.exp) if isinstance(fac, sp.Pow) else (fac, 1)
            const = base.as_coeff_Add()[0] if isinstance(base, sp.Add) else 0
            return (base - 2 * const) ** power if const else fac

        cands.append(sp.Mul(*[flip(fac) for fac in factors]))
        cands += [sp.Mul(*[flip(fac) if j == i else fac for j, fac in enumerate(factors)])
                  for i in range(len(factors))]
    return cands + _terms_flipped(right)


def _wrong_derivatives(f, var, right) -> list:
    cands: list = []
    if f.is_polynomial(var):
        terms = sp.Add.make_args(sp.expand(f))
        # The power rule half applied: the power not lowered, or not brought down.
        cands.append(sum((sp.degree(t, var) * t for t in terms), sp.Integer(0)))
        cands.append(sum((t / var for t in terms if sp.degree(t, var) >= 1), sp.Integer(0)))
    cands += _terms_flipped(right)
    out: list = []
    for c in cands:
        if plain(c) != plain(right) and all(plain(c) != plain(o) for o in out) and _differs(c, right):
            out.append(c)
    return out


def _answers_text(values: list, var: str) -> str:
    return " or ".join(f"{var} = {plain(v)}" for v in values) if values else "no real solution"


def _ordered(values: list) -> list:
    values = list(dict.fromkeys(values))
    try:
        return sorted(values, key=float)
    except TypeError:
        return values


def _wrong_answers(g, var, roots: list) -> list[str]:
    right = _answers_text(roots, var.name)
    cands = [[-r for r in roots]]
    num = sp.fraction(sp.together(g))[0]
    if num.is_polynomial(var) and not num.free_symbols - {var}:
        const = sp.Poly(num, var).TC()
        if const:  # the constant's sign slipped
            flipped = sp.solveset(num - 2 * const, var, sp.S.Reals)
            if isinstance(flipped, sp.FiniteSet):
                cands.append(list(flipped))
    cands += [[2 * r if r != 0 else sp.Integer(1) for r in roots], [r + 1 for r in roots]]
    out: list[str] = []
    for c in cands:
        c = _ordered(c)
        text = _answers_text(c, var.name)
        if text != right and text not in out and all(len(plain(v)) <= MAX_ROOT_TEXT for v in c):
            out.append(text)
    return out


def _wrong_crossings(f, var, crosses: list, plot: dict) -> list[str]:
    xs = [_read(c["exact"]) for c in crosses]
    right = _crossings_text(xs, var.name)
    cands: list[list] = []
    num = sp.fraction(sp.together(f))[0]
    if num.is_polynomial(var) and num.free_symbols <= {var}:
        const = sp.Poly(num, var).TC()
        if const:  # the constant's sign slipped: x² − 4 read as x² + 4, or the other way
            flipped = sp.solveset(num - 2 * const, var, sp.S.Reals)
            if isinstance(flipped, sp.FiniteSet):
                cands.append([r for r in flipped if (x := _real(r)) is not None and plot["from"] <= x <= plot["to"]])
    cands.append([-x for x in xs])
    if plot["y_intercept"] is not None and xs:
        cands.append([_read(plot["y_intercept"]["exact"])])  # the y-intercept read as an x
    cands.append([x + 1 for x in xs])
    out: list[str] = [DOESNT_CROSS] if xs else []
    for c in cands:
        try:
            c = sorted(dict.fromkeys(c), key=_real)
        except TypeError:
            continue
        text = _crossings_text(c, var.name)
        if text != right and text not in out:
            out.append(text)
    return out[:WRONG_SHOWN]


def _wrong_points(turns: list) -> list[str]:
    right = " and ".join(t["text"] for t in turns)
    pts = [tuple(_read(e) for e in t["exact"]) for t in turns]
    out: list[str] = []
    for c in ([(y, x) for x, y in pts], [(x, -y) for x, y in pts], [(-x, y) for x, y in pts]):
        text = " and ".join(point_text(x, y) for x, y in c)
        if text != right and text not in out:
            out.append(text)
    return out[:WRONG_SHOWN]
