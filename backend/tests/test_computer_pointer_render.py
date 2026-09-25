"""How the agent's pointer is drawn.

Seen on screen on 2026-09-25: the pointer looked low-res. It was drawn with
Pillow's plain shape drawing, which does not antialias, and its label in
Pillow's built-in fallback font — jagged edges and pixel text at 1:1, on a
display at 100% scaling, so nothing was stretching it.
"""
from __future__ import annotations

from primnox2.computer import pointer

COLOUR = (99, 102, 241)


def test_the_pointer_has_smooth_edges():
    """An aliased drawing has a handful of alpha values (0, the fills, the
    outline); an antialiased one has a ramp of them along every edge."""
    image = pointer._render("Primnox", COLOUR)
    assert image.size == (pointer.WIDTH, pointer.HEIGHT)
    distinct = sum(1 for count in image.getchannel("A").histogram() if count)
    assert distinct > 40, distinct


def test_the_label_is_set_in_segoe_ui():
    assert pointer._font(12).getname()[0] == "Segoe UI"
