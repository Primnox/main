from primnox2.coding import doctor


def test_one_is_said_as_one():
    assert doctor._count(1, "rule") == "1 rule"
    assert doctor._count(0, "hook") == "0 hooks"
    assert doctor._count(1, "rule or hook", "rules or hooks") == "1 rule or hook"
    assert doctor._count(3, "rule or hook", "rules or hooks") == "3 rules or hooks"
