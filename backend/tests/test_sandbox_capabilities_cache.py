"""The sandbox's library list is re-probed after a package is installed.

Relay run, 2026-11-20: pandas was added to the interpreter, but the probe's
answer is cached for a week keyed only on the interpreter's path — so the
model would have kept being told pandas is missing for up to seven days.
The cache now also keys on when the interpreter's package folders changed.
"""
from __future__ import annotations

import json

from primnox2.sandbox import capabilities


def _probe_returns(monkeypatch, caps):
    calls = []

    def fake_execute(**_):
        calls.append(1)
        return {"stdout": "CAPS:" + json.dumps(caps)}

    from primnox2.sandbox import manager
    monkeypatch.setattr(manager, "execute", fake_execute)
    return calls


def test_a_package_change_throws_the_cached_answer_away(monkeypatch, tmp_path):
    monkeypatch.setattr(capabilities, "_cache_path", lambda: tmp_path / "caps.json")
    monkeypatch.setattr(capabilities, "_memo", None)
    stamp = {"value": "100"}
    monkeypatch.setattr(capabilities, "_packages_stamp", lambda: stamp["value"])

    calls = _probe_returns(monkeypatch, {"pandas": False})
    assert capabilities.detect()["pandas"] is False

    monkeypatch.setattr(capabilities, "_memo", None)        # a later launch
    assert capabilities.detect()["pandas"] is False and len(calls) == 1   # cache hit

    stamp["value"] = "200"                                 # pip install pandas
    monkeypatch.setattr(capabilities, "_memo", None)
    calls = _probe_returns(monkeypatch, {"pandas": True})
    assert capabilities.detect()["pandas"] is True and len(calls) == 1


def test_the_stamp_reflects_this_interpreters_package_folders():
    assert capabilities._packages_stamp()
