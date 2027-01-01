"""`primnox` on the person's PATH: added once, everything else as it was, and out for good when they take it out."""
from __future__ import annotations

import contextlib

import pytest

from primnox2 import on_path

OLD = r"%USERPROFILE%\bin;C:\Tools\;C:\Program Files\Git\cmd"
HERE = r"C:\Users\sam\AppData\Local\Primnox\primnox_backend"


@pytest.fixture(autouse=True)
def told(monkeypatch):
    """Nothing here changes a real PATH, so no window is told of one."""
    said = []
    monkeypatch.setattr(on_path, "_tell_windows", lambda: said.append(1))
    return said


tell_for_real = on_path._tell_windows


def test_windows_is_told_when_it_changed_and_only_then(told):
    r = Registry(OLD)
    on_path.change("add", HERE, r)
    on_path.change("add", HERE, r)
    assert told == [1]


def test_telling_windows_works_after_another_library_set_the_call_up():
    import ctypes
    if hasattr(ctypes, "windll"):
        ctypes.windll.user32.SendMessageTimeoutW.argtypes = [ctypes.c_void_p] * 7
    tell_for_real()


class Registry:
    HKEY_CURRENT_USER, REG_SZ, REG_EXPAND_SZ, REG_BINARY = "HKCU", 1, 2, 3

    def __init__(self, path=None, kind=2):
        self.keys = {"Environment": {} if path is None else {"Path": (path, kind)}, on_path._OURS: {}}

    @contextlib.contextmanager
    def CreateKey(self, _root, name):
        yield self.keys[name]

    def QueryValueEx(self, key, name):
        if name not in key:
            raise FileNotFoundError(name)
        return key[name]

    def SetValueEx(self, key, name, _zero, kind, value):
        key[name] = (value, kind)

    def DeleteValue(self, key, name):
        del key[name]

    @property
    def path(self):
        return self.keys["Environment"].get("Path")


def test_it_goes_at_the_end_once_and_nothing_else_changes():
    r = Registry(OLD)
    assert on_path.change("add", HERE, r) and r.path == (f"{OLD};{HERE}".replace("Tools\\;", "Tools\\;"), 2)
    assert not on_path.change("add", HERE, r) and r.path[0].count("primnox_backend") == 1
    assert on_path.change("remove", HERE, r) and r.path == (OLD, 2) and not r.keys[on_path._OURS]


@pytest.mark.parametrize("path, kind, after", [(None, 2, (HERE, 2)), ("", 1, (HERE, 1)), ("C:\\a;", 1, (f"C:\\a;{HERE}", 1)), ("x" * 6000, 2, (f"{'x' * 6000};{HERE}", 2))])
def test_a_path_that_is_empty_or_very_long(path, kind, after):
    r = Registry(path, kind)
    assert on_path.change("add", HERE, r) and r.path == after


@pytest.mark.parametrize("path, kind", [(b"\x00\x01", 3), (["a"], 7)])
def test_what_is_no_path_is_left_alone(path, kind):
    r = Registry(path, kind)
    assert not on_path.change("add", HERE, r) and not on_path.change("remove", HERE, r) and r.path == (path, kind)


def test_taken_out_by_the_person_it_stays_out():
    r = Registry(OLD)
    on_path.change("add", HERE, r)
    r.keys["Environment"]["Path"] = (OLD, 2)
    assert not on_path.change("add", HERE, r) and r.path == (OLD, 2)
    on_path.change("remove", HERE, r)                               # uninstalled, and installed again some day
    assert on_path.change("add", HERE, r) and r.path[0].endswith(HERE)


def test_put_there_by_hand_with_a_slash_it_counts_as_there():
    r = Registry(f"{OLD};{HERE.upper()}\\")
    assert not on_path.change("add", HERE, r) and not r.path[0].endswith(HERE)


def test_installed_somewhere_else_the_old_place_goes():
    r = Registry(OLD)
    on_path.change("add", HERE, r)
    assert on_path.change("add", r"D:\Primnox\primnox_backend", r) and r.path == (rf"{OLD};D:\Primnox\primnox_backend", 2)


def test_only_the_two_words_do_anything(monkeypatch):
    done = []
    monkeypatch.setattr(on_path, "change", lambda what, *_a: done.append(what))
    monkeypatch.setattr(on_path.os, "name", "nt")
    assert [on_path.main(a) for a in ([], ["all"], ["add"], ["remove"])] == [2, 2, 0, 0] and done == ["add", "remove"]
