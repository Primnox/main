"""Artifacts, phase 1: storage, versions, the model's tools, the routes, events.

An artifact is a page, document, diagram or file a chat made for the user. The
rules under test: every change is a whole new version, a patch that does not
apply leaves nothing behind, a restore is a copy forward, and deleting the chat
deletes its artifacts.
"""
from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from conftest import run_turn, wait_for_turn
from primnox2.artifacts import service
from primnox2.artifacts.service import ArtifactError
from primnox2.chat import turns
from primnox2.storage import db
from primnox2.tools import runtime
from primnox2.tools.registry import ToolContext


@pytest.fixture
def conv():
    return turns.create_conversation("Artifact chat")["id"]


def _ctx(conversation_id, turn_id=None):
    return ToolContext(conversation_id=conversation_id, turn_id=turn_id)


def _call(name, args, conversation_id, turn_id=None):
    return runtime.execute(name, args, _ctx(conversation_id, turn_id))


PAGE = "<!doctype html>\n<html><body>\n<h1>Hello</h1>\n<p>One</p>\n</body></html>\n"


# ── service ──────────────────────────────────────────────────────────────────
class TestCreate:
    @pytest.mark.parametrize("kind", service.KINDS)
    def test_every_kind_is_accepted(self, conv, kind):
        content = "<svg></svg>" if kind == "svg" else '{"v": 1}' if kind in service.JSON_KINDS else "x = 1"
        art = service.create(conv, "Thing", kind, content, language="python" if kind == "code" else None)
        got = service.get(art["id"])
        assert got["kind"] == kind and got["current_version"] == 1 and got["content"] == content
        assert got["language"] == ("python" if kind == "code" else None)

    def test_a_new_kind_is_stored_so_an_older_primnox_can_still_open_the_database(self, conv):
        art = service.create(conv, "Budget", "sheet", '{"v": 1}')
        raw = db.connect().execute("SELECT kind, language FROM artifacts WHERE id=?", (art["id"],)).fetchone()
        assert (raw["kind"], raw["language"]) == ("code", "pnx-sheet")
        assert service.list_artifacts(conv)[0]["kind"] == "sheet"
        with pytest.raises(ArtifactError, match="doesn't parse"):
            service.update(art["id"], edits=[{"old": '{"v"', "new": '{"v'}])
        assert service.get(art["id"])["content"] == '{"v": 1}'

    def test_typing_is_one_version_until_the_sitting_ends_or_someone_else_changes_it(self, conv):
        art = service.create(conv, "Notes", "markdown", "", blank=True, summary=service.BY_HAND[1])
        assert service.save_live(art["id"], "a", 1) == {"version": 1, "unchanged": False}
        assert service.save_live(art["id"], "a", 1)["unchanged"] is True
        service.update(art["id"], content="from the model")
        with pytest.raises(service.Moved):
            service.save_live(art["id"], "mine", 1)
        assert service.save_live(art["id"], "ab", 2)["version"] == 3
        assert service.save_live(art["id"], "abc", 3)["version"] == 3
        db.connect().execute("UPDATE artifact_versions SET created_at=0 WHERE artifact_id=?", (art["id"],))
        assert service.save_live(art["id"], "abcd", 3)["version"] == 4
        assert [service.get(art["id"], n)["content"] for n in (1, 2, 3, 4)] == ["a", "from the model", "abc", "abcd"]

    def test_the_model_is_told_what_is_open_and_what_the_person_changed(self, conv):
        from primnox2.context import service as context
        assert context._artifacts_block(conv) == ""
        mine = service.create(conv, "Plan", "markdown", "", blank=True, summary=service.BY_HAND[1])
        theirs = service.create(conv, "Page", "html", "<p>x</p>")
        said = context._artifacts_block(conv)
        lines = {line.split(":")[0][2:]: line for line in said.splitlines()[1:]}
        assert "changed it by hand" in lines[mine["id"]] and "changed it by hand" not in lines[theirs["id"]]
        service.save_live(theirs["id"], "<p>y</p>", 1)
        assert said.count("by hand") == 1 and context._artifacts_block(conv).count("by hand") == 2

    def test_unknown_kind_is_refused_with_the_choices(self, conv):
        with pytest.raises(ArtifactError, match="html, markdown, svg, mermaid, code"):
            service.create(conv, "T", "powerpoint", "x")

    def test_kind_is_case_insensitive(self, conv):
        assert service.create(conv, "T", " HTML ", "<p>x</p>")["kind"] == "html"

    @pytest.mark.parametrize("content", ["", "   \n\t ", None, 5, {"a": 1}])
    def test_empty_or_non_text_content_is_refused(self, conv, content):
        with pytest.raises(ArtifactError):
            service.create(conv, "T", "markdown", content)
        assert service.list_artifacts(conv) == []

    def test_empty_title_is_refused_and_a_long_one_is_clipped(self, conv):
        with pytest.raises(ArtifactError, match="title"):
            service.create(conv, "   ", "markdown", "x")
        art = service.create(conv, "word " * 100, "markdown", "x")
        assert len(art["title"]) <= service.TITLE_MAX

    def test_size_cap_is_exact(self, conv):
        at_cap = "a" * service.MAX_BYTES
        assert service.create(conv, "Big", "markdown", at_cap)["bytes"] == service.MAX_BYTES
        with pytest.raises(ArtifactError, match="2 MB"):
            service.create(conv, "Too big", "markdown", at_cap + "a")

    def test_the_cap_counts_bytes_not_characters(self, conv):
        # Half the cap in three-byte characters is over it.
        with pytest.raises(ArtifactError, match="limit"):
            service.create(conv, "T", "markdown", "€" * (service.MAX_BYTES // 3 + 1))

    def test_unicode_round_trips(self, conv):
        text = "# Привет 🌍\n日本語 — “quotes” ​ é"
        art = service.create(conv, "Ünïcode ✓", "markdown", text)
        got = service.get(art["id"])
        assert got["content"] == text and got["title"] == "Ünïcode ✓"

    def test_svg_without_an_svg_element_is_refused(self, conv):
        with pytest.raises(ArtifactError, match="<svg>"):
            service.create(conv, "T", "svg", "just words")

    def test_unknown_conversation(self):
        with pytest.raises(KeyError):
            service.create("conv_nope", "T", "markdown", "x")

    def test_language_only_kept_for_code(self, conv):
        assert service.create(conv, "T", "html", "<p>x</p>", language="python")["language"] is None


class TestUpdate:
    def test_a_patch_makes_a_new_version_and_keeps_the_rest(self, conv):
        art = service.create(conv, "Page", "html", PAGE)
        res = service.update(art["id"], edits=[{"old": "<p>One</p>", "new": "<p>Two</p>"}])
        assert res["version"] == 2 and not res["unchanged"]
        got = service.get(art["id"])
        assert got["content"] == PAGE.replace("One", "Two")
        assert service.get(art["id"], 1)["content"] == PAGE
        assert [v["version"] for v in got["versions"]] == [1, 2]

    def test_edits_apply_in_order_each_on_the_last(self, conv):
        art = service.create(conv, "T", "markdown", "alpha")
        service.update(art["id"], edits=[{"old": "alpha", "new": "beta"}, {"old": "beta", "new": "gamma"}])
        assert service.get(art["id"])["content"] == "gamma"

    def test_edits_as_json_text_or_a_single_object(self, conv):
        art = service.create(conv, "T", "markdown", "a b c")
        service.update(art["id"], edits=json.dumps([{"old": "a", "new": "A"}]))
        service.update(art["id"], edits={"old": "b", "new": "B"})
        assert service.get(art["id"])["content"] == "A B c"

    def test_a_failing_edit_writes_nothing_even_after_a_good_one(self, conv):
        art = service.create(conv, "T", "markdown", "one two three")
        with pytest.raises(ArtifactError, match="edit 2 did not apply.*Nothing was changed"):
            service.update(art["id"], edits=[{"old": "one", "new": "1"}, {"old": "missing", "new": "x"}])
        got = service.get(art["id"])
        assert got["current_version"] == 1 and got["content"] == "one two three"
        assert len(got["versions"]) == 1

    def test_an_ambiguous_edit_is_refused_unless_replace_all(self, conv):
        art = service.create(conv, "T", "markdown", "x x x")
        with pytest.raises(ArtifactError, match="matches 3 places"):
            service.update(art["id"], edits=[{"old": "x", "new": "y"}])
        service.update(art["id"], edits=[{"old": "x", "new": "y", "replace_all": True}])
        assert service.get(art["id"])["content"] == "y y y"

    def test_fuzzy_whitespace_still_matches(self, conv):
        art = service.create(conv, "T", "html", "<div>\n    <b>hi</b>\n</div>")
        service.update(art["id"], edits=[{"old": "<b>hi</b>", "new": "<b>bye</b>"}])
        assert "bye" in service.get(art["id"])["content"]

    def test_a_patch_that_empties_the_artifact_is_refused(self, conv):
        art = service.create(conv, "T", "markdown", "only")
        with pytest.raises(ArtifactError, match="empty"):
            service.update(art["id"], edits=[{"old": "only", "new": ""}])
        assert service.get(art["id"])["content"] == "only"

    def test_a_patch_that_pushes_it_over_the_cap_is_refused(self, conv):
        art = service.create(conv, "T", "markdown", "x" + "a" * (service.MAX_BYTES - 10))
        with pytest.raises(ArtifactError, match="limit"):
            service.update(art["id"], edits=[{"old": "x", "new": "y" * 100}])
        assert service.get(art["id"])["current_version"] == 1

    def test_full_rewrite(self, conv):
        art = service.create(conv, "T", "markdown", "old")
        res = service.update(art["id"], content="brand new")
        assert res["version"] == 2 and service.get(art["id"])["content"] == "brand new"

    def test_rewrite_then_patch_on_top(self, conv):
        art = service.create(conv, "T", "markdown", "old")
        service.update(art["id"], content="new text", edits=[{"old": "text", "new": "words"}])
        assert service.get(art["id"])["content"] == "new words"

    def test_identical_content_makes_no_version(self, conv):
        art = service.create(conv, "T", "markdown", "same")
        res = service.update(art["id"], content="same")
        assert res["unchanged"] and res["version"] == 1
        assert service.get(art["id"])["current_version"] == 1

    def test_nothing_to_change(self, conv):
        art = service.create(conv, "T", "markdown", "x")
        for kwargs in ({}, {"edits": []}, {"edits": ""}):
            with pytest.raises(ArtifactError, match="nothing to change"):
                service.update(art["id"], **kwargs)

    @pytest.mark.parametrize("edits", ["not json", 7, ["not an object"]])
    def test_malformed_edits(self, conv, edits):
        art = service.create(conv, "T", "markdown", "x")
        with pytest.raises(ArtifactError):
            service.update(art["id"], edits=edits)

    def test_missing_artifact(self):
        with pytest.raises(KeyError):
            service.update("art_nope", content="x")

    def test_another_conversations_artifact_is_not_found(self, conv):
        other = turns.create_conversation("Other")["id"]
        art = service.create(conv, "T", "markdown", "x")
        with pytest.raises(KeyError):
            service.update(art["id"], content="y", conversation_id=other)
        assert service.get(art["id"])["content"] == "x"

    def test_unicode_patch(self, conv):
        art = service.create(conv, "T", "markdown", "Größe\n“groß” — 日本語\nEnde")
        # the model typed plain quotes where the text has curly ones: the line still matches
        service.update(art["id"], edits=[{"old": '"groß" — 日本語', "new": "klein — 日本語"}])
        assert service.get(art["id"])["content"] == "Größe\nklein — 日本語\nEnde"


class TestVersions:
    def test_history_records_turn_and_summary(self, conv):
        t1 = turns.create_turn(conv, "make it")["turn_id"]
        t2 = turns.create_turn(conv, "change it")["turn_id"]
        art = service.create(conv, "T", "markdown", "a", turn_id=t1)
        service.update(art["id"], content="b", turn_id=t2, summary="made it b")
        versions = service.get(art["id"])["versions"]
        assert [(v["version"], v["turn_id"], v["summary"]) for v in versions] == [
            (1, t1, "created"), (2, t2, "made it b")]
        assert all(v["created_at"] > 0 and v["bytes"] == 1 for v in versions)

    def test_restore_copies_forward(self, conv):
        art = service.create(conv, "T", "markdown", "one")
        service.update(art["id"], content="two")
        service.update(art["id"], content="three")
        res = service.restore(art["id"], 1)
        assert res["version"] == 4 and res["restored_from"] == 1
        got = service.get(art["id"])
        assert got["content"] == "one" and got["current_version"] == 4
        assert service.get(art["id"], 3)["content"] == "three"   # nothing destroyed
        assert got["versions"][-1]["summary"] == "restored version 1"

    def test_restoring_an_unknown_version(self, conv):
        art = service.create(conv, "T", "markdown", "x")
        with pytest.raises(KeyError, match="no version 9"):
            service.restore(art["id"], 9)
        with pytest.raises(KeyError):
            service.get(art["id"], 9)

    def test_get_missing_is_none(self):
        assert service.get("art_nope") is None

    def test_for_turn_reports_the_version_that_turn_left(self, conv):
        t1 = turns.create_turn(conv, "a")["turn_id"]
        t2 = turns.create_turn(conv, "b")["turn_id"]
        art = service.create(conv, "T", "markdown", "a", turn_id=t1)
        service.update(art["id"], content="b", turn_id=t2)
        assert [(a["id"], a["turn_version"]) for a in service.for_turn(t1)] == [(art["id"], 1)]
        assert [(a["id"], a["turn_version"]) for a in service.for_turn(t2)] == [(art["id"], 2)]


class TestListRenameDelete:
    def test_list_is_newest_first_and_carries_no_content(self, conv):
        a = service.create(conv, "First", "markdown", "1")
        b = service.create(conv, "Second", "markdown", "2")
        time.sleep(0.01)                      # updated_at is milliseconds
        service.update(a["id"], content="1b")
        rows = service.list_artifacts(conv)
        assert [r["id"] for r in rows] == [a["id"], b["id"]]
        assert all("content" not in r for r in rows)
        assert rows[0]["conversation_title"] == "Artifact chat" and rows[0]["bytes"] == 2

    def test_list_filters_by_conversation_and_searches_titles(self, conv):
        other = turns.create_conversation("Other")["id"]
        service.create(conv, "Budget tracker", "html", "<p>x</p>")
        service.create(other, "Budget memo", "markdown", "x")
        service.create(other, "100% done_", "markdown", "x")
        assert len(service.list_artifacts(conv)) == 1
        assert {r["title"] for r in service.list_artifacts(other, "BUDGET")} == {"Budget memo"}
        assert {r["title"] for r in service.list_artifacts(None, "tracker")} == {"Budget tracker"}
        # LIKE wildcards in the search text are literal
        assert [r["title"] for r in service.list_artifacts(other, "100%")] == ["100% done_"]
        assert [r["title"] for r in service.list_artifacts(other, "%")] == ["100% done_"]

    def test_rename_and_delete(self, conv):
        art = service.create(conv, "Old", "markdown", "x")
        assert service.rename(art["id"], "  New   name ")["title"] == "New name"
        with pytest.raises(ArtifactError):
            service.rename(art["id"], " ")
        assert service.delete(art["id"]) == {"id": art["id"], "deleted": True}
        assert service.get(art["id"]) is None
        with pytest.raises(KeyError):
            service.delete(art["id"])
        with pytest.raises(KeyError):
            service.rename(art["id"], "x")

    def test_delete_removes_versions(self, conv):
        art = service.create(conv, "T", "markdown", "x")
        service.update(art["id"], content="y")
        service.delete(art["id"])
        n = db.connect().execute("SELECT COUNT(*) AS n FROM artifact_versions WHERE artifact_id=?",
                                 (art["id"],)).fetchone()["n"]
        assert n == 0

    def test_deleting_the_conversation_cascades(self):
        cid = turns.create_conversation("Doomed")["id"]
        art = service.create(cid, "T", "markdown", "x")
        service.update(art["id"], content="y")
        turns.delete_conversation(cid)
        assert service.get(art["id"]) is None
        n = db.connect().execute("SELECT COUNT(*) AS n FROM artifact_versions WHERE artifact_id=?",
                                 (art["id"],)).fetchone()["n"]
        assert n == 0

    def test_deleting_a_turn_keeps_the_version(self, conv):
        tid = turns.create_turn(conv, "x")["turn_id"]
        art = service.create(conv, "T", "markdown", "x", turn_id=tid)
        with db.tx() as c:
            c.execute("DELETE FROM turns WHERE id=?", (tid,))
        got = service.get(art["id"])
        assert got["content"] == "x" and got["versions"][0]["turn_id"] is None


# ── events ───────────────────────────────────────────────────────────────────
class TestEvents:
    def test_create_update_restore_rename_delete_each_announce(self, conv, events):
        art = service.create(conv, "T", "markdown", "a")
        service.update(art["id"], content="b")
        service.restore(art["id"], 1)
        service.rename(art["id"], "New")
        service.delete(art["id"])
        evs = [e for e in events.events if e["kind"].startswith("artifact.")
               and e["payload"]["artifact_id"] == art["id"]]
        assert [e["kind"] for e in evs] == ["artifact.created", "artifact.updated", "artifact.updated",
                                            "artifact.updated", "artifact.deleted"]
        assert [e["payload"].get("change") for e in evs] == [None, "edited", "restored", "renamed", None]
        assert [e["payload"]["version"] for e in evs] == [1, 2, 3, 3, 3]
        assert all(e["conversation_id"] == conv for e in evs)
        assert evs[0]["payload"]["title"] == "T" and evs[0]["payload"]["kind"] == "markdown"
        assert evs[2]["payload"]["restored_from"] == 1
        assert all(e["sequence"] is not None for e in evs)

    def test_a_refused_change_announces_nothing(self, conv, events):
        art = service.create(conv, "T", "markdown", "a")
        before = len(events.events)
        with pytest.raises(ArtifactError):
            service.update(art["id"], edits=[{"old": "zzz", "new": "y"}])
        service.update(art["id"], content="a")        # unchanged
        assert len(events.events) == before


# ── the model's tools ────────────────────────────────────────────────────────
class TestTools:
    def test_create_then_update_by_patch(self, conv, events):
        tid = turns.create_turn(conv, "make a page")["turn_id"]
        res = _call("artifact_create", {"title": "Page", "kind": "html", "content": PAGE}, conv, tid)
        assert res["status"] == "success" and res["artifact_id"].startswith("art_")
        assert "Do not paste" in res["output"]
        res2 = _call("artifact_update", {"id": res["artifact_id"],
                                         "edits": [{"old": "One", "new": "Two"}]}, conv, tid)
        assert res2["status"] == "success" and "v2" in res2["summary"]
        assert service.get(res["artifact_id"])["content"] == PAGE.replace("One", "Two")
        # the tool.result the UI reads carries the id
        results = events.of_kind("tool.result", tid)
        assert [r["payload"]["artifact_id"] for r in results] == [res["artifact_id"]] * 2
        assert [e["kind"] for e in events.for_turn(tid) if e["kind"].startswith("artifact.")] == [
            "artifact.created", "artifact.updated"]

    def test_unknown_kind_is_a_correctable_error(self, conv):
        res = _call("artifact_create", {"title": "T", "kind": "pdf", "content": "x"}, conv)
        assert res["status"] == "error" and "html, markdown, svg, mermaid, code" in res["output"]
        assert service.list_artifacts(conv) == []

    def test_oversized_content_is_refused_clearly(self, conv):
        res = _call("artifact_create", {"title": "T", "kind": "markdown",
                                        "content": "a" * (service.MAX_BYTES + 1)}, conv)
        assert res["status"] == "error" and "2 MB" in res["output"]

    def test_empty_content_is_refused(self, conv):
        res = _call("artifact_create", {"title": "T", "kind": "markdown", "content": "  "}, conv)
        assert res["status"] == "error"          # blank content is caught before the handler
        assert service.list_artifacts(conv) == []

    def test_a_patch_failure_says_why_and_changes_nothing(self, conv):
        art = _call("artifact_create", {"title": "T", "kind": "markdown", "content": "hello world"}, conv)
        res = _call("artifact_update", {"id": art["artifact_id"],
                                        "edits": [{"old": "goodbye", "new": "x"}]}, conv)
        assert res["status"] == "error"
        assert "not found" in res["output"] and "Nothing was changed" in res["output"]
        assert service.get(art["artifact_id"])["current_version"] == 1

    def test_content_fallback_rewrites(self, conv):
        art = _call("artifact_create", {"title": "T", "kind": "markdown", "content": "a"}, conv)
        res = _call("artifact_update", {"id": art["artifact_id"], "content": "b"}, conv)
        assert res["status"] == "success"
        assert service.get(art["artifact_id"])["content"] == "b"

    def test_update_of_a_missing_id(self, conv):
        res = _call("artifact_update", {"id": "art_nope", "content": "x"}, conv)
        assert res["status"] == "error" and "art_nope" in res["output"]

    def test_update_of_another_conversations_artifact(self, conv):
        other = turns.create_conversation("Other")["id"]
        art = service.create(other, "T", "markdown", "x")
        res = _call("artifact_update", {"id": art["id"], "content": "y"}, conv)
        assert res["status"] == "error"
        assert service.get(art["id"])["content"] == "x"

    def test_unchanged_update_is_not_an_error(self, conv):
        art = _call("artifact_create", {"title": "T", "kind": "markdown", "content": "a"}, conv)
        res = _call("artifact_update", {"id": art["artifact_id"], "content": "a"}, conv)
        assert res["status"] == "success" and res["summary"] == "no changes"

    def test_edits_arrive_as_json_text(self, conv):
        art = _call("artifact_create", {"title": "T", "kind": "markdown", "content": "a b"}, conv)
        _call("artifact_update", {"id": art["artifact_id"],
                                  "edits": json.dumps([{"old": "a", "new": "z"}])}, conv)
        assert service.get(art["artifact_id"])["content"] == "z b"

    def test_no_conversation(self):
        res = _call("artifact_create", {"title": "T", "kind": "markdown", "content": "x"}, None)
        assert res["status"] == "error"

    def test_read_is_numbered_and_scoped_to_the_conversation(self, conv):
        art = _call("artifact_create", {"title": "T", "kind": "markdown", "content": "l1\nl2\nl3"}, conv)
        res = _call("artifact_read", {"id": art["artifact_id"]}, conv)
        assert res["status"] == "success" and "    2| l2" in res["output"]
        res = _call("artifact_read", {"id": art["artifact_id"], "start_line": 3}, conv)
        assert "l1" not in res["output"] and "l3" in res["output"]
        other = turns.create_conversation("Other")["id"]
        assert _call("artifact_read", {"id": art["artifact_id"]}, other)["status"] == "error"

    def test_a_read_copy_with_line_numbers_still_patches(self, conv):
        art = _call("artifact_create", {"title": "T", "kind": "markdown", "content": "keep\nchange me\nkeep"}, conv)
        res = _call("artifact_update", {"id": art["artifact_id"],
                                        "edits": [{"old": "    2| change me", "new": "    2| changed"}]}, conv)
        assert res["status"] == "success"
        assert service.get(art["artifact_id"])["content"] == "keep\nchanged\nkeep"

    def test_descriptions_say_when_to_and_when_not_to(self):
        from primnox2.tools.registry import get
        d = get("artifact_create").description
        assert "Do NOT use it for a short answer" in d and "artifact_update" in d
        assert "artifact_create" in get("artifact_update").description
        assert get("artifact_create").persistent and get("artifact_update").persistent

    def test_not_available_in_an_incognito_chat(self):
        cid = turns.create_conversation("Private", incognito=True)["id"]
        res = _call("artifact_create", {"title": "T", "kind": "markdown", "content": "x"}, cid)
        assert res["status"] == "error" and res["code"] == "unavailable_in_incognito"


# ── a whole turn ─────────────────────────────────────────────────────────────
class TestTurn:
    def test_a_scripted_turn_makes_and_edits_an_artifact(self, conv, events, scripted):
        scripted(
            '<tool name="artifact_create">\n'
            + json.dumps({"title": "Notes page", "kind": "html", "content": PAGE}) + '\n</tool>',
            "I made a page for you.",
        )
        tid = run_turn(conv, "make me a page")
        assert wait_for_turn(tid) == "completed"
        [made] = service.for_turn(tid)
        assert made["title"] == "Notes page" and made["turn_version"] == 1
        assert "artifact.created" in events.kinds(tid)

        scripted(
            '<tool name="artifact_update">\n'
            + json.dumps({"id": made["id"], "edits": [{"old": "One", "new": "Two"}]}) + '\n</tool>',
            "Changed it.",
        )
        tid2 = run_turn(conv, "say Two instead")
        assert wait_for_turn(tid2) == "completed"
        assert service.get(made["id"])["current_version"] == 2
        assert [a["turn_version"] for a in service.for_turn(tid2)] == [2]


# ── routes ───────────────────────────────────────────────────────────────────
@pytest.fixture
def client():
    with TestClient(app_module.app) as c:
        yield c


from primnox2 import app as app_module  # noqa: E402


class TestRoutes:
    def test_list_get_version_restore_rename_delete(self, client, conv):
        art = service.create(conv, "Doc", "markdown", "v1 text")
        service.update(art["id"], content="v2 text")
        aid = art["id"]

        rows = client.get("/artifacts").json()["artifacts"]
        assert aid in [r["id"] for r in rows]
        assert [r["id"] for r in client.get(f"/conversations/{conv}/artifacts").json()["artifacts"]] == [aid]
        assert client.get("/artifacts", params={"q": "doc", "conversation_id": conv}).json()["artifacts"][0]["id"] == aid
        assert client.get("/artifacts", params={"q": "zzz"}).json()["artifacts"] == []

        got = client.get(f"/artifacts/{aid}").json()
        assert got["content"] == "v2 text" and got["version"] == 2 and len(got["versions"]) == 2
        one = client.get(f"/artifacts/{aid}/versions/1").json()
        assert one["content"] == "v1 text" and one["version"] == 1 and one["current_version"] == 2
        assert client.get(f"/artifacts/{aid}", params={"version": 1}).json()["content"] == "v1 text"

        r = client.post(f"/artifacts/{aid}/restore", json={"version": 1})
        assert r.status_code == 200 and r.json()["version"] == 3
        assert client.get(f"/artifacts/{aid}").json()["content"] == "v1 text"

        r = client.patch(f"/artifacts/{aid}", json={"title": "Renamed"})
        assert r.status_code == 200 and r.json()["title"] == "Renamed"

        assert client.delete(f"/artifacts/{aid}").json() == {"id": aid, "deleted": True}
        assert client.get(f"/artifacts/{aid}").status_code == 404

    def test_errors(self, client, conv):
        art = service.create(conv, "T", "markdown", "x")
        aid = art["id"]
        assert client.get("/artifacts/art_nope").status_code == 404
        assert client.get(f"/artifacts/{aid}/versions/9").status_code == 404
        assert client.post("/artifacts/art_nope/restore", json={"version": 1}).status_code == 404
        assert client.post(f"/artifacts/{aid}/restore", json={"version": 9}).status_code == 404
        assert client.post(f"/artifacts/{aid}/restore", json={"version": "one"}).status_code == 422
        assert client.post(f"/artifacts/{aid}/restore", json={}).status_code == 422
        assert client.patch(f"/artifacts/{aid}", json={"title": "  "}).status_code == 400
        assert client.patch(f"/artifacts/{aid}", json={"title": 5}).status_code == 422
        assert client.patch("/artifacts/art_nope", json={"title": "x"}).status_code == 404
        assert client.delete("/artifacts/art_nope").status_code == 404
        assert client.get(f"/artifacts/{aid}").json()["content"] == "x"

    def test_a_cross_origin_page_cannot_delete(self, client, conv):
        art = service.create(conv, "T", "markdown", "x")
        r = client.delete(f"/artifacts/{art['id']}", headers={"Origin": "https://evil.example"})
        assert r.status_code == 403
        assert service.get(art["id"]) is not None

    def test_history_carries_the_artifacts_each_turn_made(self, client, conv):
        tid = turns.create_turn(conv, "make")["turn_id"]
        art = service.create(conv, "Made", "svg", "<svg/>", turn_id=tid)
        rows = client.get(f"/conversations/{conv}/history").json()["turns"]
        row = next(r for r in rows if r["turn_id"] == tid)
        assert row["artifacts"] == [{"id": art["id"], "title": "Made", "kind": "svg", "language": None,
                                     "version": 1, "current_version": 1}]

    def test_route_changes_reach_the_socket_bus(self, client, conv, events):
        art = service.create(conv, "T", "markdown", "a")
        client.post(f"/artifacts/{art['id']}/restore", json={"version": 1})
        client.delete(f"/artifacts/{art['id']}")
        kinds = [e["kind"] for e in events.events if e["kind"].startswith("artifact.")]
        assert kinds == ["artifact.created", "artifact.updated", "artifact.deleted"]


class TestDuplicate:
    def test_a_copy_starts_at_version_one_with_the_current_content(self, conv):
        original = service.create(conv, "Plan", "markdown", "# v1")
        service.update(original["id"], content="# v2")
        copy = service.duplicate(original["id"])
        assert copy["id"] != original["id"]
        assert copy["title"] == "Copy of Plan"
        assert copy["version"] == 1
        assert service.get(copy["id"])["content"] == "# v2"
        assert service.get(original["id"])["version"] == 2

    def test_an_unknown_artifact_is_not_found(self):
        with pytest.raises(KeyError):
            service.duplicate("art_missing")

    def test_the_route_returns_the_copy(self, conv):
        from primnox2.app import app
        original = service.create(conv, "Notes", "markdown", "hello")
        r = TestClient(app).post(f"/artifacts/{original['id']}/duplicate",
                                 headers={"Origin": "http://localhost:5273"})
        assert r.status_code == 200, r.text
        assert r.json()["title"] == "Copy of Notes"


def test_a_diagram_from_a_reply_can_be_saved_as_an_artifact(client, conv):
    r = client.post(f"/conversations/{conv}/artifacts",
                    json={"title": "Flow", "kind": "mermaid", "content": "graph TD; A-->B"})
    assert r.status_code == 200
    aid = r.json()["id"]
    assert client.get(f"/artifacts/{aid}").json()["content"] == "graph TD; A-->B"


def test_saving_into_a_chat_that_does_not_exist_says_why(client):
    r = client.post("/conversations/conv_nope/artifacts",
                    json={"title": "Flow", "kind": "mermaid", "content": "graph TD; A-->B"})
    assert r.status_code == 400 and "incognito" in r.json()["detail"]


def test_user_edits_and_data_round_trip(client, conv):
    aid = client.post(f"/conversations/{conv}/artifacts",
                      json={"title": "Notes", "kind": "markdown", "content": "# A"}).json()["id"]
    assert client.put(f"/artifacts/{aid}/content", json={"content": "# B"}).json()["version"] == 2
    assert client.put(f"/artifacts/{aid}/content", json={"content": "  "}).status_code == 400
    assert client.put(f"/artifacts/{aid}/data", json={"data": {"count": "4"}}).status_code == 200
    assert client.get(f"/artifacts/{aid}/data").json()["data"] == {"count": "4"}
    client.delete(f"/artifacts/{aid}")
    assert client.get(f"/artifacts/{aid}/data").status_code == 404


def test_a_name_a_model_wrote_as_html_is_kept_as_words():
    """The card and the tab said "Kettle &amp; Leaf" (2026-12-22)."""
    from primnox2.chat import turns
    from primnox2.tools import builtins
    from primnox2.tools.registry import ToolContext
    ctx = ToolContext(conversation_id=turns.create_conversation()["id"])
    made = builtins._artifact_create({"title": "Kettle &amp; Leaf", "kind": "html", "content": "<p>Tea</p>"}, ctx)
    assert 'artifact "Kettle & Leaf"' in made["summary"]
    kept = builtins._create_workspace({"kind": "markdown", "title": "Salt &amp; Pepper", "files": {"a.md": "x"}}, ctx)
    assert 'workspace "Salt & Pepper"' in kept["summary"]
    # A name with an ampersand of its own is left alone, and no name is still no name.
    assert builtins._plain_title("R&D; AT&T") == "R&D; AT&T"
    assert builtins._artifact_create({"title": None, "kind": "html", "content": "<p>x</p>"}, ctx)["status"] == "error"


def test_a_model_is_not_shown_a_place_to_put_a_chart():
    """The example said x 300, y 60, on top of the table beside it, and models copied it."""
    from primnox2.tools import registry
    said = registry.get("artifact_create").description
    assert '"charts":[{"kind":"column","range":"A1:B9","title":"Cost"}]' in said and '"y":60' not in said


def test_a_hidden_place_is_not_a_reason_to_guess():
    from primnox2.models import gateway
    assert "[price]" in gateway.PLACEHOLDER_NOTE and "don't guess" in gateway.PLACEHOLDER_NOTE
