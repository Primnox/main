"""Layout and timing (plan tasks 8-9).

Layout is computed here, not in the renderer, so "the same plan always draws
the same picture" is a property of a pure function that can be tested, rather
than of whatever a browser happens to do.
"""
from __future__ import annotations

import random

import pytest

from primnox2.study import engines, layout, timing, validate
from study_fixtures import good_plan, page_text


def _overlaps(a, b, pad=0):
    return not (a.x + a.w + pad <= b.x or b.x + b.w + pad <= a.x
                or a.y + a.h + pad <= b.y or b.y + b.h + pad <= a.y)


def _assert_no_overlap(objects):
    boxes = [o for o in objects if o.w and o.h]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert not _overlaps(a, b), f"{a.id} overlaps {b.id}"


# ── engine layouts ───────────────────────────────────────────────────────────
def test_a_tree_is_laid_out_in_key_order_left_to_right_and_by_depth():
    state = engines.run("avl", [("insert", {"key": k}) for k in (20, 10, 30, 5)])[-1].state
    objs, links = layout.engine_scene("avl", state)
    nodes = {o.id: o for o in objs}
    assert nodes["n5"].x < nodes["n10"].x < nodes["n20"].x < nodes["n30"].x
    assert nodes["n20"].y < nodes["n10"].y < nodes["n5"].y
    assert {(l.src, l.dst) for l in links} == {("n20", "n10"), ("n20", "n30"), ("n10", "n5")}


@pytest.mark.parametrize("seed", range(20))
def test_tree_nodes_never_overlap(seed):
    rng = random.Random(seed)
    keys = rng.sample(range(200), rng.randint(1, 40))
    state = engines.run("avl", [("insert", {"key": k}) for k in keys])[-1].state
    objs, _ = layout.engine_scene("avl", state)
    _assert_no_overlap(objs)


def test_the_same_state_always_gives_the_same_scene():
    state = engines.run("avl", [("insert", {"key": k}) for k in (3, 1, 2)])[-1].state
    assert layout.engine_scene("avl", state) == layout.engine_scene("avl", state)


def test_a_long_array_is_windowed_with_an_ellipsis():
    objs, _ = layout.engine_scene("sorting", {"array": list(range(1000))}, max_array_shown=20)
    ids = {o.id for o in objs}
    assert len(objs) <= 21 and "ellipsis" in ids
    assert "i0" in ids and "i999" in ids
    _assert_no_overlap(objs)


def test_search_pointers_sit_under_their_cells():
    state = {"array": [1, 3, 5, 7, 9], "lo": 0, "hi": 4, "mid": 2}
    objs, _ = layout.engine_scene("search", state)
    by_id = {o.id: o for o in objs}
    for name, idx in (("lo", 0), ("mid", 2), ("hi", 4)):
        cell, ptr = by_id[f"i{idx}"], by_id[f"p:{name}"]
        assert abs((ptr.x + ptr.w / 2) - (cell.x + cell.w / 2)) < 1 and ptr.y > cell.y


def test_pointers_sharing_a_cell_do_not_overlap():
    objs, _ = layout.engine_scene("search", {"array": [4], "lo": 0, "hi": 0, "mid": 0})
    _assert_no_overlap(objs)


def test_a_stack_grows_upward_and_a_queue_grows_right():
    stack, _ = layout.engine_scene("linear", {"kind": "stack", "items": [1, 2, 3]})
    queue, _ = layout.engine_scene("linear", {"kind": "queue", "items": [1, 2, 3]})
    s = {o.id: o for o in stack}
    q = {o.id: o for o in queue}
    assert s["i2"].y < s["i1"].y < s["i0"].y
    assert q["i0"].x < q["i1"].x < q["i2"].x


def test_a_graph_is_layered_by_distance_from_its_first_node():
    state = engines.get("graph").initial(nodes=["a", "b", "c", "d"],
                                         edges=[["a", "b"], ["a", "c"], ["c", "d"]])
    objs, links = layout.engine_scene("graph", state)
    by_id = {o.id: o for o in objs}
    assert by_id["v:a"].y < by_id["v:b"].y == by_id["v:c"].y < by_id["v:d"].y
    assert len(links) == 3
    _assert_no_overlap(objs)


# ── library placement and whole-plan scenes ─────────────────────────────────
def test_a_library_item_near_an_engine_object_is_placed_beside_it_without_overlap():
    report = validate.validate(good_plan(), page_text=page_text)
    scenes = layout.lay_out(report)
    first = scenes[0][-1]
    by_id = {o.id: o for o in first.objects}
    note, n10 = by_id["note"], by_id["n10"]
    assert abs(note.x - n10.x) + abs(note.y - n10.y) < 600
    _assert_no_overlap(first.objects)


def test_lay_out_gives_one_frame_per_step_and_draws_the_beats_note():
    report = validate.validate(good_plan(), page_text=page_text)
    scenes = layout.lay_out(report)
    assert [len(frames) for frames in scenes] == [3, 1, 1]
    assert all("note" in {o.id for o in frame.objects} for frame in scenes[0])
    rotated = {o.id: o for o in scenes[2][0].objects}
    assert rotated["n20"].y < rotated["n10"].y, "the rotation did not move 20 up"


def test_every_frame_of_a_plan_is_overlap_free():
    report = validate.validate(good_plan(), page_text=page_text)
    for frames in layout.lay_out(report):
        for frame in frames:
            _assert_no_overlap(frame.objects)


def test_a_no_engine_beat_still_gets_a_frame():
    plan = {"schema_version": 1, "title": "Hashing", "level": "beginner", "concepts": [],
            "engine": None,
            "beats": [{"steps": None, "say": "A key maps to a slot.",
                       "draw": [{"id": "key", "shape": "box", "text": "key"},
                                {"id": "slot", "shape": "box", "text": "slot 3"}],
                       "connect": [{"from": "key", "to": "slot", "label": "hash"}],
                       "highlight": [], "sources": [], "predict": None, "defines": []}]}
    scenes = layout.lay_out(validate.validate(plan))
    assert len(scenes) == 1 and len(scenes[0]) == 1
    frame = scenes[0][0]
    assert {o.id for o in frame.objects} == {"key", "slot"}
    assert [(l.src, l.dst) for l in frame.links] == [("key", "slot")]
    _assert_no_overlap(frame.objects)


def test_frames_serialise_to_plain_json():
    import json
    report = validate.validate(good_plan(), page_text=page_text)
    json.dumps([[f.to_dict() for f in frames] for frames in layout.lay_out(report)])


# ── timing ───────────────────────────────────────────────────────────────────
def test_a_longer_caption_gets_more_time():
    short, long_ = timing.beat_durations(["Insert 30.", " ".join(["word"] * 30)], wpm=150)
    assert long_ > short


def test_a_beat_never_flashes_by():
    (d,) = timing.beat_durations(["Hi."], wpm=150, min_s=2.0)
    assert d == 2.0


def test_supplied_word_timings_override_the_estimate():
    (d,) = timing.beat_durations(["Insert thirty now."], wpm=150, word_timings=[[0.0, 0.4, 3.9]])
    assert d == pytest.approx(3.9 + timing.TAIL_S)


def test_steps_inside_a_beat_share_its_time_in_order():
    offsets = timing.step_offsets(6.0, 3)
    assert offsets == [0.0, 2.0, 4.0]


# ── highlights come from the engine ──────────────────────────────────────────
def _skeleton_frames(engine_name, ops, **params):
    from primnox2.study import skeleton
    engine = {"name": engine_name, "params": params,
              "ops": [{"op": op, "args": args} for op, args in ops]}
    plan = skeleton.build(engine_name, engine, beat_goals=[], level="beginner",
                          title="t", concepts=[], max_beats=14, max_words=40)
    report = validate.validate(plan)
    assert report.ok, report.findings
    return report, layout.lay_out(report)


def test_each_frame_highlights_what_its_engine_step_changed():
    report, frames = _skeleton_frames("avl", [("insert", {"key": k}) for k in (30, 20, 10)])
    flat = [(step, frame) for steps, beat_frames in zip(report.beat_steps, frames)
            for step, frame in zip(steps, beat_frames)]
    unbalanced = next(frame for step, frame in flat if step.kind == "unbalanced")
    # 10 was inserted earlier in the same beat and stays marked; 30 is the new change.
    assert unbalanced.highlight == ["n10", "n30"]
    rotation = next(frame for step, frame in flat if step.kind == "rotate_right")
    assert set(rotation.highlight) == {"n30", "n20"}


def test_a_highlight_never_names_an_object_the_frame_does_not_draw():
    report, frames = _skeleton_frames("search", [("binary_search", {"target": 7})],
                                      array=[1, 3, 5, 7, 9, 11])
    for beat_frames in frames:
        for frame in beat_frames:
            drawn = {o.id for o in frame.objects}
            assert set(frame.highlight) <= drawn


def test_a_note_is_wiped_when_its_beat_ends_and_a_box_stays():
    plan = good_plan()
    plan["beats"][0]["draw"].append({"id": "rule", "shape": "box", "text": "Balance is left minus right"})
    report = validate.validate(plan, page_text=page_text)
    assert report.ok, report.findings
    frames = layout.lay_out(report)

    def ids(frame):
        return {o.id for o in frame.objects}

    assert {"note", "rule"} <= ids(frames[0][-1])
    for beat_frames in frames[1:]:
        for frame in beat_frames:
            assert "note" not in ids(frame)
            assert "rule" in ids(frame)
            assert all("note" not in (link.src, link.dst) for link in frame.links)


# ── what the engine knows is drawn, not just narrated ────────────────────────
def test_tree_nodes_carry_their_balance_and_an_unbalanced_one_is_flagged():
    steps = engines.run("avl", [("insert", {"key": k}) for k in (30, 20, 10)])
    unbalanced = next(s for s in steps if s.kind == "unbalanced")
    nodes = {o.id: o for o in layout.engine_scene("avl", unbalanced.state)[0]}
    assert (nodes["n30"].badge, nodes["n30"].tone) == ("+2", "alert")
    assert (nodes["n20"].badge, nodes["n20"].tone) == ("+1", "")
    assert nodes["n10"].badge == "0"


def test_graph_nodes_show_visit_order_and_the_frontier():
    steps = engines.run("graph", [("bfs", {"start": "a"})], nodes=["a", "b", "c"], edges=[["a", "b"], ["a", "c"]])
    after_a = next(s for s in steps if s.kind == "visit")
    nodes = {o.id: o for o in layout.engine_scene("graph", after_a.state)[0]}
    assert (nodes["v:a"].badge, nodes["v:a"].tone) == ("1", "visited")
    assert nodes["v:b"].tone == "frontier" and nodes["v:b"].badge == ""


_BFS_GRAPH = dict(nodes=["a", "b", "c", "d", "e", "f"],
                  edges=[["a", "b"], ["a", "c"], ["b", "d"], ["c", "e"], ["d", "f"]])


def _holder(objects):
    slots = sorted((o for o in objects if o.id.startswith("h:") and o.shape in ("queue_slot", "stack_frame")),
                   key=lambda o: o.x)
    label = next((o for o in objects if o.id == "h:label"), None)
    return [o.text for o in slots], label, slots


def _assert_marker_over(objects, slot, text):
    """Study re-check, 2026-11-20: 'front' was the slot's badge, drawn at its
    top-right (shapes.tsx), over the gap before the next slot — a reader took
    the second item for the front. The marker is now a label of its own, its
    left edge on the slot's, just above it, and no slot carries a badge."""
    marker = next((o for o in objects if o.id == "h:end"), None)
    assert marker is not None and marker.text == text
    assert marker.x == slot.x and marker.y + marker.h <= slot.y and slot.y - marker.y <= 30
    assert all(not o.badge for o in objects if o.id.startswith("h:") and o.id != "h:end")


def test_bfs_draws_its_queue_in_order_under_the_graph():
    """Drawing-harness run, 2026-11-19: the caption said "Visit b. Add d to the
    back of the queue" and nothing on the canvas was a queue — only node tones,
    which cannot show that c is ahead of d."""
    steps = engines.run("graph", [("bfs", {"start": "a"})], **_BFS_GRAPH)
    visit_b = next(s for s in steps if s.kind == "visit" and s.data.get("node") == "b")
    objects, _ = layout.engine_scene("graph", visit_b.state)
    texts, label, slots = _holder(objects)
    assert texts == ["c", "d"]
    assert label is not None and label.text.startswith("queue")
    _assert_marker_over(objects, slots[0], "front")
    graph_bottom = max(o.y + o.h for o in objects if o.shape == "graph_node")
    assert all(s.y >= graph_bottom for s in slots)
    _assert_no_overlap(objects)


def test_dfs_draws_its_stack_with_the_top_marked():
    steps = engines.run("graph", [("dfs", {"start": "a"})], **_BFS_GRAPH)
    first_visit = next(s for s in steps if s.kind == "visit")
    texts, label, slots = _holder(layout.engine_scene("graph", first_visit.state)[0])
    assert texts == first_visit.state["frontier"] and label.text.startswith("stack")
    _assert_marker_over(layout.engine_scene("graph", first_visit.state)[0], slots[-1], "top")
    assert all(s.shape == "stack_frame" for s in slots)


def test_a_finished_search_says_its_queue_is_empty():
    steps = engines.run("graph", [("bfs", {"start": "a"})], **_BFS_GRAPH)
    texts, label, _ = _holder(layout.engine_scene("graph", steps[-1].state)[0])
    assert texts == [] and label.text == "queue: empty"


def test_directed_graph_edges_say_so_and_long_names_get_wider_nodes():
    state = engines.run("graph", [("dfs", {"start": "intro"})], nodes=["intro", "algorithms"],
                        edges=[["intro", "algorithms"]], directed=True)[-1].state
    objects, links = layout.engine_scene("graph", state)
    assert all(link.directed for link in links)
    widths = {o.id: o.w for o in objects}
    assert widths["v:algorithms"] > widths["v:intro"] >= 48


def test_each_frame_names_the_engine_step_it_shows():
    report, frames = _skeleton_frames("avl", [("insert", {"key": k}) for k in (30, 20, 10)])
    kinds = [f.kind for beat in frames for f in beat]
    assert kinds == [s.kind for steps in report.beat_steps for s in steps]
    assert "rotate_right" in kinds and frames[0][0].to_dict()["kind"] == "insert"


def test_a_plain_bst_draws_no_balance_numbers():
    state = engines.run("avl", [("insert", {"key": k}) for k in (8, 3, 10)], balanced=False)[-1].state
    nodes = layout.engine_scene("avl", state)[0]
    assert all(o.badge == "" and o.tone == "" for o in nodes)


def _chain(n):
    ids = ["key", "hash", "index", "bucket", "value", "result", "done"][:n]
    ops = []
    for i, p in enumerate(ids):
        ops.append(("add", {"id": p, "label": p.title()}))
        if i:
            ops.append(("connect", {"from": ids[i - 1], "to": p, "label": ""}))
    return engines.run("diagram", ops)[-1].state


def test_a_long_flow_wraps_into_rows_instead_of_a_strip():
    """Study run, 2026-11-19: 'why are hash tables fast' drew key → hash →
    index → bucket → value in one row, a 926x108 strip the stage shrinks to a
    sliver; the drawing harness flagged it as squashed (aspect 8.6)."""
    objects, links = layout.engine_scene("diagram", _chain(5))
    width = max(o.x + o.w for o in objects) + layout.MARGIN
    height = max(o.y + o.h for o in objects) + layout.MARGIN
    assert width / height <= 3.5, (width, height)
    _assert_no_overlap(objects)
    # Still reads like text: left to right, then the next row down.
    order = sorted(objects, key=lambda o: (round(o.y), o.x))
    assert [o.text for o in order] == ["Key", "Hash", "Index", "Bucket", "Value"]


def test_a_short_flow_stays_on_one_row():
    objects, _ = layout.engine_scene("diagram", _chain(3))
    assert len({round(o.y) for o in objects}) == 1
