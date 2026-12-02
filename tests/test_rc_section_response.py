import json
from pathlib import Path

import pytest

from aster_core.rc_section_response import RCSectionError, analyse_rc_section


ROOT=Path(__file__).resolve().parents[1]
SAMPLE=ROOT/"examples"/"rc_column_300x300_4y16_section_demo.json"


def _raw():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def test_uniform_compression_response_matches_area_times_stress_with_bar_replacement():
    report=analyse_rc_section(_raw())
    result=report["responses"][0]
    gross_area=300*300
    steel_area=4*201.06193
    concrete_stress=10.0
    steel_stress=250.0
    expected=concrete_stress*(gross_area-steel_area)+steel_stress*steel_area
    assert result["resultants"]["N_compression_positive_n"]==pytest.approx(expected,rel=1e-10)
    assert result["resultants"]["Mx_n_mm"]==pytest.approx(0,abs=1e-6)
    assert result["resultants"]["My_n_mm"]==pytest.approx(0,abs=1e-6)


def test_bar_results_explain_each_bar_strain_and_stress():
    report=analyse_rc_section(_raw())
    result=report["responses"][0]
    assert len(result["reinforcement_bar_results"])==4
    assert all(item["steel_stress_n_per_mm2"]==pytest.approx(250) for item in result["reinforcement_bar_results"])
    assert all(item["source_reference"].startswith("Synthetic elastic") for item in result["reinforcement_bar_results"])


def test_uniaxial_and_biaxial_curvature_produce_moment_resultants():
    report=analyse_rc_section(_raw())
    x_bending=report["responses"][1]["resultants"]
    biaxial=report["responses"][2]["resultants"]
    assert abs(x_bending["Mx_n_mm"])>1
    assert abs(x_bending["My_n_mm"])<1e-6
    assert abs(biaxial["Mx_n_mm"])>1
    assert abs(biaxial["My_n_mm"])>1


def test_out_of_curve_strain_is_rejected_without_extrapolation():
    raw=_raw()
    raw["strain_cases"][0]["epsilon_0"]=0.05
    with pytest.raises(RCSectionError,match="outside supplied stress-strain curve"):
        analyse_rc_section(raw)


def test_missing_material_provenance_or_duplicate_bars_is_rejected():
    raw=_raw()
    raw["concrete"]["source_reference"]=""
    with pytest.raises(RCSectionError,match="source_reference"):
        analyse_rc_section(raw)
    raw=_raw()
    raw["reinforcement_bars"][1]["bar_id"]="B1"
    with pytest.raises(RCSectionError,match="non-empty and unique"):
        analyse_rc_section(raw)


def test_unit_mismatch_and_excessive_mesh_are_rejected():
    raw=_raw()
    raw["units"]["stress"]="MPa"
    with pytest.raises(RCSectionError,match="units"):
        analyse_rc_section(raw)
    raw=_raw()
    raw["section"]["mesh_nx"]=200
    raw["section"]["mesh_ny"]=200
    with pytest.raises(RCSectionError,match="exceeds"):
        analyse_rc_section(raw)
