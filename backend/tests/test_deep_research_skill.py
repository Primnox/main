"""Research is a skill: plan, search each question, check, then write with sources."""
from primnox2.skills import loader


def test_the_skill_exists_and_teaches_the_four_passes():
    skill = loader.get("deep-research")
    assert skill is not None
    body = skill.body if hasattr(skill, "body") else str(skill)
    for word in ("Plan", "Search", "Check", "Write", "Gotchas", "web_search", "fetch_url"):
        assert word in body


def test_it_is_in_the_index_without_blowing_the_budget():
    index = loader.index()
    assert "deep-research" in index
    assert len(index) < 1600
