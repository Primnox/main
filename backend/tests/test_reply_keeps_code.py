"""What hides Primnox's own tool calls from a reply leaves everything else in it alone (tools/runtime.py StreamFilter).

From 2026-12-17 to 2026-12-23 it took every `})` out of every reply, because that is how one of the call shapes it
hides ends. Nearly all code has one. The broken text was also what the model read back, so asked to put it right it
wrote the same again, and that was cut again."""
from __future__ import annotations

import random

import pytest

from primnox2.tools.registry import tool_names
from primnox2.tools.runtime import StreamFilter

CODE = {
    "python": 'body = json.dumps({"id": "evt_1", "type": "payment.succeeded"})\nresp = client.post("/x", headers={"X-Signature": sig})\nprint({k: v for k, v in d.items()})\n',
    "javascript": 'useEffect(() => {\n  fetch(url, { method: "POST", body: JSON.stringify({ a: 1 }) }).then((r) => { setData({ ...r }) })\n}, [])\napp.get("/", (req, res) => { res.json({ ok: true }) })\n',
    "jsx": "<Foo onChange={(e) => set({ ...s, name: e.target.value })} style={{ color: 'red' }} render={() => (<b>{x}</b>)} />\n",
    "css and html": "@media (max-width: 600px) { .a { color: red } }\n<div class=\"plan\"><p>tool</p></div>\n",
    "latex": r"The set $\{x \mid x \in f(\{1, 2\})\}$ and $\frac{a}{b}$.",
    "go and rust": 'http.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) { fmt.Fprint(w, T{1}) })\nlet v = vec.iter().map(|x| { x + 1 }).collect::<Vec<_>>();\n',
    "sentences": "Use `})` to close it. A smiley :-}) and ({}) too. </b> stays, <planet> stays, <toolbox> stays.",
    "shell": "awk '{ print $1 }' f | while read l; do (echo ${l}); done; echo $({ date; })\n",
}


def shown(text: str, cut) -> str:
    f, out, i = StreamFilter(), [], 0
    while i < len(text):
        n = cut()
        out.append(f.feed(text[i:i + n]))
        i += n
    return "".join(out) + f.flush()


@pytest.mark.parametrize("name", CODE)
@pytest.mark.parametrize("seed", range(4))
def test_code_comes_out_as_it_went_in(name, seed):
    """However the model's words are cut into pieces on the way."""
    rng = random.Random(seed)
    text = f"Here it is:\n\n```\n{CODE[name]}```\n\nThat is all."
    assert shown(text, lambda: rng.choice((1, 1, 2, 3, 5, 8, 40))) == text


@pytest.mark.parametrize("call", ['run_python({"code": "print(137 * 449)"})', '<tool name="run_python">\n{"code": "x"}\n</tool>', "<run_python>{\"code\": 1}</run_python>", "</tool>"])
def test_its_own_calls_are_still_hidden(call):
    assert "run_python" in tool_names()
    for n in (1, 3, 200):
        assert shown(f"Before. {call} After, with f({{}}).", lambda: n) == "Before.  After, with f({})."


def test_through_a_whole_turn_what_is_kept_is_what_was_written():
    """The same text is what the person sees, what is stored, and what the model reads back."""
    text = CODE["python"] + CODE["javascript"]
    f = StreamFilter()
    assert "".join(f.feed(c) for c in text) + f.flush() == text and text.count("})") > 4
