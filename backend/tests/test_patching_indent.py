"""An edit whose `old` has the wrong indentation still has to leave code that
runs. It matched loosely and then pasted `new` in exactly as the model sent it."""
import pytest

from primnox2.tools import patching

SRC = "def total(xs):\n    s = 0\n    for x in xs:\n        s += x\n    return s\n"
WANT = SRC.replace("s += x\n", "s += x * 2\n")


@pytest.mark.parametrize("old,new", [
    # indentation dropped from old, kept relative in new
    ("for x in xs:\ns += x", "for x in xs:\n    s += x * 2"),
    # both sent with one level too little on the inner line
    ("    for x in xs:\n    s += x", "    for x in xs:\n    s += x * 2"),
    # the whole block sent flush left
    ("for x in xs:\n    s += x", "for x in xs:\n    s += x * 2"),
    # the whole block sent too deep
    ("        for x in xs:\n            s += x", "        for x in xs:\n            s += x * 2"),
    # old is wrong but new is already right
    ("for x in xs:\n    s += x", "    for x in xs:\n        s += x * 2"),
])
def test_a_loose_match_keeps_the_files_indentation(old, new):
    out, _ = patching.apply(SRC, old, new)
    assert out == WANT


def test_adding_lines_to_a_flush_left_copy():
    out, _ = patching.apply(SRC, "return s ", "s += 1\nreturn s")
    assert out == SRC.replace("    return s\n", "    s += 1\n    return s\n")


def test_an_exact_match_is_pasted_as_sent():
    out, how = patching.apply(SRC, "    return s", "return s")
    assert how == "exact"
    assert out.endswith("\nreturn s\n")


def test_windows_line_endings_stay_windows():
    out, _ = patching.apply("a = 1\r\nb = 2\r\nc = 3\r\n", "a = 1\nb = 2", "a = 10\nb = 20")
    assert out == "a = 10\r\nb = 20\r\nc = 3\r\n"


def test_an_edit_that_changes_nothing_does_not_sink_the_others():
    from primnox2.artifacts.service import apply_edits

    edits = [{"old": "a = 1", "new": "a = 1"}, {"old": "b = 2", "new": "b = 3"}]
    assert apply_edits("a = 1\nb = 2\n", edits) == "a = 1\nb = 3\n"


def test_a_batch_that_changes_nothing_at_all_is_still_refused():
    import pytest

    from primnox2.artifacts.service import ArtifactError, apply_edits

    with pytest.raises(ArtifactError):
        apply_edits("a = 1\n", [{"old": "a = 1", "new": "a = 1"}])
