"""A card where a tile can't go: the terminal, a search, a Word document. They showed its JSON."""
import json
import random

import pytest

from primnox2.artifacts.export import parse
from primnox2.chat import turns
from primnox2.context.cards import Live, in_words

CARD = '{"title": "Dentist", "big": "Fri 10:00", "text": "Bring the form.", "rows": [["Where", "MG Road"]], "list": [{"text": "Pay", "done": true}, "Call"], "bars": [["Food", 8000, "₹8,000"]], "drawing": "health", "buttons": ["Move it"]}'
WORDS = "**Dentist: Fri 10:00**\n\nBring the form.\n\n- Where: MG Road\n- [x] Pay\n- Call\n- Food: ₹8,000"


def fence(body, name="cards"):
    return f"```{name}\n{body}\n```"


@pytest.mark.parametrize("wrote, means", [
    (fence(CARD), WORDS), (fence(CARD, "json"), WORDS), (fence(CARD, "card"), WORDS), (CARD, WORDS),
    (f"Here:\n\n{fence(CARD)}\n\nAnything else?", f"Here:\n\n{WORDS}\n\nAnything else?"),
    (f"```cards {CARD}\n```\nBye", WORDS + "\nBye"),                       # the JSON on the fence's line
    (f"```cards\n{CARD}```\nBye", WORDS + "\n\nBye"),                      # and the fence on the JSON's
    (fence('[{"title": "A"}, {"title": "B", "big": 7,}]'), "**A**\n\n**B: 7**"),
    (fence('{"title": "A"}\n{"title": "B"}'), "**A**\n\n**B**"),
    (fence('{"cards": [{"title": "A", "rows": {"From": "Vasco"}}]}'), "**A**\n\n- From: Vasco"),
    (fence("{'title': 'A', 'list': [{'item': 'x', 'checked': False}]}"), "**A**\n\n- [ ] x"),
    (fence('{"title": "A", "rows": [{"name": "Thali", "price": "₹960"}, "Tip: ₹50", ["Fry", 1, "₹540"]]}'),
     "**A**\n\n- Thali: ₹960\n- Tip: ₹50\n- Fry: 1 · ₹540"),
])
def test_a_card_is_read_as_its_words(wrote, means):
    assert in_words(wrote) == means


@pytest.mark.parametrize("left", [
    "", "No cards here.", "I like cards.", fence('{"title": "A"'), fence('{"name": "primnox", "title": "x"}', "json"),
    fence("print('cards')", "python"), fence('{"big": 1}', "json"), "[1, 2] cards", fence("cards"), fence("[]"), fence("7"),
])
def test_what_is_no_card_is_left_as_it_is(left):
    assert in_words(left) == left


def test_the_terminal_prints_a_card_once_it_is_whole_and_the_rest_as_it_comes():
    reply = f"Here `is` one:\n\n{fence(CARD)}\n\nAnd code:\n```python\nx = 1\n```\nBye ``"
    for seed in range(60):
        rng, live, said, at = random.Random(seed), Live(), [], 0
        while at < len(reply):
            n = rng.randint(1, 9)
            said.append(live.feed(reply[at:at + n]))
            at += n
        said.append(live.end())
        text = "".join(said)
        assert text.replace("\n\n\n", "\n\n") == in_words(reply).replace("\n\n\n", "\n\n"), seed
        assert not any('"title"' in s or "```cards" in s for s in said)
    live = Live()
    assert live.feed("Hello wor") == "Hello wor"                            # nothing held that needn't be
    assert live.feed("ld\n") == "ld\n"
    assert live.feed("```cards\n{") == "" and live.making
    assert live.end() == "```cards\n{"                                      # cut off: what there was


def test_a_saved_reply_becomes_a_document_with_its_words():
    blocks = parse(f"# Friday\n\n{fence(CARD)}")
    assert [b.kind for b in blocks] == ["heading", "para", "para", "list"]
    assert blocks[1].text == "**Dentist: Fri 10:00**" and "Where: MG Road" in blocks[3].items
    assert not any("drawing" in json.dumps(b.__dict__) for b in blocks)


def test_search_finds_what_a_card_says_and_not_how_it_is_written():
    def chat(title, reply):
        cid = turns.create_conversation(title)["id"]
        turns.complete(turns.create_turn(cid, "when is it")["turn_id"], reply)
        return cid

    a = chat("Zubin's teeth", fence(CARD.replace("Dentist", "Zorthodontist")))
    b = chat("The drawing board", fence(CARD.replace("Dentist", "Zorthodontist two")))
    hits = {h["id"]: h["snippet"] for h in turns.search_conversations("zorthodontist")}
    assert {a, b} == set(hits)
    assert '{"' not in hits[a] and "Fri 10:00" in hits[a]
    hits = {h["id"]: h["snippet"] for h in turns.search_conversations("drawing", limit=500)}
    assert a not in hits and hits[b] == ""                                  # by its title
    assert len(turns.search_conversations("zorthodontist", limit=1)) == 1


def test_so_does_a_search_of_code_sessions(tmp_path):
    from primnox2.coding import history, sessions

    cid = sessions.create(str(tmp_path))["id"]
    turns.complete(turns.create_turn(cid, "how did it go")["turn_id"], fence(CARD.replace("Dentist", "Quillwort tests")))
    [hit] = history.search("quillwort")
    assert hit["id"] == cid and "Quillwort tests: Fri 10:00" in hit["snippet"]
    assert not [h for h in history.search("drawing health") if h["id"] == cid]


def test_the_terminal_shows_a_reply_with_its_card_in_words(capsys):
    from types import SimpleNamespace

    from primnox2 import cli

    def run(pieces, final, end="turn.completed"):
        term = cli.Term(color=False, oneshot=True)
        f = cli.Follower(SimpleNamespace(term=term, verbose=False, show_thinking=False), "c", "t")
        for piece in pieces:
            f._event({"kind": "token", "conversation_id": "c", "turn_id": "t", "payload": {"text": piece}})
        assert end == "turn.completed"
        f._completed({"assistant_message": {"text": final}})
        return capsys.readouterr().out, f.r.text

    reply = f"Here:\n\n{fence(CARD)}\n\nSee you."
    whole = in_words(reply) + "\n"
    for pieces in ([reply], list(reply), [reply[:40]], [reply[:40], reply[40:90]], [], [reply[:-9]]):
        said, kept = run(pieces, reply)
        assert said == whole, pieces
        assert kept == reply                                                # what --json reports is what was written
    assert run(["Hello ", "there `x`"], "Hello there `x`")[0] == "Hello there `x`\n"
