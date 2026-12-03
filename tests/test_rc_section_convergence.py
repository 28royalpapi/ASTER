import json
from pathlib import Path

import pytest

from aster_core.rc_section_convergence import (
    RCSectionConvergenceError,
    audit_rc_section_mesh_convergence,
)


ROOT=Path(__file__).resolve().parents[1]
SAMPLE=ROOT/"examples"/"rc_column_300x300_4y16_section_demo.json"


def _raw():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def test_mesh_convergence_audit_reports_resultant_changes_between_refinements():
    report=audit_rc_section_mesh_convergence(_raw(),[(10,10),(20,20),(40,40)],relative_tolerance=0.05)
    assert report["status"] in {"mesh_converged","mesh_not_converged"}
    assert report["total_fibre_evaluations"]==(100+400+1600)*3
    assert len(report["refinement_comparisons"])==2
    assert {"N_n","Mx_n_mm","My_n_mm"}.issubset({
        item["resultant"]
        for comparison in report["refinement_comparisons"]
        for case in comparison["case_comparisons"]
        for item in case["resultants"]
    })


def test_mesh_levels_must_strictly_refine():
    with pytest.raises(RCSectionConvergenceError,match="strictly increase"):
        audit_rc_section_mesh_convergence(_raw(),[(20,20),(10,10)])


def test_mesh_convergence_enforces_total_fibre_workload_cap():
    raw=_raw()
    base=raw["strain_cases"][0]
    raw["strain_cases"]=[{**base,"case_id":f"CASE-{index:04d}"} for index in range(1000)]
    with pytest.raises(RCSectionConvergenceError,match="limit"):
        audit_rc_section_mesh_convergence(raw,[(100,100),(101,100)])


def test_mesh_convergence_requires_two_levels_and_positive_tolerance():
    with pytest.raises(RCSectionConvergenceError,match="At least two"):
        audit_rc_section_mesh_convergence(_raw(),[(20,20)])
    with pytest.raises(RCSectionConvergenceError,match="relative_tolerance"):
        audit_rc_section_mesh_convergence(_raw(),[(10,10),(20,20)],relative_tolerance=0)
