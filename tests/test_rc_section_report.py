import json
from pathlib import Path

import pytest

from aster_core.rc_section_response import analyse_rc_section
from aster_core.rc_section_report import (
    RCSectionReportError,
    render_rc_section_report,
    render_rc_section_report_file,
)


ROOT=Path(__file__).resolve().parents[1]
SAMPLE=ROOT/"examples"/"rc_column_300x300_4y16_section_demo.json"


def _report():
    return analyse_rc_section(json.loads(SAMPLE.read_text(encoding="utf-8")))


def test_rc_calculation_book_reports_material_sources_strain_states_and_each_bar():
    text=render_rc_section_report(_report())
    assert "# ASTER Reinforced-Concrete Section Response" in text
    assert "4Y16" not in text.replace("RC-COLUMN-300x300-4Y16-DEMO", "")  # section ID is not a parsed callout
    assert "CONCRETE-ILLUSTRATIVE" in text
    assert "REBAR-ILLUSTRATIVE" in text
    assert "reinforcement bar response" in text.lower()
    assert "does not find the strain state" in text


def test_rc_section_report_file_writes_complete_markdown(tmp_path):
    source=tmp_path/"response.json"
    output=tmp_path/"section-calculation-book.md"
    source.write_text(json.dumps(_report()),encoding="utf-8")
    text=render_rc_section_report_file(source,output)
    assert output.is_file()
    assert text==output.read_text(encoding="utf-8")
    assert "RC-COLUMN-300x300-4Y16-DEMO" in text


def test_rc_report_refuses_wrong_or_incomplete_solver_status():
    report=_report()
    report["status"]="not_assessable"
    with pytest.raises(RCSectionReportError,match="Unsupported or incomplete"):
        render_rc_section_report(report)
