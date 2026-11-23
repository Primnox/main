from grades import average, letter


def test_boundaries():
    assert letter(90) == "A"
    assert letter(80) == "B"
    assert letter(70) == "C"
    assert letter(60) == "D"
    assert letter(59) == "F"


def test_average_empty_list_is_zero():
    assert average([]) == 0


def test_average():
    assert average([80, 90, 100]) == 90
