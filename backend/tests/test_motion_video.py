"""Videos: animated pieces (motion-graphics skill) and video files (make-video).

A request for an animation goes to motion-graphics, which builds a page that
plays in the panel and saves itself as a video; a request for a file format
goes to make-video, which renders one in the sandbox. Video and audio files
open in a player.
"""
import pytest

from primnox2.assets import preview
from primnox2.skills import loader


@pytest.mark.parametrize("ask, skill", [
    ("make me a video about how DNS works", "motion-graphics"),
    ("create a video explaining recursion", "motion-graphics"),
    ("animate how a hash map grows", "motion-graphics"),
    ("motion graphics for our launch", "motion-graphics"),
    ("an animated explainer of TCP", "motion-graphics"),
    ("make a video about DNS with music", "motion-graphics"),
    ("render it as an mp4", "motion-graphics"),   # the kit's Save video makes the MP4
    ("make a launch video for my app", "motion-graphics"),
    ("make me a lofi beat", "music"),
    ("make a song for a rainy evening", "music"),
    ("make a jingle for my podcast", "music"),
    ("make a gif of a bouncing ball", "make-video"),
])
def test_video_requests_pick_the_right_skill(ask, skill):
    assert [s.name for s in loader.select(ask)] == [skill]


@pytest.mark.parametrize("ask", ["what is a video codec", "my video call keeps dropping",
                                 "explain photosynthesis", "help me with music theory",
                                 "compose an email to my boss", "fine-tune a model"])
def test_talk_about_video_or_music_loads_none(ask):
    names = [s.name for s in loader.select(ask)]
    assert not {"motion-graphics", "make-video", "music"} & set(names)


def test_motion_graphics_uses_the_kit_and_the_kit_has_the_engine():
    """2026-12-21: the skill carried a 400-line template and, asked for an MP4, sent the
    model to write Pillow code (30,000 characters, a slide show). Now the page names
    the kit and writes scenes; the engine lives in frontend/src/app/kits/motion.js."""
    import re
    from pathlib import Path

    body = loader.get("motion-graphics").body
    assert "https://primnox.tech/kit/motion.js" in body and "Motion.film" in body and "artifact_create" in body
    kit = (Path(__file__).parents[2] / "frontend" / "src" / "app" / "kits" / "motion.js").read_text(encoding="utf-8")
    for part in ("MediaRecorder", "captureStream", "pnxVideo", "audioWav", "window.Motion"):
        assert part in kit, part
    # Every scene type the skill's table names is one the kit draws.
    table = re.findall(r"^\| `(\w+)`(?: / `(\w+)`)? \|", body, re.M)
    names = {n for pair in table for n in pair if n}
    assert {"hook", "words", "chat", "code", "list", "cards", "stat", "split", "logo"} <= names
    for name in names:
        assert re.search(rf"\bR\.{name}\s*=", kit), name
    # And every cut the skill offers.
    for cut in ("punch", "whip", "flash", "wipe", "zoom"):
        assert f"'{cut}'" in kit, cut


@pytest.mark.parametrize("name, kind", [
    ("clip.mp4", "video"), ("clip.webm", "video"), ("clip.MOV", "video"),
    ("voice.mp3", "audio"), ("voice.wav", "audio"),
])
def test_media_opens_in_a_player(name, kind):
    assert preview.describe({"id": "a1", "original_name": name, "path": "/nope"})["kind"] == kind


def test_media_by_mime_alone():
    assert preview.describe({"id": "a1", "original_name": "x", "mime": "video/mp4"})["kind"] == "video"
