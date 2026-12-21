"""read_skill takes a name a letter or two off, when it plainly means one skill.

2026-12-21: DeepSeek V4.1 Flash wrote "prinox-help" for "primnox-help" twice; the
repeat guard ended the turn and the video it was asked for was never made."""
from primnox2.tools.builtins import _near_skill, _read_skill


class _S:
    def __init__(self, name):
        self.name = name


def test_a_misspelt_name_finds_the_one_skill_it_means():
    active = {n: _S(n) for n in ("primnox-help", "motion-graphics", "make-video", "pptx")}
    assert _near_skill("prinox-help", active).name == "primnox-help"
    assert _near_skill("Primnox help", active).name == "primnox-help"
    assert _near_skill("motion-grahpics", active).name == "motion-graphics"


def test_a_vague_or_ambiguous_name_is_still_refused():
    active = {n: _S(n) for n in ("ui-design", "ui-designs", "make-video")}
    assert _near_skill("video", active) is None
    assert _near_skill("ui-desig", active) is None       # close to both: no guess
    assert _near_skill("", active) is None


def test_read_skill_loads_the_real_skill_under_its_real_name():
    out = _read_skill({"name": "prinox-help"}, None)
    assert out["status"] == "success" and out["summary"] == "loaded primnox-help"
