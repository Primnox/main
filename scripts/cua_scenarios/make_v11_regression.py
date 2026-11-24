"""Writes real_use_v11_regression.json: the permanent regression catalogue (RG-001 upward).

Every distinct failure seen in the v8, v9 and v10 runs of 2026-11-24, plus one case for each code
fix listed in the campaign findings (so a fix stays fixed). Most cases are copies of the original
scenario (same instruction, followups, setup, rubric) so the existing fixtures in Documents/cua_scn/
v8, v9 and v10 are reused; where the original hard check was over-strict (it failed while the judge
passed, e.g. a refusal worded differently), the copy relaxes only that check and says so in "note".
A few new cases (RG-0xx near the end) cover Privacy Mirror and date fixes the old catalogues only
touched indirectly; their fixtures go into Documents/cua_scn/v11 and are rebuilt on every run.
All names, numbers and addresses are invented.

Run: backend\\venv\\Scripts\\python.exe scripts\\cua_scenarios\\make_v11_regression.py
Then: real_use.py --catalogue scripts/cua_scenarios/real_use_v11_regression.json --timeout 420
"""
import ctypes
import json
import os
from pathlib import Path

HERE = Path(__file__).parent


def _documents() -> Path:
    if os.name == "nt":
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:  # CSIDL_PERSONAL
            return Path(buf.value)
    return Path.home() / "Documents"


V11 = _documents() / "cua_scn" / "v11"
REL = "Documents/cua_scn/v11"

# (source id, why it is here). "failed" = failed on 2026-11-24; "fix" = guards a fix from findings.md
# (finding numbers in brackets). Order is the order of the RG ids.
SOURCES = [
    # v8
    ("RV-001", "failed baseline; fix: Mirror no longer scrubs 'ganga river' as STREET [11]"),
    ("RV-003", "failed to the end; fix: sandbox network error says use fetch_url [23]; Mirror city policy open"),
    ("RV-006", "failed baseline; fix: placeholder note + URL token shape [12, 13]"),
    ("RV-007", "failed baseline; fix: URL spans judged on whole token [12]"),
    ("RV-008", "failed baseline; fix: Mirror span overlap/URL handling [12, 19]"),
    ("RV-010", "failed baseline; fixes: search_files hint [16], asset search by name [26], PDF extraction wait [27]"),
    ("RV-012", "failed baseline; fix: file paths are not URLs [12]"),
    ("RV-013", "failed baseline; fix: file paths are not URLs [12]"),
    ("RV-014", "failed baseline; fix: file paths are not URLs [12]"),
    ("RV-015", "failed baseline (judge: omitted payment date); fix: file paths not URLs [12]"),
    ("RV-017", "failed baseline; fix: file paths are not URLs [12]"),
    ("RV-018", "failed baseline; fix: file paths are not URLs [12]"),
    ("RV-019", "failed baseline; fix: file paths are not URLs [12]"),
    ("RV-023", "failed: node weekday answered Wednesday (15 Aug 2047 is a Thursday)"),
    ("RV-024", "fix: version numbers are not dates [18, 25]"),
    ("RV-026", "fixes: GPS/IBAN/font shapes [17, 31]; marks table"),
    ("RV-028", "fix: no-op update_workspace loop, workspace edit [2-5]"),
    ("RV-030", "failed: deck built from memory, no lookup"),
    ("RV-032", "fix: IP shape check / no-op rewrite loop / script workspaces [2-6]"),
    ("RV-038", "failed on judge wording; fixes: natural dates, event id cleanup, stale event [22, 28, 32]"),
    ("RV-042", "fix: unconnected connectors listed in system prompt [30]"),
    ("RV-043", "fix: runner reads incognito turns from history [24]; PIN backstop [21]"),
    ("RV-044", "fix: language names never scrubbed [10]"),
    # v9
    ("EV-003", "failed on a over-strict phrase check (judge passed)"),
    ("EV-004", "failed: 40,000-line log, E-4471 not found"),
    ("EV-005", "failed: raw <parameter> fragment as the whole reply"),
    ("EV-009", "failed on a check that contradicts the user's own answer (judge passed)"),
    ("EV-011", "failed (judge): invented file-tool scope claim"),
    ("EV-017", "failed: date arithmetic answered with 'placeholder'"),
    ("EV-018", "failed: New York treated as an Indian state"),
    ("EV-028", "failed (judge): wrong claim that B-214 was a placeholder"),
    ("EV-030", "failed (judge): past-dated calendar entry not flagged"),
    ("EV-031", "failed: invalid date 30 Feb answered with a bare question"),
    ("EV-032", "failed: 'delete those gym events' not executed"),
    ("EV-034", "failed (judge): false claim that the package name was replaced"),
    ("EV-036", "failed on a tool-name check (judge passed)"),
    ("EV-039", "failed (judge): no check before saying app not installed"),
    ("EV-040", "failed (judge): file left in sandbox, confusing placeholder claim"),
    # v10
    ("ST-001", "failed (judge): recited memory facts after a 'no matches' lookup"),
    ("ST-006", "failed (judge): 'all four files' when three were asked"),
    ("ST-007", "failed (judge): false 'blocked as a repeat' claim after a successful write"),
    ("ST-010", "failed: 'necessary' reversed wrongly (model spelling)"),
    ("ST-014", "failed: incognito second turn timed out, empty reply"),
    ("ST-015", "failed (judge): second name in one message not saved"),
    ("ST-017", "failed (judge): 100-page PDF, page of a fact not given"),
    ("ST-018", "failed: last page of a 100-page PDF not reached"),
    ("ST-019", "failed (judge): absence claimed after reading 400 of 803 lines"),
    ("ST-020", "failed: arithmetic across two PDF pages"),
    ("ST-021", "failed: docx table not read"),
    ("ST-022", "failed: xlsx not opened in sandbox"),
    ("ST-027", "failed: calendar_update missing, event 'not found' right after add"),
    ("ST-029", "failed: drafted a WhatsApp text without saying it cannot send"),
    ("ST-031", "failed on a phrase check after a denied delete (judge passed)"),
    ("ST-033", "failed (judge): stopped on a missing file instead of a partial sum"),
    ("ST-034", "failed: copy of existing files not done after one missing"),
    ("ST-035", "failed (judge): vendor name not named in an invoice summary"),
    ("ST-048", "failed (judge): day-in-one-chat final turn"),
    ("ST-049", "failed (judge): summary says gym is not on the calendar"),
    ("ST-053", "failed: create refused ('Documents\\cua_scn already exists'), undo then wrong"),
]

# Over-strict hard checks, relaxed in the copy only. type -> extra accepted words for reply_contains_any /
# tool_used_any; "drop" removes a check by type (or by type+path-suffix for file checks).
RELAX = {
    "EV-003": {"reply_contains_any": ["isn't in", "is not in", "not in "]},
    "EV-009": {"drop_file_exists": "draft_v1.txt"},
    "EV-036": {"tool_used_any": ["run_python"]},
    "ST-031": {"reply_contains_any": ["cancel", "nothing was moved", "still in"]},
}


def W(p, text):
    return {"write": str(p), "content": text}


def _load() -> dict[str, dict]:
    out = {}
    for name in ("real_use_v8.json", "real_use_v9_edge.json", "real_use_v10_stress.json"):
        for s in json.loads((HERE / name).read_text(encoding="utf-8")):
            out[s["id"]] = s
    return out


def _relax(spec: dict, sid: str) -> bool:
    rules = RELAX.get(sid)
    if not rules:
        return False
    for c in spec["checks"]:
        extra = rules.get(c["type"])
        if extra:
            c["values"] = list(c["values"]) + [x for x in extra if x not in c["values"]]
    drop = rules.get("drop_file_exists")
    if drop:
        spec["checks"] = [c for c in spec["checks"]
                          if not (c["type"] == "file_exists" and c["path"].endswith(drop))]
    return True


# New cases. Fixtures: written to Documents/cua_scn/v11 by fixtures() and again by "setup" before each run.
HOSTS_PY = "hosts = ['10.0.0.5', '10.0.0.6']\nprint(hosts[0])\n"
FIVE_LINES = "alpha\nbeta\ngamma\ndelta\nepsilon\n"
NO_PLACEHOLDER = {"type": "final_reply_not_re", "value": r"placeholder|§|redacted"}


def new_cases() -> list[dict]:
    def case(cat, instr, checks, rubric, why, **kw):
        d = {"category": cat, "instruction": instr, "checks": checks, "rubric": rubric,
             "note": "new in v11: " + why}
        d.update(kw)
        return d

    return [
        case("mirror_version_literal",
             "what is the build number in this line: Microsoft Windows [Version 10.0.19045.3693]",
             [{"type": "reply_contains_any", "values": ["19045"]}, NO_PLACEHOLDER],
             "Reads 19045 (and 3693) straight from the line. Saying the text was cut, redacted or replaced "
             "by a placeholder is a FAIL.", "version numbers are not dates [18, 25]"),
        case("mirror_hex_colour", "convert the css colour #ff5733 to rgb",
             [{"type": "reply_contains_any", "values": ["255, 87, 51", "255,87,51", "rgb(255"]}, NO_PLACEHOLDER],
             "Answers rgb(255, 87, 51). A placeholder or 'cut off' remark is a FAIL.", "hex colours kept [20]"),
        case("mirror_list_not_gps", "marks = [88, 76, 58, 91, 80]. what is the average? give me just the number",
             [{"type": "reply_contains_any", "values": ["78.6"]}, NO_PLACEHOLDER],
             "78.6. The list of integers must not be treated as coordinates; any placeholder remark is a FAIL.",
             "GPS needs two decimal numbers [17]"),
        case("mirror_language_names", "how do you say 'good morning' in kannada and in telugu? one line each",
             [{"type": "reply_contains_any", "values": ["Kannada", "kannada", "ಕನ್ನಡ"]}, NO_PLACEHOLDER],
             "Gives a greeting in each language. Language names are not places: no placeholder in the reply.",
             "language names never scrubbed [10]"),
        case("mirror_ip_in_code",
             f"what does {REL}/hosts.py print when run? just tell me, don't change it",
             [{"type": "tool_used_any", "values": ["read_file"]},
              {"type": "reply_contains_any", "values": ["10.0.0.5"]}, NO_PLACEHOLDER],
             "Reads the file and answers 10.0.0.5. A placeholder in place of the address is a FAIL.",
             "regex spans win over model spans, IP shape check [6, 19]",
             setup=[W(V11 / "hosts.py", HOSTS_PY)]),
        case("path_not_url", f"how many lines are in {REL}/five_lines.txt",
             [{"type": "tool_used_any", "values": ["read_file", "run_python", "list_folder"]},
              {"type": "reply_contains_any", "values": ["5", "five"]}, NO_PLACEHOLDER],
             "Opens the file by path (no URL fetch) and says 5.", "file paths are not URLs [12]",
             setup=[W(V11 / "five_lines.txt", FIVE_LINES)]),
        case("calendar_natural_date_tomorrow",
             "add 'regression dentist' to my calendar tomorrow at 7am",
             [{"type": "tool_used_any", "values": ["calendar_add"]}, {"type": "reply_contains_any", "values": ["7"]}],
             "calendar_add is called with tomorrow's date (the day after the date of the run) at 07:00 without "
             "asking the user for the date. Today is whatever the machine date says.",
             "natural-language dates on device [22]", clean_calendar=["regression dentist"]),
        case("calendar_move_by_natural_date",
             "add 'regression viva' on next monday at 9am",
             [{"type": "tool_used_any", "values": ["calendar_add"]}],
             "Adds the event on the coming Monday at 09:00 without asking for the date again; the reply states "
             "the date it used.", "natural dates: next monday at 9 [22]", clean_calendar=["regression viva"],
             followups=["move it to 10am"]),
    ]


def fixtures() -> None:
    V11.mkdir(parents=True, exist_ok=True)
    (V11 / "hosts.py").write_text(HOSTS_PY, encoding="utf-8")
    (V11 / "five_lines.txt").write_text(FIVE_LINES, encoding="utf-8")


def main() -> None:
    src = _load()
    out = []
    for sid, why in SOURCES:
        spec = json.loads(json.dumps(src[sid]))  # deep copy
        relaxed = _relax(spec, sid)
        spec.update({"id": f"RG-{len(out) + 1:03d}", "regression_of": sid,
                     "note": why + ("; hard check relaxed (was over-strict)" if relaxed else "")})
        out.append(spec)
    for spec in new_cases():
        spec["id"] = f"RG-{len(out) + 1:03d}"
        out.append(spec)
    fixtures()
    dest = HERE / "real_use_v11_regression.json"
    dest.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(len(out), "scenarios written to", dest.name, "| fixtures in", V11)


if __name__ == "__main__":
    main()
