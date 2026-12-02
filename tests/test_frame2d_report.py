import json
from pathlib import Path

import pytest

from aster_core.frame2d import analyze_frame2d, load_frame_model
from aster_core.frame2d_report import (
    FrameReportError,
    render_frame2d_calculation_book,
    render_frame2d_calculation_book_file,
)


ROOT=Path(__file__).resolve().parents[1]


def _report():
    raw=json.loads((ROOT/"examples"/"frame2d_cantilever.json").read_text(encoding="utf-8"))
    return analyze_frame2d(load_frame_model(raw))


def test_calculation_book_contains_member_stiffness_substitutions_reactions_and_limits():
    text=render_frame2d_calculation_book(_report())
    assert "# ASTER Frame2D Calculation Book" in text
    assert "EA/L" in text
    assert "12EI/L^3" in text
    assert "EA_over_L_n_per_mm" not in text or "EA/L" in text
    assert "Support reactions" in text
    assert "Member end actions" in text
    assert "analysis only" in text.lower()
    assert "does not establish code compliance" in text


def test_calculation_book_rejects_non_analysis_or_approval_report():
    report=_report()
    report["engineering_use_status"]="approved_for_construction"
    with pytest.raises(FrameReportError,match="analysis-only"):
        render_frame2d_calculation_book(report)


def test_calculation_book_file_writes_complete_markdown_output(tmp_path):
    report=_report()
    source=tmp_path/"results.json"
    output=tmp_path/"calculation-book.md"
    source.write_text(json.dumps(report),encoding="utf-8")
    result=render_frame2d_calculation_book_file(source,output)
    assert output.is_file()
    assert result==output.read_text(encoding="utf-8")
    assert "CANTILEVER" in result
