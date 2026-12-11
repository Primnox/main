import base64
import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from handler import lambda_handler  # noqa: E402
from runner_core import JobError, Limits, run_job  # noqa: E402


def no_preview(*_args):
    return None


def jobs_left() -> list[str]:
    return [p.name for p in Path(tempfile.gettempdir()).glob("job-*")]


def test_makes_a_powerpoint():
    code = """
import os
from pptx import Presentation
p = Presentation()
s = p.slides.add_slide(p.slide_layouts[0])
s.shapes.title.text = "Hello"
p.save(os.path.join(os.environ["OUTPUT_DIR"], "deck.pptx"))
print("made")
"""
    r = run_job(code, previewer=no_preview)
    assert r["ok"], r["stderr"]
    assert r["stdout"].strip() == "made"
    (f,) = r["files"]
    assert f["name"] == "deck.pptx"
    assert f["mime"].endswith("presentationml.presentation")
    assert base64.b64decode(f["b64"])[:2] == b"PK"


def test_makes_word_excel_and_chart_from_outputs_folder():
    code = """
from docx import Document
from openpyxl import Workbook
import matplotlib.pyplot as plt
d = Document(); d.add_paragraph("hi"); d.save("outputs/report.docx")
w = Workbook(); w.active["A1"] = 1; w.save("outputs/sheet.xlsx")
plt.plot([1, 2, 3]); plt.savefig("outputs/chart.png")
"""
    r = run_job(code, previewer=no_preview)
    assert r["ok"], r["stderr"]
    assert sorted(f["name"] for f in r["files"]) == ["chart.png", "report.docx", "sheet.xlsx"]


def test_reads_input_files():
    data = base64.b64encode(b"a,b\n1,2\n").decode()
    code = "import pandas as pd\nprint(pd.read_csv('inputs/data.csv')['b'].sum())"
    r = run_job(code, files=[{"name": "data.csv", "b64": data}], previewer=no_preview)
    assert r["ok"], r["stderr"]
    assert r["stdout"].strip() == "2"


def test_office_files_get_a_preview():
    code = "open('outputs/x.docx','wb').write(b'PK')"
    r = run_job(code, previewer=lambda *_: b"%PDF-1.7")
    (f,) = r["files"]
    assert base64.b64decode(f["preview"]["b64"]) == b"%PDF-1.7"
    assert f["preview"]["mime"] == "application/pdf"


def test_failure_reports_stderr():
    r = run_job("raise ValueError('boom')", previewer=no_preview)
    assert not r["ok"]
    assert r["exit_code"] != 0
    assert "ValueError: boom" in r["stderr"]


def test_runaway_code_is_stopped():
    r = run_job("while True: pass", limits=Limits(run_seconds=2), previewer=no_preview)
    assert r["timed_out"]
    assert not r["ok"]


def test_job_folder_is_deleted():
    before = set(jobs_left())
    run_job("open('outputs/a.txt','w').write('x')", previewer=no_preview)
    run_job("raise SystemExit(3)", previewer=no_preview)
    assert set(jobs_left()) == before


def test_environment_has_no_secrets():
    os.environ["SHOULD_NOT_LEAK"] = "secret"
    try:
        r = run_job("import os; print(os.environ.get('SHOULD_NOT_LEAK'))", previewer=no_preview)
    finally:
        del os.environ["SHOULD_NOT_LEAK"]
    assert r["stdout"].strip() == "None"


def test_output_cap():
    code = "open('outputs/big.bin','wb').write(b'0'*5000)"
    with pytest.raises(JobError) as e:
        run_job(code, limits=Limits(max_output_bytes=1000), previewer=no_preview)
    assert e.value.code == "output_too_large"


@pytest.mark.parametrize(
    "files,code",
    [
        ([{"name": "../x", "b64": ""}], "bad_input"),
        ([{"name": ".env", "b64": ""}], "bad_input"),
        ([{"name": "a.csv", "b64": "!!"}], "bad_input"),
        ([{"name": f"f{i}", "b64": ""} for i in range(6)], "too_large"),
    ],
)
def test_bad_inputs_refused(files, code):
    with pytest.raises(JobError) as e:
        run_job("print(1)", files=files, previewer=no_preview)
    assert e.value.code == code


def test_long_output_is_clipped():
    r = run_job("print('x'*100000)", limits=Limits(max_stream_chars=1000), previewer=no_preview)
    assert len(r["stdout"]) < 1100
    assert "[cut]" in r["stdout"]


def test_handler_maps_refusals_to_status():
    assert lambda_handler({"code": ""}, None)["status"] == 400
    ok = lambda_handler({"code": "print(1)"}, None)
    assert ok["status"] == 200 and ok["body"]["stdout"].strip() == "1"
