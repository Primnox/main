"""Python libraries for the sandbox (sandbox/pylibs.py).

Packaged alpha.3 on a plain python.org install, 2026-12-20: every probed
library was missing, the prompt said nothing, and the model's
`from PIL import ImageFont` failed. Now the model is told what is missing,
and Settings installs them into Primnox's own folder."""
from __future__ import annotations

import json
import subprocess

from primnox2.sandbox import appcontainer, capabilities, pylibs


def _caps(monkeypatch, tmp_path, caps):
    monkeypatch.setattr(capabilities, "_cache_path", lambda: tmp_path / "caps.json")
    monkeypatch.setattr(capabilities, "_memo", None)
    from primnox2.sandbox import manager
    monkeypatch.setattr(manager, "execute", lambda **_: {"stdout": "CAPS:" + json.dumps(caps)})
    capabilities.detect()


def test_the_model_is_told_what_is_missing(monkeypatch, tmp_path):
    _caps(monkeypatch, tmp_path, {m: False for m in capabilities.PROBES})
    line = capabilities.describe()
    assert "NOT installed" in line and "Pillow" in line and "pandas" in line
    assert "Settings › General › Python libraries" in line
    assert "already installed" not in line


def test_nothing_missing_says_only_what_is_there(monkeypatch, tmp_path):
    _caps(monkeypatch, tmp_path, {m: True for m in capabilities.PROBES})
    line = capabilities.describe()
    assert "already installed" in line and "NOT installed" not in line


def test_forget_makes_the_next_turn_probe_again(monkeypatch, tmp_path):
    _caps(monkeypatch, tmp_path, {"pandas": False})
    assert (tmp_path / "caps.json").exists()
    capabilities.forget()
    assert capabilities._memo is None and not (tmp_path / "caps.json").exists()


def _libs(monkeypatch, tmp_path, *, filled=True):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    pylibs._tag.cache_clear()
    monkeypatch.setattr(pylibs, "_tag", lambda exe: "cp311")
    d = tmp_path / "Primnox2" / "pylibs" / "cp311"
    if filled:
        (d / "PIL").mkdir(parents=True)
    return d


def test_the_folder_is_primnoxs_own_and_per_python_version(monkeypatch, tmp_path):
    d = _libs(monkeypatch, tmp_path)
    assert pylibs.installed_folder() == d
    assert pylibs.stamp()


def test_an_empty_or_absent_folder_changes_nothing(monkeypatch, tmp_path):
    _libs(monkeypatch, tmp_path, filled=False)
    assert pylibs.installed_folder() is None
    assert pylibs.preamble() == "" and pylibs.stamp() == ""


def test_the_sandbox_wrapper_imports_from_the_folder(monkeypatch, tmp_path):
    d = _libs(monkeypatch, tmp_path)
    session = tmp_path / "exec"
    session.mkdir()
    appcontainer.build_command("python", "print(1)", session)
    wrapper = (session / appcontainer.WRAPPER_PY).read_text(encoding="utf-8")
    assert f"site.addsitedir(r'{d}')" in wrapper
    compile(wrapper, "wrapper", "exec")


def test_the_container_is_granted_the_folder(monkeypatch, tmp_path):
    d = _libs(monkeypatch, tmp_path)
    assert d in appcontainer._interpreter_dirs()


def test_install_uses_pip_target_never_the_users_python(monkeypatch, tmp_path):
    d = _libs(monkeypatch, tmp_path, filled=False)
    ran = {}

    def fake_run(cmd, **_):
        ran["cmd"] = cmd
        (d / "PIL").mkdir(parents=True)
        return subprocess.CompletedProcess(cmd, 0, "Successfully installed pillow", "")

    monkeypatch.setattr(pylibs.subprocess, "run", fake_run)
    monkeypatch.setattr(appcontainer, "ensure_provisioned", lambda: True)
    forgot = []
    monkeypatch.setattr(capabilities, "forget", lambda: forgot.append(1))
    monkeypatch.setattr(pylibs, "_state", {"installing": True, "error": "", "log": ""})
    pylibs._install()
    cmd = ran["cmd"]
    assert cmd[1:4] == ["-m", "pip", "install"]
    assert cmd[cmd.index("--target") + 1] == str(d)
    assert "pillow" in cmd and "pandas" in cmd
    assert pylibs.status()["installing"] is False and pylibs.status()["error"] == ""
    assert forgot == [1]


def test_a_failed_install_says_what_to_do(monkeypatch, tmp_path):
    _libs(monkeypatch, tmp_path, filled=False)
    monkeypatch.setattr(pylibs.subprocess, "run",
                        lambda cmd, **_: subprocess.CompletedProcess(cmd, 1, "", "/python.exe: No module named pip"))
    monkeypatch.setattr(pylibs, "_state", {"installing": True, "error": "", "log": ""})
    pylibs._install()
    error = pylibs.status()["error"]
    assert "no pip" in error and "python.org" in error


def test_sandboxed_python_imports_from_the_folder(sandbox_ready, monkeypatch, tmp_path):
    """The real AppContainer: a module in the libraries folder imports, which
    takes both the read grant and the wrapper's site.addsitedir."""
    from primnox2.sandbox import manager, permissions
    # The usual grants first, while the fingerprint is still the usual one.
    # Through ensure_provisioned with the folder below in place, it would change
    # the machine-wide record, and the next sandbox run (the next suite too)
    # would re-grant the whole Python folder: about five minutes, which pushed
    # test_blank_replies past its limit. So the folder is granted on its own.
    appcontainer.ensure_provisioned()
    base = tmp_path / "pylibs"
    d = base / "cp311"
    d.mkdir(parents=True)
    (d / "primnox_pylibs_probe.py").write_text("VALUE = 'from the libraries folder'\n", encoding="utf-8")
    appcontainer._icacls_grant(d, appcontainer.sid_string(), read_only=True)
    pylibs._tag.cache_clear()
    monkeypatch.setattr(pylibs, "_base", lambda: base)
    monkeypatch.setattr(pylibs, "_tag", lambda exe: "cp311")
    monkeypatch.setattr(appcontainer, "interpreter_grants_current", lambda: True)
    out = manager.execute(code="import primnox_pylibs_probe as p; print(p.VALUE)", runtime="python",
                          manifest=permissions.manifest_for("python", permissions.SAFE, timeout_s=60))
    assert "from the libraries folder" in (out.get("stdout") or ""), out.get("stderr")
