"""open_item: showing the user a page, a folder or a document (tools/opening.py).

Measured with Ornith-1.5 9B on 2026-09-26: "search youtube for lofi hip hop"
was read as text with fetch_url and came back empty, and "open my
screenshots folder" became a bare File Explorer to click through."""
from __future__ import annotations

import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows known folders")

from primnox2.tools import files, opening, registry  # noqa: E402
from primnox2.tools.registry import ToolContext  # noqa: E402


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Known folders inside a temp dir, so nothing real is opened."""
    roots = {key: tmp_path / name for key, name in
             (("desktop", "Desktop"), ("documents", "Documents"), ("downloads", "Downloads"),
              ("pictures", "Pictures"), ("music", "Music"), ("videos", "Videos"))}
    for root in roots.values():
        root.mkdir()
    (roots["pictures"] / "Screenshots").mkdir()
    (roots["documents"] / "report.pdf").write_bytes(b"%PDF")
    (roots["downloads"] / "setup.exe").write_bytes(b"MZ")
    (roots["desktop"] / "Arc.lnk").write_bytes(b"L")
    monkeypatch.setattr(files, "roots", lambda: roots)
    opened: list[str] = []
    monkeypatch.setattr(opening.os, "startfile", lambda target: opened.append(target), raising=False)
    monkeypatch.setattr(opening, "_folder_window", lambda path, before: None)
    return roots, opened


def call(target: str) -> dict:
    return opening._open_item({"target": target}, ToolContext(conversation_id="conv_open"))


def test_a_youtube_search_opens_in_the_browser(home):
    _, opened = home
    result = call("https://www.youtube.com/results?search_query=lofi+hip+hop")
    assert result["status"] == "success" and "default browser" in result["summary"]
    assert opened == ["https://www.youtube.com/results?search_query=lofi+hip+hop"]


def test_a_known_folder_opens_in_file_explorer(home):
    roots, opened = home
    result = call("Pictures/Screenshots")
    assert result["status"] == "success" and "File Explorer" in result["summary"]
    assert opened == [str(roots["pictures"] / "Screenshots")]


def test_a_document_opens_in_its_app(home):
    roots, opened = home
    assert call("Documents/report.pdf")["status"] == "success"
    assert opened == [str(roots["documents"] / "report.pdf")]


@pytest.mark.parametrize("target", ["Downloads/setup.exe", "Desktop/Arc.lnk"])
def test_nothing_that_runs_is_opened(home, target):
    _, opened = home
    result = call(target)
    assert result["status"] == "error" and "launch_app" in result["summary"]
    assert opened == []


@pytest.mark.parametrize("target", ["mailto:someone@example.com", "file:///C:/Windows/notepad.exe",
                                    "ms-settings:privacy", "https://"])
def test_only_complete_web_addresses(home, target):
    _, opened = home
    assert call(target)["status"] == "error"
    assert opened == []


def test_outside_the_known_folders_is_refused(home):
    _, opened = home
    result = call("C:/Windows/System32")
    assert result["status"] == "error" and "outside the folders Primnox can open" in result["summary"]
    assert opened == []


def test_a_missing_path_says_so(home):
    assert "does not exist" in call("Documents/nope.txt")["summary"]


def test_the_card_says_what_will_open(home):
    assert opening._describe({"target": "https://example.com/a"}) == \
        "Open https://example.com/a in your browser? It opens as a new tab."
    assert opening._describe({"target": "Pictures/Screenshots"}).startswith("Open Pictures")


def test_it_asks_every_time_and_is_never_narrowed_away():
    spec = next(s for s in registry.all_specs() if s.name == "open_item")
    assert spec.always_ask
    assert "open_item" in registry.ALWAYS_ADVERTISED
