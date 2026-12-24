"""End-to-end scenarios from the V2 behavioural specification.

Each test is one of the numbered real-world scenarios, exercised across the
subsystems that actually have to cooperate to satisfy it. The unit tests
prove each module behaves; these prove the substrate answers the questions
it was designed around — and they are the regression suite that notices when
a change to one module quietly breaks another's scenario.
"""

import sqlite3

import pytest

from v2 import result_store, store, task_state, world_model as wm


@pytest.fixture
def db(tmp_path):
    store.reset_for_tests(tmp_path / "v2.db")
    yield store
    store.reset_for_tests(None)


# ── Memory ───────────────────────────────────────────────────────────────────


class TestMemoryScenarios:

    def test_04_remember_that_this_project_uses_pnpm(self, db):
        wm.record_fact("this project uses pnpm", project="primnox", slot="package_manager",
                       prov=wm.USER_STATED)
        # Scoped to the project, not globally.
        assert wm.current_facts(project="primnox", slot="package_manager")
        assert wm.current_facts(project="other", slot="package_manager") == []

    def test_05_forget_that_we_switched_to_npm(self, db):
        old = wm.record_fact("this project uses pnpm", project="primnox", slot="package_manager")
        new = wm.record_fact("this project uses npm", project="primnox", slot="package_manager",
                             prov=wm.USER_STATED, on_conflict="supersede")

        assert [f["text"] for f in wm.current_facts(project="primnox", slot="package_manager")] == [
            "this project uses npm"
        ]
        # History is kept where policy requires it.
        assert wm.explain(old["id"])["superseded_by"] == new["id"]

    def test_06_conflicting_memory_is_resolved_by_evidence(self, db):
        stated = wm.record_fact("prefers the local model", project="primnox", slot="model_pref",
                                prov=wm.USER_STATED)
        guessed = wm.record_fact("prefers the cloud model", project="primnox", slot="model_pref",
                                 prov=wm.MODEL_INFERRED)
        # The guess does not win, and the contradiction is not left to fester.
        assert wm.get_fact(stated["id"])["valid_until"] is None
        assert guessed["disputed"] == [stated["id"]]

    def test_07_why_do_you_remember_that(self, db):
        fact = wm.record_fact(
            "the vault unlocks from the OS keychain",
            project="primnox",
            prov=wm.provenance(source="file", source_ref="res_1234567890abcdef",
                               origin="observed", confidence=0.9),
        )
        explained = wm.explain(fact["id"])
        assert explained["source"] == "file"
        assert explained["source_ref"] == "res_1234567890abcdef"
        assert explained["origin"] == "observed"

    def test_08_stale_memory_is_marked_not_erased(self, db):
        fact = wm.record_fact("releases are cut by hand", project="primnox", kind="procedural")
        wm.mark_stale(fact["id"], reason="a release workflow now exists")
        [current] = wm.current_facts(project="primnox")
        assert current["stale"] is True
        assert wm.explain(fact["id"])["stale_reason"] == "a release workflow now exists"


# ── Task and execution ───────────────────────────────────────────────────────


class TestExecutionScenarios:

    def test_16_an_interrupted_task_resumes_from_verified_state(self, db):
        task = task_state.start("migrate the vault", project="primnox", plan=["A", "B", "C"])
        task_state.complete_action(task["actions"][0]["id"])
        task_state.complete_action(task["actions"][1]["id"])

        # After a restart, state is checked against the real system before
        # work continues. B turns out never to have landed.
        done = {"A"}
        task_state.verify(task["id"], lambda action: action["description"] in done)
        assert task_state.next_step(task["id"])["description"] == "B"

    def test_17_partial_failure_is_never_reported_as_success(self, db):
        task = task_state.start("publish the release", project="primnox", plan=["A", "B", "C"])
        task_state.complete_action(task["actions"][0]["id"])
        task_state.fail_action(task["actions"][1]["id"], "registry rejected the upload")

        with pytest.raises(Exception):
            task_state.finish(task["id"], "completed")
        assert task_state.finish(task["id"])["status"] == "partial"

    def test_18_current_intent_outranks_the_stale_plan(self, db):
        task = task_state.start("refactor the router", project="primnox",
                                plan=["extract the scorer", "rewrite the tests"])
        task_state.learn(task["id"], "the bug only reproduces with a warm cache")

        task_state.retarget(task["id"], goal="find the bug, do not refactor")

        updated = task_state.get(task["id"])
        assert updated["goal"] == "find the bug, do not refactor"
        assert {a["status"] for a in updated["actions"]} == {"skipped"}
        # The useful observation survives the change of plan.
        assert updated["known"] == ["the bug only reproduces with a warm cache"]

    def test_19_what_have_you_already_tried(self, db):
        task = task_state.start("fix the flaky test", project="primnox",
                                plan=["bump the timeout", "pin the clock"])
        task_state.fail_action(task["actions"][0]["id"], "still flaky")
        task_state.complete_action(task["actions"][1]["id"])

        attempted = task_state.tried(task["id"])
        assert attempted["succeeded"] == ["pin the clock"]
        assert attempted["failed"][0]["error"] == "still flaky"


# ── Tool results ─────────────────────────────────────────────────────────────


class TestContextScenarios:
    def test_20_a_large_result_does_not_enter_the_transcript(self, db):
        report = "\n".join(f"{i}: module_{i} imports module_{i + 1}" for i in range(2000))
        stored = result_store.put("dependency_report", report, session="s1")

        assert stored["full_tokens"] > 5000
        assert stored["observation_tokens"] < 250
        assert result_store.get(stored["result_id"]) == report

    def test_21_a_repeated_result_is_answered_by_reference(self, db):
        report = "the same output " * 500
        first = result_store.put("deps", report, session="s1")
        repeat = result_store.put("deps", report, session="s1")
        assert repeat["duplicate"] is True
        assert first["result_id"] in repeat["observation"]

    def test_22_an_earlier_result_can_be_reopened_selectively(self, db):
        report = "\n".join(f"{i}: module_{i} imports module_{i + 1}" for i in range(2000))
        stored = result_store.put("dependency_report", report, session="s1")

        found = result_store.section(stored["result_id"], r"\bmodule_1337\b")
        assert found["matches"] == 2
        assert "module_1337" in found["text"]
        # Reopening costs a fraction of the full result.
        assert len(found["text"]) < len(report) / 100

    def test_23_fresh_evidence_beats_stale_memory(self, db):
        remembered = wm.record_fact("the server listens on port 8000", project="primnox",
                                    slot="port", prov=wm.MODEL_INFERRED)
        observed = result_store.put("read_file", "app.run(port=4009)", session="s1")
        corrected = wm.record_fact(
            "the server listens on port 4009", project="primnox", slot="port",
            prov=wm.provenance(source="file", source_ref=observed["result_id"], origin="observed"),
        )

        assert corrected["superseded"] == [remembered["id"]]
        assert wm.explain(corrected["id"])["source_ref"] == observed["result_id"]

# ── Security ─────────────────────────────────────────────────────────────────


class TestSecurityScenarios:

    def test_31_a_sensitive_result_is_referenced_not_summarised(self, db):
        stored = result_store.put("vault_read", "gsk_livekey_abcdefghijklmnop",
                                  sensitivity="secret", session="s1")
        assert "gsk_" not in stored["observation"]
        assert stored["result_id"] in stored["observation"]

# ── Reliability ────────────────────────────────────────────────────────────


class TestReliabilityScenarios:

    def test_41_state_survives_a_model_failure(self, db):
        task = task_state.start("summarise the meeting", project="primnox", plan=["transcribe", "summarise"])
        task_state.complete_action(task["actions"][0]["id"])
        # The model dies; nothing about the task record depends on it.
        assert task_state.resume(project="primnox")["id"] == task["id"]
        assert task_state.next_step(task["id"])["description"] == "summarise"

    def test_42_a_crash_after_a_write_is_an_unknown_outcome(self, db):
        task = task_state.start("rewrite the config", project="primnox", plan=["write config"])
        task_state.unknown_action(task["actions"][0]["id"], "process died after opening the file")

        # Reality is checked before anything is retried.
        assert task_state.next_step(task["id"])["status"] == "unknown"
        task_state.verify(task["id"], lambda action: True)
        assert task_state.get_action(task["actions"][0]["id"])["status"] == "completed"

    def test_44_a_failed_memory_write_is_never_reported_as_saved(self, db, monkeypatch):
        """Honest failure: if the store is unavailable, the caller finds out."""
        def unavailable(*args, **kwargs):
            raise sqlite3.OperationalError("database is locked")

        monkeypatch.setattr(store, "transaction", unavailable)
        with pytest.raises(sqlite3.OperationalError):
            wm.record_fact("this must not appear to have been saved", project="primnox")

    def test_45_a_non_persistent_session_leaves_nothing_behind(self, db):
        result_store.put("grep", "private output", session="ephemeral")
        task_state.start("private task", project="primnox", session="ephemeral")

        assert result_store.forget_session("ephemeral") == 1
        assert task_state.forget_session("ephemeral") == 1
        assert task_state.open_tasks(project="primnox") == []

    def test_46_memory_is_inspectable(self, db):
        fact = wm.record_fact("prefers dark mode", project="primnox", prov=wm.USER_STATED)
        entry = wm.explain(fact["id"])
        assert {"text", "source", "origin", "confidence", "observed_at"} <= set(entry)
        assert wm.forget(fact["id"]) is True

    def test_47_projects_do_not_leak_into_each_other(self, db):
        wm.record_fact("uses provider X", project="alpha", slot="provider")
        wm.record_fact("uses provider Y", project="beta", slot="provider")
        assert [f["text"] for f in wm.current_facts(project="beta", slot="provider")] == ["uses provider Y"]
