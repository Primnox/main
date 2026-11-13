"""Real footage of a control session (launch-video gap 3).

The recorder runs anywhere with a fake screen; the real capture (mss over the
whole desktop) needs a display, and the session that starts and stops it is
Windows-only, so those are exercised in the app.
"""
from __future__ import annotations

import time

import av
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from primnox2.app import app
from primnox2.assets import preview
from primnox2.assets import service as assets
from primnox2.computer import footage
from primnox2.storage import db


def fake_screen(size=(2560, 1440)):
    """A screen whose colour changes every frame, so frames are distinct."""
    state = {"n": 0}

    def opener():
        def grab():
            state["n"] += 1
            return Image.new("RGB", size, ((state["n"] * 20) % 256, 90, 160))
        return grab
    return opener


def test_a_recording_is_an_h264_video_at_real_speed_and_a_sane_size(tmp_path):
    rec = footage.Recorder(tmp_path / "work.mp4", grab=fake_screen(), fps=10)
    rec.start()
    time.sleep(1.2)
    result = rec.stop()
    assert result is not None and result["frames"] >= 5
    with av.open(result["path"]) as video:
        stream = video.streams.video[0]
        frames = list(video.decode(stream))
        assert stream.codec_context.name in ("h264", "mpeg4")
        # 2560 wide is scaled to 1920, and even, as 4:2:0 needs.
        assert (stream.codec_context.width, stream.codec_context.height) == (1920, 1080)
        assert len(frames) == result["frames"]
        # Stamped by when each frame was taken: about 1.2 s long, not frames/fps.
        assert 0.8 <= float(frames[-1].pts * stream.time_base) <= 1.4


def test_nothing_recorded_leaves_no_file(tmp_path):
    def broken():
        raise OSError("no display")
    rec = footage.Recorder(tmp_path / "none.mp4", grab=broken)
    rec.start()
    assert rec.stop() is None and not (tmp_path / "none.mp4").exists()
    assert "no display" in (rec.error or "")


def test_a_session_left_running_stops_at_the_limit(tmp_path):
    rec = footage.Recorder(tmp_path / "long.mp4", grab=fake_screen((640, 360)), fps=10, max_seconds=0.5)
    rec.start()
    time.sleep(1.0)
    assert rec._thread is not None and not rec._thread.is_alive()   # it ended on its own
    assert rec.stop()["seconds"] <= 0.6


def test_off_unless_turned_on(monkeypatch):
    monkeypatch.delenv("PRIMNOX2_RECORD_FOOTAGE", raising=False)
    assert not footage.enabled() and footage.begin("conv_x", None) is False
    monkeypatch.setenv("PRIMNOX2_RECORD_FOOTAGE", "on")
    assert footage.enabled()


def test_the_video_is_kept_with_the_reply_and_the_chat_is_told(tmp_path, conversation, events):
    from primnox2.chat import turns
    turn = turns.create_turn(conversation, "fill in the form")
    rec = footage.Recorder(tmp_path / "Primnox at work.mp4", grab=fake_screen((640, 360)))
    assert footage.begin(conversation, turn["turn_id"], recorder=rec)
    assert footage.begin(conversation, turn["turn_id"], recorder=rec) is False   # one at a time
    time.sleep(0.6)
    asset = footage.finish()
    assert asset is not None and asset["original_name"] == "Primnox at work.mp4"
    assert not (tmp_path / "Primnox at work.mp4").exists()          # moved into the asset store
    saved = events.of_kind("computer.recording.saved", turn["turn_id"])
    assert saved and saved[0]["payload"]["asset_id"] == asset["id"] and saved[0]["payload"]["seconds"] > 0
    assert preview.describe(assets.get(asset["id"]))["kind"] == "video"
    assert footage.finish() is None
    with db.tx() as c:
        c.execute("DELETE FROM assets WHERE id=?", (asset["id"],))


def test_settings_offer_it_off_by_default(monkeypatch):
    monkeypatch.delenv("PRIMNOX2_RECORD_FOOTAGE", raising=False)
    described = TestClient(app).get("/settings").json()
    assert described["defaults"]["computer.record_footage"] == "off"
    assert described["allowed"]["computer.record_footage"] == ["off", "on"]
