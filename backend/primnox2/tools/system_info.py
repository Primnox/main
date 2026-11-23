"""What the user's computer is doing right now: memory, CPU, disks, battery.

"My laptop is slow, what's using memory", "how much space is left on C",
"battery?" are some of the commonest things a person asks a desktop
assistant, and before this tool Primnox had no honest way to answer them:
run_python and run_shell execute inside the AppContainer sandbox, which by
design cannot see the user's processes, so the model either guessed or
reported the sandbox's own view as the machine's.

The rule comes from Hermes Agent's <mandatory_tool_use> block: system state
(OS, CPU, memory, disk, processes) is never answered from memory, always from
a tool. Hermes has an unsandboxed terminal for that; Primnox keeps its sandbox
and gets one narrow, read-only tool instead. It reads counters and process
NAMES only, never command lines, window titles or file contents, and it
changes nothing, so it runs without a permission prompt.
"""
from __future__ import annotations

import time

import psutil

from .registry import LOW, ToolContext, ToolSpec, register

TOP_PROCESSES = 8
CPU_SAMPLE_S = 0.5
PARTS = ("memory", "cpu", "disk", "battery", "processes")


def _gb(n: float) -> str:
    return f"{n / 2**30:.1f} GB"


def _memory() -> str:
    vm = psutil.virtual_memory()
    return f"Memory: {_gb(vm.used)} of {_gb(vm.total)} in use ({vm.percent:.0f}%), {_gb(vm.available)} free."


def _cpu() -> str:
    # One 0.5 s sample: the first call with interval=None always reads 0.0.
    pct = psutil.cpu_percent(interval=0.5)
    return f"CPU: {pct:.0f}% busy across {psutil.cpu_count(logical=True)} logical cores."


def _disk() -> str:
    lines = []
    for part in psutil.disk_partitions(all=False):
        if "cdrom" in part.opts or not part.fstype:
            continue
        try:
            u = psutil.disk_usage(part.mountpoint)
        except (PermissionError, OSError):
            continue
        lines.append(f"{part.mountpoint} {_gb(u.free)} free of {_gb(u.total)} ({u.percent:.0f}% used)")
    return "Disks: " + ("; ".join(lines) if lines else "none readable") + "."


def _battery() -> str:
    b = psutil.sensors_battery()
    if b is None:
        return "Battery: none, this computer runs on mains power (a desktop, or the battery is not reported)."
    state = "charging" if b.power_plugged else "on battery"
    return f"Battery: {b.percent:.0f}%, {state}."


def _processes() -> str:
    # Grouped by program name: Chrome or Arc is twenty processes, and the user
    # asking "what's using memory" means the program, not each helper.
    totals: dict[str, int] = {}
    for p in psutil.process_iter(["name", "memory_info"]):
        info = p.info
        mem = info.get("memory_info")
        if not mem or not info.get("name"):
            continue
        name = info["name"].removesuffix(".exe")
        totals[name] = totals.get(name, 0) + mem.rss
    top = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:TOP_PROCESSES]
    rows = ", ".join(f"{n} {v / 2**20:,.0f} MB" for n, v in top)
    return f"Top programs by memory: {rows}.\n{_cpu_by_program()}"


def _cpu_by_program() -> str:
    """Which programs are using the CPU, as a share of the whole machine.

    Measured 2026-11-23: "is my cpu maxed out, whats using it" got the overall
    load and then a memory ranking, because nothing here sampled CPU per
    program. A per-process figure needs two readings, so this takes one 0.5 s
    sample across every process at once.
    """
    procs = list(psutil.process_iter(["name"]))
    for p in procs:
        try:
            p.cpu_percent(None)
        except (psutil.Error, OSError):
            pass
    time.sleep(CPU_SAMPLE_S)
    cores = psutil.cpu_count(logical=True) or 1
    totals: dict[str, float] = {}
    for p in procs:
        name = (p.info.get("name") or "").removesuffix(".exe")
        if not name or name == "System Idle Process":
            continue
        try:
            totals[name] = totals.get(name, 0.0) + p.cpu_percent(None) / cores
        except (psutil.Error, OSError):
            continue
    busy = [(n, v) for n, v in sorted(totals.items(), key=lambda kv: kv[1], reverse=True) if v >= 0.5]
    if not busy:
        return "Top programs by CPU: nothing is using more than 0.5% of the CPU right now."
    return "Top programs by CPU (share of the whole machine): " + ", ".join(
        f"{n} {v:.0f}%" for n, v in busy[:TOP_PROCESSES]) + "."


_READERS = {"memory": _memory, "cpu": _cpu, "disk": _disk, "battery": _battery, "processes": _processes}


def _system_info(args: dict, ctx: ToolContext) -> dict:
    want = [p for p in (args.get("parts") or []) if p in _READERS] or list(PARTS)
    lines = []
    for part in want:
        try:
            lines.append(_READERS[part]())
        except Exception as exc:  # one unreadable counter must not hide the rest
            lines.append(f"{part.capitalize()}: could not be read ({type(exc).__name__}).")
    return {"status": "success", "summary": f"read {', '.join(want)}", "output": "\n".join(lines)}


register(ToolSpec(
    name="system_info",
    description=("Read this computer's live state: memory in use, CPU load, free disk space per drive, "
                 "battery, and the programs using the most memory and CPU. Use it for 'my PC is slow', "
                 "'how much space is left', 'battery?'. Read-only; it changes nothing."),
    parameters={
        "parts": {"type": "array", "required": False,
                  "description": "Any of memory, cpu, disk, battery, processes. Leave out for all."},
    },
    danger=LOW,
    handler=_system_info,
))
