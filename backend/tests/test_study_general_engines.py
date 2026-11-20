"""The general engines: diagram (parts and arrows) and sequence (who sends
what to whom). The model supplies their content; these tests guard what code
promises about it: the structure stays consistent, the layout is tidy and
the same every time, and every prediction has exactly one right answer.
"""
from __future__ import annotations

import pytest

from primnox2.study import engines, layout, prompts, service, shapes, skeleton, validate
from primnox2.study.engines import EngineError


def _diagram_ops(*ops):
    return [(op, args) for op, args in ops]


CPU = _diagram_ops(
    ("add", {"id": "cpu", "label": "CPU"}),
    ("add", {"id": "cache", "label": "Cache"}),
    ("connect", {"from": "cpu", "to": "cache", "label": "asks first"}),
    ("add", {"id": "ram", "label": "Main memory"}),
    ("connect", {"from": "cache", "to": "ram", "label": "on a miss"}),
    ("add", {"id": "disk", "label": "Disk"}),
    ("connect", {"from": "ram", "to": "disk", "label": "page fault"}),
)

TCP = [("send", {"from": "Client", "to": "Server", "message": "SYN"}),
       ("send", {"from": "Server", "to": "Client", "message": "SYN-ACK"}),
       ("send", {"from": "Client", "to": "Server", "message": "ACK"}),
       ("send", {"from": "Client", "to": "Server", "message": "GET /"}),
       ("send", {"from": "Server", "to": "Client", "message": "200 OK"})]


# ── diagram engine ───────────────────────────────────────────────────────────
def test_a_diagram_grows_a_part_or_an_arrow_per_step():
    steps = engines.run("diagram", CPU)
    assert [s.kind for s in steps] == ["add", "add", "connect", "add", "connect", "add", "connect"]
    assert steps[2].event == "CPU → Cache: asks first."
    assert steps[2].changed == ("d:cpu", "d:cache")
    assert [p["id"] for p in steps[-1].state["parts"]] == ["cpu", "cache", "ram", "disk"]


@pytest.mark.parametrize("ops, says", [
    ([("add", {"id": "CPU", "label": "CPU"})], "lower-case"),
    ([("add", {"id": "cpu", "label": ""})], "needs a label"),
    ([("add", {"id": "cpu", "label": "x" * 30})], "24 or fewer"),
    ([("add", {"id": "cpu", "label": "CPU"}), ("add", {"id": "cpu", "label": "Again"})], "already a part"),
    ([("add", {"id": "cpu", "label": "CPU"}), ("connect", {"from": "cpu", "to": "ram"})], "added before it"),
    ([("add", {"id": "cpu", "label": "CPU"}), ("connect", {"from": "cpu", "to": "cpu"})], "two different parts"),
    ([("add", {"id": "a", "label": "A"}), ("add", {"id": "b", "label": "B"}),
      ("connect", {"from": "a", "to": "b"}), ("connect", {"from": "a", "to": "b"})], "already an arrow"),
    ([("add", {"id": "a", "label": "A"}), ("add", {"id": "b", "label": "B"}),
      ("connect", {"from": "a", "to": "b", "via": "c"})], "takes from, to and label"),
])
def test_a_bad_diagram_op_is_an_error_value_that_says_what_to_do(ops, says):
    result = engines.run("diagram", ops)
    assert isinstance(result, EngineError)
    assert says in result.message


def test_a_diagram_reads_left_to_right_with_each_part_level_with_what_points_at_it():
    objects, links = layout.engine_scene("diagram", engines.run("diagram", CPU)[-1].state)
    x = {o.id: o.x for o in objects}
    assert x["d:cpu"] < x["d:cache"] < x["d:ram"] < x["d:disk"]
    y = {o.id: o.y for o in objects}
    assert len(set(y.values())) == 1  # a chain is one row
    assert [(l.src, l.dst, l.directed) for l in links][0] == ("d:cpu", "d:cache", True)
    assert [l.tone for l in links] == ["", "", "now"]  # the arrow this step added


def test_a_loop_back_doesnt_tangle_the_ranks():
    ops = _diagram_ops(("add", {"id": "ready", "label": "Ready"}), ("add", {"id": "running", "label": "Running"}),
                       ("add", {"id": "blocked", "label": "Blocked"}),
                       ("connect", {"from": "ready", "to": "running", "label": "scheduled"}),
                       ("connect", {"from": "running", "to": "blocked", "label": "waits"}),
                       ("connect", {"from": "blocked", "to": "ready", "label": "done"}),
                       ("connect", {"from": "running", "to": "ready", "label": "time up"}))
    objects, links = layout.engine_scene("diagram", engines.run("diagram", ops)[-1].state)
    x = {o.id: o.x for o in objects}
    assert x["d:ready"] < x["d:running"] < x["d:blocked"]
    assert len(links) == 4  # the loops are still drawn


def test_parts_never_overlap_and_arrow_labels_get_room():
    objects, _ = layout.engine_scene("diagram", engines.run("diagram", CPU)[-1].state)
    for a in objects:
        for b in objects:
            if a.id < b.id:
                assert a.x + a.w <= b.x or b.x + b.w <= a.x or a.y + a.h <= b.y or b.y + b.h <= a.y
    by_x = sorted(objects, key=lambda o: o.x)
    gap = by_x[1].x - (by_x[0].x + by_x[0].w)
    assert gap >= len("asks first") * layout.LINK_LABEL_CHAR_W


def test_a_branching_diagram_stacks_a_column_and_centres_the_shorter_one():
    ops = _diagram_ops(("add", {"id": "app", "label": "App"}), ("add", {"id": "db", "label": "Database"}),
                       ("add", {"id": "cache", "label": "Cache"}),
                       ("connect", {"from": "app", "to": "db"}), ("connect", {"from": "app", "to": "cache"}))
    objects, _ = layout.engine_scene("diagram", engines.run("diagram", ops)[-1].state)
    o = {p.id: p for p in objects}
    assert o["d:db"].x == pytest.approx(o["d:cache"].x, abs=60)
    assert o["d:db"].y != o["d:cache"].y
    mid = (o["d:db"].y + o["d:cache"].y) / 2
    assert o["d:app"].y == pytest.approx(mid)


# ── sequence engine ──────────────────────────────────────────────────────────
def test_a_sequence_sends_one_message_per_step():
    steps = engines.run("sequence", TCP, actors=["Client", "Server"])
    assert [s.data["message"] for s in steps] == ["SYN", "SYN-ACK", "ACK", "GET /", "200 OK"]
    assert steps[1].event == "Server sends SYN-ACK to Client."


@pytest.mark.parametrize("actors, ops, says", [
    (["Client"], [], "at least two actors"),
    (["A", "B", "C", "D", "E"], [], "at most 4"),
    (["A", "A"], [], "unique"),
    (["Client", "Server"], [("send", {"from": "Client", "to": "Proxy", "message": "hi"})], "one of the actors"),
    (["Client", "Server"], [("send", {"from": "Client", "to": "Client", "message": "hi"})], "another"),
    (["Client", "Server"], [("send", {"from": "Client", "to": "Server", "message": ""})], "needs a message"),
    (["Client", "Server"], [("send", {"from": "Client", "to": "Server", "message": "x" * 40})], "28"),
])
def test_a_bad_sequence_is_an_error_value(actors, ops, says):
    result = engines.run("sequence", ops, actors=actors)
    assert isinstance(result, EngineError)
    assert says in result.message


def test_a_sequence_puts_each_message_on_its_own_row_between_the_lifelines():
    state = engines.run("sequence", TCP, actors=["Client", "Server"])[-1].state
    objects, links = layout.engine_scene("sequence", state)
    o = {p.id: p for p in objects}
    client = o["s:Client"].x + o["s:Client"].w / 2
    server = o["s:Server"].x + o["s:Server"].w / 2
    assert o["l:Client"].x == client and o["l:Server"].x == server
    rows = [o[f"m{k}:a"].y for k in range(5)]
    assert rows == sorted(rows) and len(set(rows)) == 5
    assert o["m1:a"].x == server and o["m1:b"].x == client  # the reply goes back
    assert o["l:Client"].y + o["l:Client"].h > rows[-1]  # lifelines reach the last message
    assert [l.label for l in links] == ["SYN", "SYN-ACK", "ACK", "GET /", "200 OK"]
    assert [l.tone for l in links][-1] == "now" and links[0].tone == ""


# ── lessons built on them ────────────────────────────────────────────────────
def _plan(engine: dict) -> dict:
    return skeleton.build(engine["name"], engine, beat_goals=[], level="beginner", title="t",
                          concepts=[], max_beats=14, max_words=40)


def _engine(name, ops, **params):
    return {"name": name, "params": params, "ops": [{"op": o, "args": a} for o, a in ops]}


@pytest.mark.parametrize("engine", [_engine("diagram", CPU), _engine("sequence", TCP, actors=["Client", "Server"])])
def test_a_general_lesson_validates_and_lays_out(engine):
    plan = _plan(engine)
    report = validate.validate(plan)
    assert report.ok, report.findings
    frames = layout.lay_out(report)
    assert len(frames) == len(plan["beats"])
    lesson = service.assemble(plan)
    assert lesson["beats"] and all(b["frames"] for b in lesson["beats"])


def test_diagram_beats_show_parts_then_ask_where_the_arrow_goes():
    plan = _plan(_engine("diagram", CPU))
    steps = engines.run("diagram", CPU)
    kinds = [[steps[i].kind for i in range(b["steps"][0], b["steps"][1] + 1)] for b in plan["beats"]]
    # With only one other part on screen the answer would be given away, so
    # the first arrow isn't asked about — and, unasked, it stays in the beat
    # with its parts rather than being a step of its own. The first real
    # choice is asked, and its arrow is the next beat's reveal.
    assert kinds[0] == ["add", "add", "connect"]
    assert plan["beats"][0]["predict"] is None
    assert kinds[1] == ["add"] and kinds[2] == ["connect"]
    ask = next(b["predict"] for b in plan["beats"] if b["predict"])
    assert ask["question"] == "What does Cache connect to next? (the arrow says “on a miss”)"
    assert ask["choices"][ask["answer"]]["text"] == "Main memory"
    assert len(ask["choices"]) >= 2


def test_sequence_predictions_ask_who_speaks_next_and_are_capped():
    plan = _plan(_engine("sequence", TCP, actors=["Client", "Server"]))
    asks = [b["predict"] for b in plan["beats"] if b["predict"]]
    assert 1 <= len(asks) <= 3
    for b, nxt in zip(plan["beats"], plan["beats"][1:]):
        if b["predict"]:
            sender = engines.run("sequence", TCP, actors=["Client", "Server"])[nxt["steps"][0]].data["from"]
            assert b["predict"]["choices"][b["predict"]["answer"]]["text"] == sender


def test_the_model_may_not_redraw_a_part_as_a_box():
    plan = _plan(_engine("diagram", CPU))
    plan["beats"][1]["draw"] = [{"id": "note", "shape": "box", "text": "Cache"}]
    report = validate.validate(plan)
    assert not report.ok
    assert any("already draws" in f.message for f in report.findings)


def test_engine_ids_cover_the_new_shapes():
    for oid in ("d:cpu", "s:Client", "l:Server", "m3:a", "m0:b"):
        assert shapes.ENGINE_ID.match(oid)
    assert not shapes.LIBRARY_ID.match("d:cpu")


def test_the_outline_prompt_offers_the_general_engines():
    system = prompts.outline_messages("TCP handshake", level="beginner", brief=None, sources=None,
                                      max_objects=12, max_beats=8)[0]["content"]
    assert "diagram:" in system and "sequence:" in system
    assert "about computer science" not in system


# ── what the model writes, tidied before it runs ─────────────────────────────
def test_a_diagram_written_boxes_first_is_regrown_box_by_arrow():
    from primnox2.study.engines.diagram import grow_order
    ops = [{"op": "add", "args": {"id": i, "label": i.title()}} for i in ("new", "ready", "running", "lonely")]
    ops += [{"op": "connect", "args": {"from": "new", "to": "ready"}},
            {"op": "connect", "args": {"from": "ready", "to": "running"}}]
    grown = grow_order(ops)
    assert [(o["op"], o["args"].get("id") or o["args"]["to"]) for o in grown] == [
        ("add", "lonely"), ("add", "new"), ("add", "ready"), ("connect", "ready"),
        ("add", "running"), ("connect", "running")]
    before = engines.run("diagram", [(o["op"], o["args"]) for o in ops])[-1].state
    after = engines.run("diagram", [(o["op"], o["args"]) for o in grown])[-1].state
    assert sorted(p["id"] for p in before["parts"]) == sorted(p["id"] for p in after["parts"])
    assert before["links"] == after["links"]


def test_a_diagram_with_no_arrows_goes_back_to_the_model():
    from primnox2.study.generate import _check_engine
    raw = {"name": "diagram", "params": {}, "ops": [{"op": "add", "args": {"id": "cpu", "label": "CPU"}},
                                                    {"op": "add", "args": {"id": "ram", "label": "RAM"}}]}
    engine, problem = _check_engine(raw, 40)
    assert engine is None and "needs arrows" in problem
    raw["ops"].append({"op": "connect", "args": {"from": "cpu", "to": "ram", "label": "reads"}})
    engine, problem = _check_engine(raw, 40)
    assert problem is None and [o["op"] for o in engine["ops"]] == ["add", "add", "connect"]


def test_a_long_part_label_wraps_to_a_taller_box_not_a_wider_one():
    assert layout.part_lines("CPU") == ["CPU"]
    assert layout.part_lines("Carbon Dioxide (CO2)") == ["Carbon", "Dioxide (CO2)"]  # the narrowest split
    ops = [("add", {"id": "co2", "label": "Carbon Dioxide (CO2)"}), ("add", {"id": "leaf", "label": "Leaf"}),
           ("connect", {"from": "co2", "to": "leaf"})]
    objects, _ = layout.engine_scene("diagram", engines.run("diagram", ops)[-1].state)
    co2 = next(o for o in objects if o.id == "d:co2")
    assert co2.w < len("Carbon Dioxide (CO2)") * layout.PART_CHAR_W
    assert co2.h > shapes.SHAPES["part"].size[1]


def test_narration_on_a_diagram_adds_no_notes_beside_it():
    from primnox2.study.generate import _merge
    msgs = prompts.narration_messages(title="t", level="beginner", brief=None, goal="", steps=["Add CPU."],
                                      drawn=["d:cpu"], sources=None, max_words=40, can_draw=False)
    assert "leave draw and connect empty" in msgs[0]["content"]
    beat = {"say": "x", "draw": [], "connect": [], "highlight": [], "sources": [], "defines": []}
    merged = _merge(beat, {"say": "The CPU asks first.", "draw": [{"id": "n", "shape": "label", "text": "fast"}],
                           "connect": [], "highlight": ["d:cpu"]}, can_draw=False)
    assert merged["draw"] == [] and merged["highlight"] == ["d:cpu"] and merged["say"] == "The CPU asks first."


def test_each_caption_is_told_what_earlier_ones_said():
    msgs = prompts.narration_messages(title="t", level="beginner", brief=None, goal="", steps=["Add Leaf."],
                                      drawn=[], sources=None, max_words=40, can_draw=False,
                                      earlier=["One.", "Two.", "Three.", "Four."])
    user = msgs[1]["content"]
    assert "don't repeat it" in user and "Four." in user and "One." not in user  # the last three
    first = prompts.narration_messages(title="t", level="beginner", brief=None, goal="", steps=[],
                                       drawn=[], sources=None, max_words=40, earlier=[])
    assert "Earlier beats" not in first[1]["content"]


def test_a_long_exchange_shows_its_latest_messages_and_says_how_many_came_before():
    sends = [("send", {"from": "Browser" if k % 2 == 0 else "Server", "to": "Server" if k % 2 == 0 else "Browser",
                       "message": f"message {k}"}) for k in range(8)]
    objects, links = layout.engine_scene("sequence", engines.run("sequence", sends, actors=["Browser", "Server"])[-1].state)
    assert [l.label for l in links] == [f"message {k}" for k in range(3, 8)]
    assert next(o.text for o in objects if o.id == "l:earlier") == "↑ 3 earlier"
    assert links[-1].tone == "now"


def test_actors_are_spaced_by_the_messages_between_them():
    sends = [("send", {"from": "A", "to": "B", "message": "a long message for b here"}),
             ("send", {"from": "B", "to": "C", "message": "hi"})]
    objects, _ = layout.engine_scene("sequence", engines.run("sequence", sends, actors=["A", "B", "C"])[-1].state)
    x = {o.id: o.x + o.w / 2 for o in objects if o.shape == "actor"}
    assert x["s:B"] - x["s:A"] > x["s:C"] - x["s:B"]
    boxes = sorted((o for o in objects if o.shape == "actor"), key=lambda o: o.x)
    assert all(a.x + a.w <= b.x for a, b in zip(boxes, boxes[1:]))


# Live run, 2026-11-20: photosynthesis steps 3, 4 and 5 all said carbon dioxide
# is "the third/last ingredient"; WW1 steps 3 and 5 said the same thing. A
# diagram's captions are all the model's words, so a repeat is padding.
def test_a_diagram_caption_that_repeats_an_earlier_one_is_refused():
    plan = _plan(_engine("diagram", CPU))
    assert len(plan["beats"]) >= 2
    plan["beats"][0]["say"] = "Carbon dioxide from the air is the third ingredient the leaf needs."
    plan["beats"][1]["say"] = "Carbon dioxide from the air is the last ingredient the leaf needs."
    report = validate.validate(plan)
    assert any(f.rule == "narration" and "repeats" in f.message and f.beat == 2
               for f in report.findings), report.findings


def test_captions_on_one_subject_that_say_new_things_pass():
    plan = _plan(_engine("diagram", CPU))
    plan["beats"][0]["say"] = "The CPU asks the cache first, because the cache is small and very fast."
    plan["beats"][1]["say"] = "On a miss the request goes on to main memory, which is larger but slower."
    assert not [f for f in validate.validate(plan).findings if "repeats" in f.message]


# Live run, 2026-11-20: WW1 and photosynthesis were ten steps in pairs — a
# cause, then its arrow — and the arrow step repeated the cause's caption.
def test_a_long_diagram_is_a_step_per_part_not_two():
    parts = ["alliances", "militarism", "empires", "nationalism", "assassination", "war"]
    ops = [("add", {"id": parts[0], "label": parts[0].title()})]
    for prev, part in zip(parts, parts[1:]):
        ops += [("add", {"id": part, "label": part.title()}),
                ("connect", {"from": prev, "to": part, "label": "leads to"})]
    plan = _plan(_engine("diagram", _diagram_ops(*ops)))
    asked = sum(1 for b in plan["beats"] if b["predict"])
    assert asked <= 3
    assert len(plan["beats"]) <= len(parts) + asked, [b["say"] for b in plan["beats"]]
    assert validate.validate(plan).ok


def test_a_repeated_caption_is_caught_in_hindi_too():
    plan = _plan(_engine("diagram", CPU))
    plan["beats"][0]["say"] = "कार्बन डाइऑक्साइड हवा से पत्ती के छोटे छिद्रों के रास्ते अंदर जाती है।"
    plan["beats"][1]["say"] = "कार्बन डाइऑक्साइड हवा से पत्ती के छिद्रों के रास्ते अंदर जाती है।"
    assert any("repeats" in f.message for f in validate.validate(plan).findings)
