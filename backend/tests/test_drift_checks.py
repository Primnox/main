"""The anti-drift checks on their own (cognition/drift.py): rules, judges, the
record, the diagnostics summary, and the brief's budget. No model is called:
every judge is scripted, and every rule is given the exact reply it judges."""
from __future__ import annotations

import json

import pytest

from primnox2.cognition import drift
from primnox2.models.oneshot import JsonResult
from primnox2.storage import db
from primnox2.study import ask, lessons
from primnox2.study import service

MINUS_FACT = "n30: key 30, the root, balance 0 (left height minus right height), no left child, no right child."


# ── rules ────────────────────────────────────────────────────────────────────
def test_the_board_states_its_convention_and_the_pair_is_read_from_the_brackets():
    assert drift.convention_pairs([MINUS_FACT]) == [("left height", "right height")]
    assert drift.convention_pairs(["n1: a note that says minus, plainly"]) == []


def test_a_reply_that_reverses_the_board_convention_fails_and_says_which_way_it_goes():
    r = drift.convention_check("The balance is right height minus left height, so it is +2.", [MINUS_FACT])
    assert r.failed and "left height minus right height" in r.detail
    assert drift.convention_check("The balance is left height minus right height.", [MINUS_FACT]).passed


def test_a_reply_about_the_selected_object_passes_and_one_about_another_fails():
    assert drift.focus_check(["n30"], ["n30"]).passed
    r = drift.focus_check(["n20"], ["n30"])
    assert r.failed and "selected n30" in r.detail and "refers_to" in r.detail
    assert drift.focus_check([], []).passed  # nothing selected: nothing to be about


def test_a_quote_must_be_on_the_page_it_cites_whatever_the_quotes_and_spacing():
    page = {"asset_id": "as_41", "page": 309, "text": "The balance is the left height minus the right height."}
    ok = {"text": "t", "source": "page", "asset_id": "as_41", "page": 309, "quote": "left  height minus the RIGHT height"}
    curly = {"text": "t", "source": "page", "asset_id": "as_41", "page": 309, "quote": "the balance is the left height"}
    assert drift.citation_check([ok, curly], [page]).passed
    wrong_quote = {"text": "The root is 30.", "source": "page", "asset_id": "as_41", "page": 309, "quote": "the root is 99"}
    r = drift.citation_check([wrong_quote], [page])
    assert r.failed and "is not on that page" in r.detail
    off_lesson = {"text": "x", "source": "page", "asset_id": "as_99", "page": 1, "quote": "x"}
    assert "not in this lesson" in drift.citation_check([off_lesson], [page]).detail


def test_a_general_claim_needs_no_quote_but_no_claims_is_fine_too():
    assert drift.citation_check([{"text": "Trees need balance.", "source": "general"}], []).passed
    assert drift.citation_check([], []).passed


def test_an_empty_or_long_answer_fails_format():
    assert drift.format_check("", 90).failed
    assert drift.format_check(" ".join(["word"] * 91), 90).detail == "The answer has 91 words; keep it under 90."
    assert drift.format_check("A short answer.", 90).passed


# ── narration and level ──────────────────────────────────────────────────────
DRAWN = {"n10", "n20", "n30"}


def test_a_reply_that_names_only_drawn_objects_passes_narration():
    assert drift.narration_check({"n20", "n30"}, DRAWN, upcoming=set()).passed is True
    assert drift.narration_check(set(), DRAWN, upcoming=set()).passed is True


def test_naming_the_object_that_is_about_to_be_drawn_passes_narration():
    assert drift.narration_check({"n30", "n40"}, DRAWN, upcoming={"n40"}).passed is True


def test_naming_an_object_drawn_later_fails_and_says_it_comes_later():
    r = drift.narration_check({"n35"}, DRAWN, upcoming={"n40"}, later={"n35", "n50"})
    assert r.failed and r.check == "narration"
    assert "n35" in r.detail and "later in the lesson" in r.detail
    assert "n40" in r.detail                       # what it may name instead is in the repair


def test_naming_an_object_the_lesson_never_draws_fails_and_says_so():
    r = drift.narration_check({"n99"}, DRAWN, upcoming=set(), later={"n50"})
    assert r.failed and "n99" in r.detail and "not part of this lesson" in r.detail


def test_both_kinds_of_miss_are_named_together_and_in_a_stable_order():
    r = drift.narration_check({"n99", "n50", "n35"}, DRAWN, upcoming=set(), later={"n35", "n50"})
    assert r.detail.index("n35") < r.detail.index("n50") < r.detail.index("n99")


GLOSSARY = ("amortized", "logarithmic", "invariant", "big o", "np-hard")


def test_a_term_from_the_level_glossary_that_is_not_explained_fails_level():
    r = drift.level_check("Rotations keep the height logarithmic.", GLOSSARY)
    assert r.failed and r.check == "level"
    assert "logarithmic" in r.detail and "explain" in r.detail


@pytest.mark.parametrize("reply", [
    "Rotations keep the height logarithmic (it grows by one level each time the keys double).",
    "Rotations keep the height logarithmic, which means it grows slowly as keys are added.",
    "Rotations keep the height logarithmic, i.e. slow-growing.",
    "Logarithmic: the height grows slowly while the keys grow fast.",
    "Logarithmic growth is when each doubling adds only one step.",
    "This is called logarithmic growth, and it is why the tree stays quick.",
    "Rotations keep the height logarithmic - slow-growing as keys are added.",
])
def test_a_term_explained_where_it_is_used_passes_level(reply):
    assert drift.level_check(reply, GLOSSARY).passed is True


def test_a_term_the_lesson_or_the_learner_already_has_is_not_new():
    assert drift.level_check("It stays logarithmic.", GLOSSARY, known=["logarithmic"]).passed is True
    assert drift.level_check("It stays logarithmic.", GLOSSARY, known=["why is it logarithmic?"]).passed is True
    assert drift.level_check("It stays logarithmic.", GLOSSARY, known=["a logarithmic cost"]).passed is True
    assert drift.level_check("It stays logarithmic.", GLOSSARY, known=["linear"]).failed


def test_only_the_unexplained_terms_are_named():
    r = drift.level_check("It is amortized (averaged over many inserts), and logarithmic.", GLOSSARY)
    assert r.failed and "logarithmic" in r.detail and "amortized" not in r.detail


def test_a_term_is_a_whole_word_whatever_the_case_or_hyphen():
    assert drift.level_check("The big opening is wide.", GLOSSARY).passed is True
    assert drift.level_check("Big O is how we count steps.", GLOSSARY).failed is False   # explained: "is how"
    assert drift.level_check("Sorting that is NP-hard is slow.", GLOSSARY).failed
    assert drift.level_check("Logarithmicity is not a word.", GLOSSARY).passed is True


def test_a_level_with_no_glossary_is_recorded_as_not_checked_rather_than_passed():
    r = drift.level_check("Logarithmic, amortized, invariant.", ())
    assert r.passed is None and not r.failed and "no glossary" in r.detail


def test_narration_and_level_are_recorded_like_the_other_rule_checks():
    assert {"narration", "level"} <= set(drift.RULE_CHECKS) and {"narration", "level"} <= set(drift.CHECKS)
    lesson_id = lessons.create("AVL rotations", quick=True)["id"]
    now = service.now_ms()
    assert drift.record("lesson", lesson_id, "sb_n", 0, [drift.Result("narration", False, "x"),
                                                         drift.Result("level", True)], now_ms=now) == 2
    counts = drift.summary(30, now_ms=now)["checks"]
    assert counts["narration"]["failed"] >= 1 and counts["level"]["passed"] >= 1


# ── judges ───────────────────────────────────────────────────────────────────
def _judge(data=None, error=None, raises=None):
    def call(messages, schema, **kw):
        if raises:
            raise raises
        if error:
            return JsonResult(None, error, "", 1, 1, "fake")
        return JsonResult(data, None, json.dumps(data), 1, 1, "fake")
    return call


def test_a_judge_pass_or_fail_is_its_verdict_with_its_reason():
    assert drift.judge(_judge({"verdict": "pass", "why": "It answers."}), "answers", "s", "u", timeout_s=5).passed is True
    r = drift.judge(_judge({"verdict": "fail", "why": "It answers another question."}), "answers", "s", "u", timeout_s=5)
    assert r.passed is False and r.detail == "It answers another question."


@pytest.mark.parametrize("call", [
    _judge(error="connection refused"),
    _judge({"verdict": "maybe", "why": "unsure"}),
    _judge({"why": "no verdict"}),
    _judge(raises=TimeoutError("slow")),
])
def test_a_judge_that_cannot_answer_is_not_judged_and_never_fails_the_reply(call):
    r = drift.judge(call, "contradiction", "s", "u", timeout_s=5)
    assert r.passed is None and r.detail.startswith("not judged") and not r.failed


def test_a_judged_failure_says_what_was_wrong_so_the_repair_can_fix_it():
    results = drift.judged_checks(_judge({"verdict": "fail", "why": "It says the root is 12."}),
                                  "what is the root?", "The root is 12.", [MINUS_FACT], timeout_s=5)
    answers, contradiction = results
    assert answers.failed and answers.detail.startswith("The answer does not address the question.")
    assert contradiction.failed and contradiction.detail.startswith("The answer contradicts a fact on the board.")


# ── the brief's budget ───────────────────────────────────────────────────────
def _board(steps, facts_count=3):
    objects = [{"id": f"n{30 + i}", "kind": "engine", "text": f"node {30 + i}"} for i in range(facts_count)]
    return ask.Board(title="AVL rotations", level="beginner", caption="Insert 25.",
                     steps_so_far=steps, objects=objects, engine=None, state=None)


def test_a_long_history_is_cut_oldest_first_and_the_selected_facts_survive(monkeypatch):
    monkeypatch.setattr(ask, "_budget_chars", lambda: 300)
    board = _board([f"step {i} " + "x" * 80 for i in range(12)])
    steps, others = ask._fit(board, ["n30"], fixed_chars=40)
    assert len(steps) < 12 and steps[-1] == board.steps_so_far[-1]     # the newest steps are the ones kept
    chosen = board.facts["n30"]
    assert chosen not in others                                        # selected facts are not in the cut list


def test_facts_for_unselected_objects_are_cut_before_the_history_is_gone_entirely(monkeypatch):
    monkeypatch.setattr(ask, "_budget_chars", lambda: 100)
    board = _board(["a short step"], facts_count=6)
    steps, others = ask._fit(board, ["n30"], fixed_chars=30)
    assert steps == ["a short step"]          # the history is the last thing to go, and it fits
    assert 0 < len(others) < 5                # unselected facts are cut, from the end


def test_the_question_and_the_step_are_always_in_the_prompt_however_small_the_budget(monkeypatch):
    monkeypatch.setattr(ask, "_budget_chars", lambda: 1)
    board = _board([f"step {i}" for i in range(12)])
    msgs = ask.messages(board, "why +2?", ["n30"], 90)
    user = msgs[1]["content"]
    assert "Question: why +2?" in user and "The step on screen: Insert 25." in user
    assert board.facts["n30"] in user


# ── the record and the summary ───────────────────────────────────────────────
def _fresh_lesson_id():
    return lessons.create("AVL rotations", quick=True)["id"]


def test_each_check_on_each_attempt_is_recorded_and_summarised():
    lesson_id = _fresh_lesson_id()
    now = service.now_ms()
    written = drift.record("lesson", lesson_id, "sb_1", 0,
                           [drift.Result("convention", False, "x"), drift.Result("answers", None, "not judged: x"),
                            drift.Result("focus", True)], now_ms=now)
    assert written == 3
    rows = db.connect().execute("SELECT check_name, passed FROM drift_checks WHERE scope_id = ? ORDER BY check_name",
                                (lesson_id,)).fetchall()
    assert [(r["check_name"], r["passed"]) for r in rows] == [("answers", None), ("convention", 0), ("focus", 1)]
    counts = drift.summary(30, now_ms=now)["checks"]
    assert counts["convention"]["failed"] >= 1 and counts["answers"]["not_judged"] >= 1
    assert counts["focus"]["passed"] >= 1


def test_records_older_than_the_window_are_forgotten_and_no_others():
    lesson_id = _fresh_lesson_id()
    old = service.now_ms() - 40 * 86_400_000
    drift.record("lesson", lesson_id, None, 0, [drift.Result("focus", True)], now_ms=old)
    drift.record("lesson", lesson_id, None, 0, [drift.Result("focus", True)], now_ms=service.now_ms())
    assert drift.prune(30, now_ms=service.now_ms()) >= 1
    live = db.connect().execute("SELECT COUNT(*) AS n FROM drift_checks WHERE scope_id = ? AND deleted_at IS NULL",
                                (lesson_id,)).fetchone()["n"]
    assert live == 1


def test_an_unknown_check_name_is_not_recorded():
    lesson_id = _fresh_lesson_id()
    assert drift.record("lesson", lesson_id, None, 0, [drift.Result("made_up", False)], now_ms=service.now_ms()) == 0
