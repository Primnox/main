"""The folder a new project gets, named from what was asked for."""
from __future__ import annotations

import pytest

from primnox2.coding import project


@pytest.mark.parametrize("said, name", [
    ("A page for my", "A page for my"),
    ("मेरी दुकान का पेज", "मेरी दुकान का पेज"),       # it was "Untitled …": only English letters were kept
    ("page: shop/cafe?", "page shopcafe"),
    ("..\\..\\up", "up"),
    ("aux", "Project aux"),                          # Windows keeps this name for itself
    ("con.txt", "Project con.txt"),
])
def test_it_is_named_from_the_request(tmp_path, monkeypatch, said, name):
    monkeypatch.setattr(project, "NEW_PROJECTS", tmp_path / "Primnox projects")
    made = project.new_project(said)
    assert made.name == name
    assert made.parent == tmp_path / "Primnox projects" and made.is_dir()
    assert project.new_project(said).name == f"{name} 2"        # never one that is already there


def test_with_nothing_to_name_it_from_it_has_the_time(tmp_path, monkeypatch):
    monkeypatch.setattr(project, "NEW_PROJECTS", tmp_path)
    assert project.new_project("???").name.startswith("Untitled 2")
