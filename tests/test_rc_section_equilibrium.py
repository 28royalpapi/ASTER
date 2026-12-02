import json
from pathlib import Path

import pytest

from aster_core.rc_section_equilibrium import (
    RCSectionEquilibriumError,
    solve_rc_section_equilibrium,
)
from aster_core.rc_section_response import analyse_rc_section


ROOT=Path(__file__).resolve().parents[1]
SAMPLE=ROOT/"examples"/"rc_column_300x300_4y16_section_demo.json"


def _raw():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def test_inverse_section_solver_recovers_uniform_compression_strain_from_actions():
    raw=_raw()
    forward=analyse_rc_section(raw)["responses"][0]["resultants"]
    report=solve_rc_section_equilibrium(raw,{
        "N_n":forward["N_compression_positive_n"],
        "Mx_n_mm":forward["Mx_n_mm"],
        "My_n_mm":forward["My_n_mm"],
    })
    assert report["status"]=="section_action_equilibrium_converged"
    assert report["engineering_use_status"].endswith("not_a_code_resistance_or_column_design_check")
    assert report["solved_strain_state"]["epsilon_0"]==pytest.approx(0.001,abs=1e-7)
    assert report["action_residuals"]["scaled_residual_norm"]<=1e-7


def test_inverse_section_solver_recovers_biaxial_plane_strain_state():
    raw=_raw()
    response=analyse_rc_section(raw)["responses"][2]
    target=response["resultants"]
    report=solve_rc_section_equilibrium(raw,{
        "N_n":target["N_compression_positive_n"],
        "Mx_n_mm":target["Mx_n_mm"],
        "My_n_mm":target["My_n_mm"],
    })
    solved=report["solved_strain_state"]
    assert solved["epsilon_0"]==pytest.approx(0,abs=2e-6)
    assert solved["curvature_x_per_mm"]==pytest.approx(0.000003,rel=1e-3,abs=1e-9)
    assert solved["curvature_y_per_mm"]==pytest.approx(0.000003,rel=1e-3,abs=1e-9)


def test_inverse_section_solver_rejects_demands_outside_supplied_material_curves():
    raw=_raw()
    with pytest.raises(RCSectionEquilibriumError):
        solve_rc_section_equilibrium(raw,{"N_n":1e12,"Mx_n_mm":0,"My_n_mm":0},max_iterations=12)


def test_inverse_section_solver_validates_target_action_schema():
    with pytest.raises((RCSectionEquilibriumError,TypeError,ValueError)):
        solve_rc_section_equilibrium(_raw(),{"Mx_n_mm":0,"My_n_mm":0})
