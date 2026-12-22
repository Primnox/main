"""Linux isolation — bubblewrap (`bwrap`), the sandbox Flatpak runs apps in.

The Linux counterpart of appcontainer.py, held to the same standard as
permissions.py: what it enforces was measured on this code, not assumed
(2026-11-19, bwrap 0.9.0, kernel 6.18, as an unprivileged user and as root).

  network      enforced. A new network namespace with nothing in it but `lo`:
               socket.create_connection() raises OSError.
  filesystem   enforced. A fresh, read-only root (--remount-ro / and /tmp; only
               the execution directory is writable) holding /usr, the interpreter and Node
               read-only, and the execution's own directory read-write. Nothing
               else exists — the user's home, this repository, /root and
               /etc/shadow all raise FileNotFoundError, not PermissionError.
               Sibling executions are not mounted, so they are not there.
  environment  enforced. --clearenv: nothing of the backend's environment
               (API keys included) reaches the script except what _environment
               sets.
  processes    a PID namespace; the script sees only its own processes. The
               count is capped with RLIMIT_NPROC — relative to what the user
               already runs, see _nproc_ceiling. NOT enforced when the backend
               itself runs as root, which the kernel exempts: measured 30,000+
               forks there against 60 as an ordinary user.
  memory_mb    enforced via RLIMIT_DATA: the allocation raises MemoryError in
               the script. Not RLIMIT_AS, which V8 exceeds by reserving its
               heap before running a line.
  cpu_cores    enforced as CPU affinity. os.cpu_count() still reports every
               core, as on Windows; sched_getaffinity() reports the cap.
  disk_mb      per file by RLIMIT_FSIZE (the write fails with EFBIG), and for
               the directory as a whole by the supervisor's poll and recheck —
               best effort, exactly as on Windows.
  privileges   every capability dropped, no further user namespaces, a new
               session (no TIOCSTI into a terminal), and the whole namespace
               dies with the backend.

No seccomp filter beyond bwrap's own, so the kernel's syscall surface is the
residual risk — the same class of residual AppContainer leaves on Windows.
"""
from __future__ import annotations

import functools
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .interpreter import python_executable
from .permissions import Manifest
from .workspace import SCRIPT_NAMES

BACKEND = "bubblewrap"

# What `~` resolves to inside. Set, so `Path.home()` works and matplotlib can
# import; unreachable, so "~/Desktop/x" fails loudly instead of becoming a
# folder named `~` in the workspace (the Windows bug appcontainer.py records).
NO_HOME = "/sandbox-cannot-reach-the-users-files"

# Processes and threads an execution may add on top of what its user already
# runs. pandas with a thread pool is a few dozen; a fork bomb is unbounded.
SANDBOX_TASKS = 256

# /tmp exists so libraries that insist on it work, but it is memory, small, and
# thrown away — TMPDIR points into the workspace, where files are kept.
TMP_BYTES = 64 * 1024 * 1024

# Present on every glibc system worth running on; -try, so a minimal image
# missing one still starts.
_ETC = ("ld.so.cache", "ld.so.conf", "ld.so.conf.d", "alternatives", "fonts",
        "localtime", "mime.types")

# Sets the limits on itself, then becomes the runtime. Inside the sandbox
# rather than as a preexec_fn: the backend is threaded, and Python code run
# between fork and exec in a threaded process can deadlock on a lock another
# thread held at the fork. Lowering one's own limits needs no privilege.
_LAUNCHER = (
    "import json,os,resource,sys\n"
    "c=json.loads(sys.argv[1])\n"
    "for n,v in c['rlimits'].items():\n"
    "  r=getattr(resource,n); resource.setrlimit(r,(v,v))\n"
    "if c['cpus']: os.sched_setaffinity(0,c['cpus'])\n"
    "os.execv(sys.argv[2],sys.argv[2:])\n"
)


class Unavailable(RuntimeError):
    pass


def _bwrap() -> str | None:
    return shutil.which("bwrap")


def _node() -> str | None:
    found = shutil.which("node")
    return os.path.realpath(found) if found else None


def _prefix_of(executable: str) -> Path:
    """`/opt/node22/bin/node` -> `/opt/node22`: the tree the runtime loads from."""
    return Path(os.path.realpath(executable)).parent.parent


def _read_only_trees() -> list[Path]:
    """The interpreter's own trees, outside /usr. A venv inside a home
    directory is mounted alone — never the home directory around it."""
    trees: list[Path] = []
    candidates = [sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix]
    try:
        candidates.append(str(_prefix_of(python_executable())))
    except Exception:
        pass
    node = _node()
    if node:
        candidates.append(str(_prefix_of(node)))
    for raw in candidates:
        path = Path(os.path.realpath(raw))
        if not path.is_dir() or path == Path("/") or path.is_relative_to("/usr"):
            continue
        if any(path == t or path.is_relative_to(t) for t in trees):
            continue
        trees = [t for t in trees if not t.is_relative_to(path)] + [path]
    return sorted(trees)


def _root_args() -> list[str]:
    args = ["--ro-bind", "/usr", "/usr"]
    for name in ("bin", "sbin", "lib", "lib32", "lib64", "libx32"):
        top = Path("/") / name
        if top.is_symlink():
            args += ["--symlink", os.readlink(top), str(top)]
        elif top.is_dir():
            args += ["--ro-bind", str(top), str(top)]
    for name in _ETC:
        args += ["--ro-bind-try", f"/etc/{name}", f"/etc/{name}"]
    for tree in _read_only_trees():
        args += ["--ro-bind", str(tree), str(tree)]
    return args


def _environment(directory: Path) -> dict[str, str]:
    temp = str(directory / "temp")
    path = [str(Path(python_executable()).parent)]
    node = _node()
    if node:
        path.append(str(Path(node).parent))
    path += ["/usr/local/bin", "/usr/bin", "/bin"]
    return {
        "PATH": os.pathsep.join(dict.fromkeys(path)),
        "HOME": NO_HOME,
        "TMPDIR": temp, "TEMP": temp, "TMP": temp,
        "MPLCONFIGDIR": temp,
        "LANG": "C.UTF-8",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def _runtime_command(runtime: str, directory: Path) -> list[str]:
    script = str(directory / SCRIPT_NAMES[runtime])
    if runtime == "python":
        # Not -I: it leaves the script's own folder off the path, so `import primnox_docs`, or any file
        # beside the script, failed on Linux only (2026-12-22). What -I keeps out, a script's surroundings
        # and the user's own packages, isn't there: the environment is ours and there is no home.
        return [python_executable(), "-u", script]
    if runtime == "node":
        node = _node()
        if not node:
            raise Unavailable("Running JavaScript needs Node.js installed on this computer.")
        return [node, "--preserve-symlinks", "--preserve-symlinks-main", script]
    if runtime == "shell":
        return ["/bin/sh", script]
    raise ValueError(f"unknown runtime {runtime!r}")


def _user_tasks(uid: int) -> int:
    """Threads the user runs right now — what RLIMIT_NPROC actually counts."""
    total = 0
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit():
            continue
        try:
            with open(f"/proc/{entry.name}/status", encoding="ascii", errors="replace") as fh:
                real_uid = threads = None
                for line in fh:
                    if line.startswith("Uid:"):
                        real_uid = int(line.split()[1])
                    elif line.startswith("Threads:"):
                        threads = int(line.split()[1])
                if real_uid == uid and threads:
                    total += threads
        except (OSError, ValueError, IndexError):
            continue
    return total


def _nproc_ceiling() -> int | None:
    """RLIMIT_NPROC for this launch, or None where it would mean nothing.

    The limit counts every process of the user, not the sandbox's: measured
    with 120 unrelated processes running, a fixed cap of 64 refused to even
    create the namespace. So the ceiling is what the user runs now plus the
    sandbox's allowance — a fork bomb gets SANDBOX_TASKS, a busy desktop is
    unaffected. Root is exempt from the limit altogether.
    """
    uid = os.getuid()
    if uid == 0:
        return None
    return _user_tasks(uid) + SANDBOX_TASKS


def _limits(manifest: Manifest) -> dict:
    mb = 1024 * 1024
    rlimits = {"RLIMIT_CORE": 0, "RLIMIT_DATA": int(manifest.memory_mb) * mb}
    if manifest.disk_mb:
        rlimits["RLIMIT_FSIZE"] = int(manifest.disk_mb) * mb
    ceiling = _nproc_ceiling()
    if ceiling is not None:
        rlimits["RLIMIT_NPROC"] = ceiling
    cpus: list[int] = []
    if manifest.cpu_cores:
        allowed = sorted(os.sched_getaffinity(0))
        cpus = allowed[:max(1, int(manifest.cpu_cores))]
    return {"rlimits": rlimits, "cpus": cpus}


def _traverse_only(directory: Path) -> list[str]:
    """Directories bwrap made on the way to the workspace can be entered, not
    listed — the Windows ACLs do the same — so the script cannot enumerate its
    parent. Mode 0111: the owner is subject to it too, and the capability that
    would override it is dropped. Skipped for "/" and "/tmp", which are mounts."""
    return [arg for parent in directory.parents if str(parent) not in ("/", "/tmp")
            for arg in ("--chmod", "0111", str(parent))]


def command(directory: Path, runtime: str, manifest: Manifest) -> tuple[list[str], dict[str, str]]:
    """The full command line, and the (empty-of-secrets) environment for bwrap
    itself. The script's own environment is set inside, by --setenv."""
    bwrap = _bwrap()
    if not bwrap:
        raise Unavailable("bubblewrap (bwrap) is not installed.")
    directory = Path(os.path.realpath(directory))
    args = [
        bwrap,
        # --unshare-all only TRIES a user namespace; --disable-userns needs a
        # real one, and with none the probe fails and execution is refused.
        "--unshare-all", "--unshare-user", "--disable-userns",
        "--die-with-parent", "--new-session",
        "--cap-drop", "ALL",
        "--hostname", "sandbox",
        "--clearenv",
    ]
    for key, value in _environment(directory).items():
        args += ["--setenv", key, value]
    # /tmp first: a Python that lives in it (a virtual environment can be anywhere) was
    # covered by the empty one, and the sandbox was "unavailable" on that computer.
    args += ["--size", str(TMP_BYTES), "--tmpfs", "/tmp"]
    args += _root_args()
    args += [
        "--proc", "/proc",
        "--dev", "/dev",
        "--bind", str(directory), str(directory),
        *_traverse_only(directory),
        # The new root is a writable tmpfs: without this, makedirs("~/Desktop/x")
        # succeeds into a throwaway area and the files vanish, and the model
        # tells the user they are on their Desktop. Remounting only "/" leaves
        # the execution directory (its own bind mount) writable. /tmp is remounted
        # too: the workspace lives under it, so bwrap makes its parent directories
        # inside that tmpfs, and "../escaped.txt" would otherwise write into them
        # (measured). Scratch space is TMPDIR, inside the workspace.
        "--remount-ro", "/tmp",
        "--remount-ro", "/",
        "--chdir", str(directory),
        "--",
        python_executable(), "-I", "-S", "-c", _LAUNCHER, json.dumps(_limits(manifest)),
        *_runtime_command(runtime, directory),
    ]
    return args, {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}


@functools.lru_cache(maxsize=1)
def available() -> bool:
    """bwrap is installed AND can build the sandbox here.

    Installed is not enough: Ubuntu 24.04's AppArmor, a container without user
    namespaces, or a kernel with them switched off all leave a bwrap that
    exits 1 before running anything. So the probe is a real launch.
    """
    if not sys.platform.startswith("linux") or not _bwrap():
        return False
    import tempfile

    from .permissions import manifest_for
    with tempfile.TemporaryDirectory(prefix="primnox-bwrap-probe-") as probe:
        (Path(probe) / SCRIPT_NAMES["python"]).write_text("pass\n", encoding="utf-8")
        try:
            args, env = command(Path(probe), "python", manifest_for("python"))
            result = subprocess.run(args, env=env, capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError, Unavailable):
            return False
    return result.returncode == 0
