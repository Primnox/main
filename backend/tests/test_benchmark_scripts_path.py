import sys

from primnox2.benchmark import service


def test_the_scripts_folder_is_added_once():
    # Other tests may have put it there already; what matters is that building
    # reports never adds it again.
    service._scripts_importable()
    before = sys.path.count(str(service.SCRIPTS))
    for _ in range(3):
        service._scripts_importable()
    assert before >= 1 and sys.path.count(str(service.SCRIPTS)) == before
