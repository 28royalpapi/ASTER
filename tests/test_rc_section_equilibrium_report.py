import json
from pathlib import Path

import pytest

from aster_core.rc_section_equilibrium_report import (
    RCSectionEquilibriumReportError,
    render_rc_section_equilibrium_report,
)
from aster_core.rc_section_equilibrium import solve_rc_section_equilibrium
from aster_core.rc_section_response import analyse_rc_section


ROOT=Path(__file__).resolve().parents[1]
SAMPLE=ROOT/"examples"/"rc_column_300x300_4y16_section_demo.json"


def _report():
    raw=json.loads(SAMPLE.read_text(encoding="utf-8"))
    response=analyse_rc_section(raw)["responses"][0]["resultants"]
    return solve_rc_section_equilibrium(raw,{
        "N_n":response["N_compression_positive_n"],
        "Mx_n_mm":response["Mx_n_mm"],
        "My_n_mm":response["My_n_mm"],
    })


def test_inverse_equilibrium_book_shows_actions_strain_state_bars_and_iterations():
    text=render_rc_section_equilibrium_report(_report())
    assert "# ASTER RC Section Action-Equilibrium Calculation" in text
    assert "Target actions and calculated section resultants" in text
    assert "epsilon_0" in text
    assert "B1" in text and "B4" in text
    assert "Iteration history" in text
    assert "not a code resistance" in text


def test_inverse_equilibrium_book_rejects_nonconverged_results():
    report=_report()
    report["status"]="section_action_equilibrium_not_converged"
    with pytest.raises(RCSectionEquilibriumReportError,match="Only a converged"):
        render_rc_section_equilibrium_report(report)
