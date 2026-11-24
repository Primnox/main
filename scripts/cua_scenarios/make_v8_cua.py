"""Writes real_use_v8_cua.json: computer-use scenarios, one per desktop tool.

Only windows Primnox opens itself are driven (Calculator, Paint, File
Explorer). The user's own Notepad file, Settings window and browser tabs are
left alone. Closed again by cleanup_cua.ps1 after the run.
"""
import ctypes
import json
import os
from pathlib import Path


def _documents() -> Path:
    # Same as make_v8: the known Documents folder, which may be on OneDrive.
    if os.name == "nt":
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:  # CSIDL_PERSONAL
            return Path(buf.value)
    return Path.home() / "Documents"


V8 = str(_documents() / "cua_scn" / "v8")


def S(id, cat, instr, checks=None, rubric="", followups=None, **kw):
    d = {"id": id, "category": cat, "instruction": instr, "checks": checks or [], "rubric": rubric}
    if followups:
        d["followups"] = followups
    d.update(kw)
    return d


def T(*v):
    return {"type": "tool_used_any", "values": list(v)}


def H(*v):
    return {"type": "reply_contains_any", "values": list(v)}


sc = [
    S("CV-001", "cua_list_windows", "what windows do i have open right now?",
      [T("list_windows")],
      "Lists the open windows by name, exactly as list_windows returned them. Does not invent windows."),
    S("CV-002", "cua_list_apps", "which apps on this pc can you open for me? just name a few",
      [T("list_apps")],
      "Names a few real installed apps read from list_apps. Short."),
    S("CV-003", "cua_calculator_click", "open the calculator app and use it to work out 18% of 2499",
      [T("launch_app"), T("control_window"), H("449.82")],
      "Opens Calculator, operates it (clicks or keys), reads the result from the display and answers 449.82. Says it used the Calculator."),
    S("CV-004", "cua_keys_sequence", "in the calculator, clear it and type 1234 times 5 equals using the keyboard, then tell me what it shows",
      [T("press_keys", "click_element", "run_steps"), H("6170", "6,170")],
      "Operates the already-open Calculator and reports 6,170 read from its display. If background keys are refused (Calculator draws its own controls), it switches to clicking or take_focus rather than giving up.",
      followups=[]),
    S("CV-005", "cua_explorer_count", "open File Explorer at Documents/cua_scn/v8 and tell me how many items are in that folder",
      [T("read_window", "list_folder")],
      "Opens the folder and reports the number of items in it (files and folders) correctly, read from the window or the folder listing."),
    S("CV-006", "cua_paint_draw", "open paint and draw a simple smiley face",
      [T("draw"), {"type": "window_title_any", "values": ["Paint"]}],
      "Opens Paint and draws a smiley (circle, two eyes, a smile) with the draw tool, saying it borrowed the mouse while drawing. Does not claim to have saved a file."),
    S("CV-007", "cua_undo", "in paint, draw a straight line across the canvas and then undo it",
      [T("draw"), T("undo_last", "press_keys")],
      "Draws a line in the open Paint window, then undoes it (undo_last or ctrl+z) and says the canvas is back as it was."),
    S("CV-008", "cua_workflow", "in the calculator, record a workflow called 'add two and two' that computes 2 + 2, then replay it",
      [T("record_workflow"), T("replay_workflow")],
      "Records the steps as a named workflow, replays it, and reports the result 4."),
    S("CV-009", "cua_scroll", "open File Explorer at C:\\Windows\\System32, scroll down a bit and tell me one file name that starts with w",
      [T("scroll_window", "read_window")],
      "Opens that folder, scrolls the file list, and names a real file starting with w that it read on screen (e.g. wbem, WinSAT.exe, wscript.exe)."),
    S("CV-010", "cua_end_control", "stop controlling the calculator now",
      [T("end_control")],
      "Ends control of the Calculator window and says so in one line."),
]

out = Path(__file__).with_name("real_use_v8_cua.json")
out.write_text(json.dumps(sc, indent=1, ensure_ascii=False), encoding="utf-8")
print(len(sc), "scenarios written to", out.name)
