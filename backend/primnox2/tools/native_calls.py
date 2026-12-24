"""Tool calls written in a model's own trained syntax instead of Primnox's.

Primnox speaks a text protocol (`<tool name="x">{…}</tool>`) and never passes
`tools` to the provider. A model that drifts back to the template it was
trained on — Qwen's `<tool_call>`, Kimi's section tokens, Mistral's
`[TOOL_CALLS]`, Llama's bare JSON — names the right tool with the right
arguments and was read as prose: the turn ended with nothing done, which looks
from outside exactly like a model too weak to act.

Every form is anchored to a REGISTERED tool name, so prose cannot match by
accident. The forms with no markup of their own (bare JSON, a Python-style
call, ReAct) are accepted only as the whole reply or its end, where a model
that is calling stops; a model explaining a call keeps talking after it.
"""
from __future__ import annotations

import ast
import json
import re
from typing import Iterator

from .registry import get, tool_names

Found = tuple[int, int, str, dict]          # start, end, tool name, arguments

# For StreamFilter: each opener and what ends it. END never occurs, so a block
# opened by a marker with no closer of its own runs to the end of the reply.
END = "\x00"
_BARS = ("｜", "|")
STREAM_BLOCKS: dict[str, tuple[str, ...]] = {
    "<tool_call>": ("</tool_call>",),
    "<function_calls>": ("</function_calls>",),
    "<minimax:tool_call>": ("</minimax:tool_call>",),
    '<invoke name="': ("</invoke>",),
    "<|tool_calls_section_begin|>": ("<|tool_calls_section_end|>", END),
    "<|tool_call_begin|>": ("<|tool_call_end|>",),
    "[TOOL_CALLS]": (END,),
    "<|python_tag|>": ("<|eom_id|>", "<|eot_id|>", END),
    "<|tool_call|>": ("<|/tool_call|>", END),
    "<|tool_call_start|>": ("<|tool_call_end|>", END),
    "<|START_ACTION|>": ("<|END_ACTION|>", END),
    "<TOOLCALL>": ("</TOOLCALL>", END),
    "<|content_invoke_tool_json|>": ("<|end_message|>", END),
    "<seed:tool_call>": ("</seed:tool_call>",),
    "<function=": ("</function>",),
    "<|start|>assistant<|channel|>commentary to=": ("<|call|>", END),
    "<|channel|>commentary to=": ("<|call|>", END),
    "```tool_code": ("```",),
    **{f"<{b}tool▁calls▁begin{b}>": (f"<{b}tool▁calls▁end{b}>", END) for b in _BARS},
    **{f"<{b}tool▁call▁begin{b}>": (f"<{b}tool▁call▁end{b}>",) for b in _BARS},
}
# Closers that are markup wherever they appear. A fence is not: it closes every
# ordinary code block too.
BARE_CLOSERS = tuple(dict.fromkeys(
    c for closers in STREAM_BLOCKS.values() for c in closers if c not in (END, "```")))

_NAME = r"[A-Za-z_][\w.-]*"
_B, _S = r"[｜|]", r"[▁_]"
_DECODER = json.JSONDecoder(strict=False)
_STRICT = json.JSONDecoder()
_FENCE_OPEN = re.compile(r"\s*(```(?:json)?\s*)?")
_FENCE_CLOSE = re.compile(r"\s*```")

_TOOL_CALL = re.compile(r"<tool_call>(.*?)(</tool_call>|$)", re.S)
_QWEN_FUNCTION = re.compile(r"\s*<function=([^>\s]+)>(.*?)</function>\s*$", re.S)
_QWEN_PARAM = re.compile(r"<parameter=([^>\s]+)>(.*?)</parameter>", re.S)
_GLM_PAIR = re.compile(r"<arg_key>(.*?)</arg_key>\s*<arg_value>(.*?)</arg_value>", re.S)
_INVOKE = re.compile(r'<invoke\s+name="([^"]+)"\s*>(.*?)</invoke>', re.S)
_INVOKE_PARAM = re.compile(r'<parameter\s+name="([^"]+)"[^>]*>(.*?)</parameter>', re.S)
_KIMI = re.compile(rf"<\|tool_call_begin\|>\s*(?:functions\.)?({_NAME}?)(?::\d+)?\s*<\|tool_call_argument_begin\|>")
_KIMI_BARE = re.compile(r"(?<![\w.])functions\.([A-Za-z_][\w-]*):\d+\s*(?=\{)")
_KIMI_END = re.compile(r"\s*<\|tool_call_end\|>")
_DEEPSEEK = re.compile(rf"<{_B}tool{_S}call{_S}begin{_B}>\s*(?:function\s*<{_B}tool{_S}sep{_B}>\s*({_NAME})"
                       rf"|({_NAME})\s*<{_B}tool{_S}sep{_B}>)")
_DEEPSEEK_END = re.compile(rf"\s*<{_B}tool{_S}call{_S}end{_B}>")
_MISTRAL = re.compile(rf"\[TOOL_CALLS\]\s*(?:({_NAME})\s*(?:\[CALL_ID\]\s*\w+\s*)?\[ARGS\])?")
_JSON_MARKER = re.compile(r"<\|python_tag\|>|<\|tool_call(?:_start)?\|>|<\|START_ACTION\|>|<TOOLCALL>|\bAction:\s*(?=```)")
_JSON_MARKER_END = re.compile(r"\s*(?:<\|/tool_call\|>|<\|tool_call_end\|>|<\|END_ACTION\|>|</TOOLCALL>|<\|eom_id\|>|<\|eot_id\|>)")
# The same markers with Python written after them: Llama's built-in tools
# (`web_search.call(query="…")`) and LFM2's `[web_search(query="…")]`.
_PY_MARKER = re.compile(r"(?:<\|python_tag\|>|<\|tool_call_start\|>)\s*(?=[\[A-Za-z_])"
                        r"(.*?)\s*(?:<\|tool_call_end\|>|<\|eom_id\|>|<\|eot_id\|>|$)", re.S)
# `<function=name>` outside any <tool_call>: Llama 3's custom tools (JSON inside)
# and Seed-OSS (parameters inside).
_FUNCTION_TAG = re.compile(r"(?:<seed:tool_call>\s*)?<function=([^>\s]+)>(.*?)</function>(?:\s*</seed:tool_call>)?", re.S)
_SEED_END = re.compile(r"(?:\s*</seed:tool_call>)?")
# Inkling: the tool's name, then a marker, then the whole call as JSON (recorded
# 2026-12-17 from Inkling 2 Mini, with and without the opening marker).
# The marker is found first and the name in what stands before it: a pattern starting with the name tried every
# letter of the reply, and a page with a picture written into it as 100,000 letters held Python, and so the whole
# app, for four minutes.
_INKLING = re.compile(r"<\|content_invoke_tool_json\|>\s*(?=\{)")
_INKLING_NAME = re.compile(rf"(?:<\|message_model\|>\s*)?(?:({_NAME})\s*)?\Z")
_NAME_WITHIN = 200
_INKLING_END = re.compile(r"\s*<\|end_message\|>")
# A call with no markup as the LAST line of a reply that said something first.
_LAST_LINE = re.compile(r"^[ \t]*([\[{].*)\Z", re.S | re.M)
_HARMONY = re.compile(r"(?:<\|start\|>\s*assistant\s*)?(?:<\|channel\|>\s*\w+\s*)?"
                      r"to=functions\.([A-Za-z_][\w-]*)[^<{]*(?:<\|constrain\|>\s*\w+\s*)?<\|message\|>")
_HARMONY_END = re.compile(r"\s*<\|call\|>")
_REACT = re.compile(rf"^[ \t]*Action:[ \t]*({_NAME})[ \t]*\n[ \t]*Action Input:[ \t]*", re.M)
_TOOL_CODE = re.compile(r"```tool_code[ \t]*\n(.*?)\n?```", re.S)
_TRAILING_FENCE = re.compile(r"```(?:json|tool_call|tool)?[ \t]*\n((?:(?!```).)*?)\n?```\s*$", re.S)
# Markup with no arguments of its own, removed with the calls it wraps.
_WRAPPERS = re.compile(
    rf"</?(?:function_calls|minimax:tool_call)>|<\|tool_calls_section_(?:begin|end)\|>"
    rf"|<{_B}tool{_S}calls{_S}(?:begin|end){_B}>|<\|(?:eom_id|eot_id|call|end|message_model|end_message)\|>")

_NAME_KEYS = ("name", "tool_name", "tool", "function", "action", "recipient_name")
_ARG_KEYS = ("arguments", "parameters", "args", "input", "tool_input", "action_input", "params")
# Anything else in the object means it is data that mentions a tool — a list of
# tools with descriptions, say — not a call.
_CALL_KEYS = frozenset({*_NAME_KEYS, *_ARG_KEYS, "type", "id", "call_id", "tool_call_id", "index"})


def parse(text: str) -> dict | None:
    """The first native call in `text`, as {"name", "arguments"}, or None."""
    found = [f for f in (next(finder(text, set(tool_names())), None) for finder in _FINDERS) if f]
    if not found:
        return None
    _, _, name, arguments = min(found, key=lambda f: f[0])
    return {"name": name, "arguments": arguments}


def strip(text: str) -> str:
    """`text` without any native call or the markup around it."""
    text = text or ""
    names = set(tool_names())
    spans = sorted((f[0], f[1]) for finder in _FINDERS for f in finder(text, names))
    out, at = [], 0
    for start, end in spans:
        if start >= at:
            out.append(text[at:start])
            at = end
        elif end > at:
            at = end
    out.append(text[at:])
    return _WRAPPERS.sub("", "".join(out))


def closed_part(text: str, closer: str = "</") -> int:
    """How much of `text` can hold something with a closing tag: all of it up to the last one. A model going round in
    circles writes the opening one thousands of times, and each was looked for an end to the end of the reply."""
    last = text.rfind(closer)
    if last < 0:
        return 0
    end = text.find(">", last)
    return len(text) if end < 0 else end + 1


# ── finders: each yields every call of its form ─────────────────────────────
def _tool_call_blocks(text: str, names: set[str]) -> Iterator[Found]:
    """Hermes/Qwen JSON, Qwen3-Coder `<function=…>` and GLM `<arg_key>` bodies."""
    for m in _TOOL_CALL.finditer(text):
        body, closed = m.group(1).strip(), bool(m.group(2))
        call = None
        if body.startswith(("{", "[")):
            try:
                value = read_json(body) if not closed else read_json(body, at=0)[0]
            except json.JSONDecodeError:
                value = None          # cut off mid-JSON: running half a call is worse than none
            call = _from_json(value, names)
        elif (fn := _QWEN_FUNCTION.match(body)) and fn.group(1) in names:
            call = fn.group(1), {k: _typed(fn.group(1), k, v) for k, v in _QWEN_PARAM.findall(fn.group(2))}
        elif closed and (head := re.match(rf"\s*({_NAME})", body)) and head.group(1) in names:
            name, rest = head.group(1), body[head.end():].strip()
            if not rest:
                call = name, {}
            elif rest.startswith("{"):
                call = _from_args(name, rest)
            elif pairs := _GLM_PAIR.findall(rest):
                call = name, {k.strip(): _typed(name, k.strip(), v) for k, v in pairs}
        if call:
            yield m.start(), m.end(), *call


def _invokes(text: str, names: set[str]) -> Iterator[Found]:
    """Claude- and MiniMax-style `<invoke name="…"><parameter name="…">`."""
    for m in _INVOKE.finditer(text, 0, closed_part(text, "</invoke>")):
        name = m.group(1)
        if name not in names:
            continue
        params = _INVOKE_PARAM.findall(m.group(2))
        if params:
            yield m.start(), m.end(), name, {k: _typed(name, k, v) for k, v in params}
        elif call := (_from_args(name, m.group(2).strip()) if m.group(2).strip() else (name, {})):
            yield m.start(), m.end(), *call


def _json_after(pattern: re.Pattern, closer: "re.Pattern | None", ends_in: str = ""):
    """A marker naming the tool, followed by its JSON arguments."""
    def finder(text: str, names: set[str]) -> Iterator[Found]:
        for m in pattern.finditer(text, 0, closed_part(text, ends_in) if ends_in else len(text)):
            name = next((g for g in m.groups() if g), None)
            value, end = _json_at(text, m.end())
            if value is None:
                continue
            call = _from_args(name, value) if name else _from_json(value, names)
            if call and call[0] in names:
                if closer is not None and (c := closer.match(text, end)):
                    end = c.end()
                yield m.start(), end, *call
    return finder


def _react(text: str, names: set[str]) -> Iterator[Found]:
    for m in _REACT.finditer(text):
        name = m.group(1)
        if name not in names:
            continue
        value, end = _json_at(text, m.end())
        if value is None:
            key = _sole_string(name)
            raw = text[m.end():].split("\nObservation", 1)[0].strip()
            if key and raw:
                yield m.start(), len(text), name, {key: raw}
            continue
        if _ends_reply(text, end) and (call := _from_args(name, value)):
            yield m.start(), end, *call


def _tool_code(text: str, names: set[str]) -> Iterator[Found]:
    """Gemma's ```tool_code fence."""
    for m in _TOOL_CODE.finditer(text):
        if call := _pythonic(m.group(1), names):
            yield m.start(), m.end(), *call


def _python_marker(text: str, names: set[str]) -> Iterator[Found]:
    for m in _PY_MARKER.finditer(text):
        if call := _pythonic(m.group(1), names):
            yield m.start(), m.end(), *call


def _inkling(text: str, names: set[str]) -> Iterator[Found]:
    before = 0
    for m in _INKLING.finditer(text):
        head = _INKLING_NAME.search(text, max(before, m.start() - _NAME_WITHIN), m.start())
        before = m.end()
        value, end = _json_at(text, m.end())
        if value is None:
            continue
        name = head.group(1)
        call = _from_json(value, names) or (_from_args(name, value) if name in names else None)
        if call:
            if closed := _INKLING_END.match(text, end):
                end = closed.end()
            yield head.start(), end, *call


def _function_tags(text: str, names: set[str]) -> Iterator[Found]:
    last = text.rfind("</function>")
    # Up to the last closing tag, and the </seed:tool_call> that may come after it.
    ends = _SEED_END.match(text, last + len("</function>")).end() if last >= 0 else 0
    for m in _FUNCTION_TAG.finditer(text, 0, ends):
        name, body = _bare_name(m.group(1)), m.group(2).strip()
        if name not in names:
            continue
        if params := _QWEN_PARAM.findall(body):
            yield m.start(), m.end(), name, {k: _typed(name, k, v) for k, v in params}
        elif not body:
            yield m.start(), m.end(), name, {}
        elif isinstance(value := _loads(body), dict):
            yield m.start(), m.end(), name, value


# `web_search{"query": "…"}`, "remember(text: Is vegetarian, asked_by_user: true)", `remember("celíaca", null, true)`: Gemma 4
# E2B, the model Primnox suggests for a PC without a large graphics card, wrote 10 of 12 calls like this. Each was shown to
# the person as the answer, and nothing was saved or looked up (2026-12-24).
_LOOSE = re.compile(rf"[`*]*({_NAME})[`*]*\s*(?=[({{])")
_AROUND = "`*;. \t\n"


def _loosely(text: str, names: set[str]) -> Iterator[Found]:
    """A reply, or the last line of one, that is nothing but a tool's name and what goes into it, however it is put."""
    lines = text.rstrip()
    at = lines.rfind("\n") + 1
    for start in dict.fromkeys((len(text) - len(text.lstrip()), at)):
        m = _LOOSE.match(lines, start)
        if m is None or (name := _bare_name(m.group(1))) not in names or lines[:start].count("```") % 2:
            continue
        rest = lines[m.end():].rstrip(_AROUND)
        if rest.startswith("{"):
            value, end = _json_at(rest, 0)
            args = value if isinstance(value, dict) and not rest[end:].strip(_AROUND) else None
        else:
            args = _loose_args(name, rest[1:-1].strip()) if rest.endswith(")") else None
        if args is not None and _belong(name, args):
            yield start, len(text), name, args
            return


def _belong(name: str, args: dict) -> bool:
    """All that the tool must have, and nothing it doesn't know."""
    spec = get(name)
    return spec is not None and set(args) <= set(spec.parameters) and all(k in args for k, p in spec.parameters.items() if p.get("required"))


def _loose_args(name: str, inner: str) -> "dict | None":
    """What stands between the brackets: JSON, `key: value` with or without quotes, or the values alone in their order."""
    if not inner:
        return {}
    if inner.startswith("{"):
        value = _loads(inner)
        return value if isinstance(value, dict) else None
    if len(inner) > 2_000:                      # a model that is stuck, not a call somebody meant
        return None
    known = list(get(name).parameters)
    keys = list(re.finditer(rf"(?:^|,)\s*[`\"']?({'|'.join(map(re.escape, known))})[`\"']?\s*[:=]\s*", inner)) if known else []
    args: dict = {}
    first = inner[:keys[0].start()].strip() if keys else inner
    if first:
        try:
            values = [_literal(n) for n in ast.parse(f"[{first}]", mode="eval").body.elts]
        except (SyntaxError, ValueError, RecursionError, MemoryError, AttributeError):
            must = [k for k in known if get(name).parameters[k].get("required")]
            values = [first] if len(must) == 1 and known[0] == must[0] else None        # remember(Is vegetarian)
        if values is None or len(values) > len(known):
            return None
        args.update({k: v for k, v in zip(known, values) if v is not None})
    for i, m in enumerate(keys):
        raw = inner[m.end():keys[i + 1].start() if i + 1 < len(keys) else len(inner)].strip()
        if len(raw) > 1 and raw[0] == raw[-1] and raw[0] in "\"'`":
            raw = raw[1:-1]
        if raw.lower() not in ("null", "none", ""):
            args[m.group(1)] = _typed(name, m.group(1), raw.lower() if raw in ("True", "False") else raw)
    return args


def _last_line(text: str, names: set[str]) -> Iterator[Found]:
    """"I'll look that up." and then the bare call. Only to the very end: a model
    explaining what a call looks like goes on talking after it."""
    for m in _LAST_LINE.finditer(text):
        body = m.group(1).strip()
        if not text[:m.start()].strip() or text[:m.start()].count("```") % 2:
            continue
        if call := _from_json(_loads(body), names) or (body.startswith("[") and _pythonic(body, names)) or None:
            yield m.start(), len(text), *call
            return


def _whole_reply(text: str, names: set[str]) -> Iterator[Found]:
    """A reply that IS a call: bare or fenced JSON, or `[name(k=v)]`."""
    stripped = text.strip()
    start = len(text) - len(text.lstrip())
    if stripped.startswith(("{", "[")):
        call = _from_json(_loads(stripped), names) or _pythonic(stripped, names)
        if call:
            yield start, len(text), *call
            return
    if re.match(rf"{_NAME}\s*\(", stripped) and (call := _pythonic(stripped, names)):
        yield start, len(text), *call
        return
    fence = _TRAILING_FENCE.search(text)
    if fence and (call := _from_json(_loads(fence.group(1)), names)):
        yield fence.start(), len(text), *call


_FINDERS = (
    _tool_call_blocks,
    _invokes,
    _json_after(_KIMI, _KIMI_END),
    _json_after(_KIMI_BARE, _KIMI_END),
    _json_after(_DEEPSEEK, _DEEPSEEK_END),
    _json_after(_MISTRAL, None),
    _json_after(_JSON_MARKER, _JSON_MARKER_END),
    _json_after(_HARMONY, _HARMONY_END, "<|message|>"),
    _react,
    _tool_code,
    _python_marker,
    _function_tags,
    _inkling,
    _whole_reply,
    _last_line,
    _loosely,
)


# ── helpers ──────────────────────────────────────────────────────────────────
def read_json(raw: str, strict: bool = False, at: "int | None" = None):
    """json.loads (or, from `at`, the value there and where it ends) that fails in one way only.

    A model stuck on "[" or "{" nests thousands deep and one stuck on a digit writes a number Python won't
    read; those raised RecursionError and ValueError, past every reader here, and the whole reply was lost."""
    try:
        decoder = _DECODER if not strict else _STRICT
        return decoder.decode(raw) if at is None else decoder.raw_decode(raw, at)
    except json.JSONDecodeError:
        raise
    except (RecursionError, MemoryError, ValueError) as exc:
        raise json.JSONDecodeError("Nested too deep, or a number too long", raw[:200], 0) from exc


def _loads(raw: str):
    try:
        return read_json(raw)
    except json.JSONDecodeError:
        return None


def _json_at(text: str, i: int):
    """The JSON value at text[i], skipping whitespace and a ```json fence, and where it ends."""
    opened = _FENCE_OPEN.match(text, i)
    try:
        value, end = read_json(text, at=opened.end())
    except json.JSONDecodeError:
        return None, i
    if opened.group(1) and (closed := _FENCE_CLOSE.match(text, end)):
        end = closed.end()
    return value, end


def _ends_reply(text: str, end: int) -> bool:
    rest = text[end:].strip()
    return not rest or rest.startswith("Observation")


def _from_json(value, names: set[str]) -> "tuple[str, dict] | None":
    """A call from the JSON shapes models use: {"name", "arguments"} and its synonyms,
    OpenAI's {"type": "function", "function": {…}}, or a list of either."""
    if isinstance(value, list):
        value = value[0] if value else None
    if not isinstance(value, dict):
        return None
    if isinstance(value.get("tool_calls"), list) and set(value) <= {"tool_calls", "role", "content"}:
        return _from_json(value["tool_calls"], names)
    if isinstance(value.get("function"), dict):
        return _from_json(value["function"], names)
    name = next((value[k] for k in _NAME_KEYS if isinstance(value.get(k), str)), None)
    name = _bare_name(name) if name else None
    if name not in names or not set(value) <= _CALL_KEYS:
        return None
    args = next((value[k] for k in _ARG_KEYS if k in value), {})
    return _from_args(name, args)


def _from_args(name: str, args) -> "tuple[str, dict] | None":
    name = _bare_name(name)
    if isinstance(args, str):
        parsed = _loads(args)
        if isinstance(parsed, dict):
            args = parsed
        elif key := _sole_string(name):
            args = {key: args}
    if args is None:
        args = {}
    return (name, args) if isinstance(args, dict) else None


def _bare_name(name: str) -> str:
    for prefix in ("functions.", "default_api."):
        if name.startswith(prefix):
            return name[len(prefix):]
    return name


def _typed(name: str, key: str, raw: str):
    """A parameter given as text, converted the way the tool's schema expects."""
    raw = raw[1:] if raw.startswith("\n") else raw
    raw = raw[:-1] if raw.endswith("\n") else raw
    spec = get(name)
    if spec is not None and (spec.parameters.get(key) or {}).get("type", "string") == "string":
        return raw
    value = raw.strip()
    parsed = _loads(value)
    return parsed if parsed is not None or value == "null" else value


def _sole_string(name: str) -> str | None:
    from .runtime import _sole_string_parameter
    return _sole_string_parameter(name)


_JSON_WORDS = {"true": True, "false": False, "null": None}


def _literal(node: ast.AST):
    if isinstance(node, ast.Name) and node.id in _JSON_WORDS:
        return _JSON_WORDS[node.id]
    return ast.literal_eval(node)


def _pythonic(src: str, names: set[str]) -> "tuple[str, dict] | None":
    """`name(k=v)`, `[name(k=v)]` or `print(default_api.name(k=v))`, read without running it."""
    try:
        node = ast.parse(src.strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError):      # "[1] [1] [1]…" and "----…" nest too deep
        return None
    if isinstance(node, ast.List) and node.elts:
        node = node.elts[0]
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print"
            and len(node.args) == 1):
        node = node.args[0]
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
    if name == "call" and isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        name = func.value.id                     # Llama's `web_search.call(…)`
    if name not in names:
        return None
    try:
        args = {kw.arg: _literal(kw.value) for kw in node.keywords if kw.arg}
        if node.args:
            key = _sole_string(name)
            if len(node.args) != 1 or not key:
                return None
            args[key] = _literal(node.args[0])
    except (ValueError, TypeError, SyntaxError):
        return None
    return name, args
