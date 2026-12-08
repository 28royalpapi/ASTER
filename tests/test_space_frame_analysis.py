import copy

import pytest

from aster_core.space_frame_analysis import (
    SpaceFrameInputError,
    analyse_space_frame,
)


def _cantilever_model():
    return {
        "schema_id": "aster_space_frame_model_v1",
        "project": {
            "project_id": "CANTILEVER-BENCHMARK",
            "analysis_model_id": "hand-checkable-cantilever-v1",
            "model_status": "illustrative_fixture_not_for_design",
            "self_weight_load_case_id": None,
            "geometric_nonlinear": False,
            "diaphragm_constraints": False,
        },
        "nodes": [
            {
                "node_id": "A",
                "coordinates_mm": [0, 0, 0],
                "restraints": {
                    "ux": True, "uy": True, "uz": True,
                    "rx": True, "ry": True, "rz": True,
                },
                "source_reference": "fixture://node/A",
                "verification_status": "illustrative_fixture_not_for_design",
            },
            {
                "node_id": "B",
                "coordinates_mm": [3000, 0, 0],
                "restraints": {
                    "ux": True, "uy": False, "uz": False,
                    "rx": True, "ry": False, "rz": False,
                },
                "source_reference": "fixture://node/B",
                "verification_status": "illustrative_fixture_not_for_design",
            },
        ],
        "load_cases": [
            {"case_id": "G", "category": "permanent"},
            {"case_id": "Q", "category": "variable"},
        ],
        "load_combinations": [
            {
                "combination_id": "SLS",
                "factors": {"G": 1.0, "Q": 1.0},
                "factor_source_reference": "fixture://combination/SLS",
                "status": "illustrative_fixture_not_for_design",
                "verification_status": "illustrative_fixture_not_for_design",
            },
            {
                "combination_id": "ULS",
                "factors": {"G": 1.4, "Q": 1.6},
                "factor_source_reference": "fixture://combination/ULS",
                "status": "illustrative_fixture_not_for_design",
                "verification_status": "illustrative_fixture_not_for_design",
            },
        ],
        "elements": [
            {
                "element_id": "B1",
                "element_kind": "beam",
                "i_node": "A",
                "j_node": "B",
                "joint_behavior": "rigid",
                "section": {
                    "A_mm2": 1000.0,
                    "Iy_mm4": 4.0e6,
                    "Iz_mm4": 8.0e6,
                    "J_mm4": 2.0e6,
                },
                "material": {"E_mpa": 200000.0, "G_mpa": 80000.0},
                "self_weight_enabled": False,
                "section_source_reference": "fixture://section/B1",
                "material_source_reference": "fixture://material/B1",
                "source_reference": "fixture://element/B1",
                "verification_status": "illustrative_fixture_not_for_design",
            }
        ],
        "nodal_loads": [
            {
                "node_id": "B",
                "load_case_id": "Q",
                "force_kN": [0.0, -10.0, 0.0],
                "moment_kNm": [0.0, 0.0, 0.0],
                "source_reference": "fixture://load/tip-y",
                "verification_status": "illustrative_fixture_not_for_design",
            }
        ],
        "element_loads": [],
    }


def _combo(result, combo_id):
    return next(item for item in result["results_by_combination"]
                if item["combination_id"] == combo_id)


def test_cantilever_tip_deflection_matches_euler_bernoulli_hand_solution():
    result = analyse_space_frame(_cantilever_model())
    node_b = next(item for item in _combo(result, "SLS")["node_results"]
                  if item["node_id"] == "B")

    # delta = P L^3 / (3 E Iz) for a cantilever with a tip point load.
    expected = 10000.0 * 3000.0**3 / (3.0 * 200000.0 * 8.0e6)
    assert node_b["translation_mm"][1] == pytest.approx(-expected, rel=1e-8)
    assert node_b["rotation_rad"][2] == pytest.approx(-0.028125, rel=1e-8)


def test_cantilever_fixed_support_reaction_matches_tip_load_and_moment():
    result = analyse_space_frame(_cantilever_model())
    node_a = next(item for item in _combo(result, "SLS")["node_results"]
                  if item["node_id"] == "A")
    assert node_a["support_reaction_kN"][1] == pytest.approx(10.0, abs=1e-8)
    assert node_a["support_reaction_kNm"][2] == pytest.approx(30.0, abs=1e-8)


def test_load_combinations_are_solved_separately_and_scale_linearly():
    result = analyse_space_frame(_cantilever_model())
    sls = _combo(result, "SLS")
    uls = _combo(result, "ULS")
    tip_sls = next(x for x in sls["node_results"] if x["node_id"] == "B")
    tip_uls = next(x for x in uls["node_results"] if x["node_id"] == "B")
    reaction_sls = next(x for x in sls["node_results"] if x["node_id"] == "A")
    reaction_uls = next(x for x in uls["node_results"] if x["node_id"] == "A")

    assert tip_uls["translation_mm"][1] == pytest.approx(1.6*tip_sls["translation_mm"][1])
    assert reaction_uls["support_reaction_kN"][1] == pytest.approx(16.0)


def test_local_member_end_actions_are_reported_in_member_coordinates():
    result = analyse_space_frame(_cantilever_model())
    member = _combo(result, "SLS")["member_end_actions"][0]
    assert member["element_id"] == "B1"
    assert member["local_end_actions_i"]["shear_y_kN"] == pytest.approx(10.0, abs=1e-8)
    assert member["local_end_actions_i"]["moment_z_kNm"] == pytest.approx(30.0, abs=1e-8)
    assert member["local_axes_global"] == [
        [1.0, 0.0, 0.0],
        [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0],
    ]


def test_member_self_weight_is_added_to_the_selected_permanent_load_case():
    raw = _cantilever_model()
    raw["project"]["self_weight_load_case_id"] = "G"
    raw["elements"][0]["self_weight_enabled"] = True
    raw["elements"][0]["self_weight_unit_weight_kN_m3"] = 24.0
    raw["nodal_loads"] = []
    result = analyse_space_frame(raw)
    node_b = next(x for x in _combo(result, "ULS")["node_results"] if x["node_id"] == "B")

    # A=1000 mm2=0.001 m2, gamma=24 kN/m3 => q=0.024 kN/m.
    # Include ULS factor 1.4; fixed-free beam delta=qL^4/(8EIy).
    q_n_per_mm = 0.024 * 1.4
    expected = q_n_per_mm * 3000.0**4 / (8.0 * 200000.0 * 4.0e6)
    assert node_b["translation_mm"][2] == pytest.approx(-expected, rel=1e-8)


def test_unstable_unrestrained_structure_is_rejected():
    raw = _cantilever_model()
    for node in raw["nodes"]:
        node["restraints"] = {key: False for key in
                              ("ux", "uy", "uz", "rx", "ry", "rz")}
    with pytest.raises(SpaceFrameInputError, match="singular or unstable"):
        analyse_space_frame(raw)


def test_geometric_nonlinearity_is_rejected_until_p_delta_is_implemented():
    raw = _cantilever_model()
    raw["project"]["geometric_nonlinear"] = True
    with pytest.raises(SpaceFrameInputError, match="P-Delta"):
        analyse_space_frame(raw)


def test_rigid_joint_assumption_is_explicit_and_releases_are_not_silently_ignored():
    raw = _cantilever_model()
    raw["elements"][0]["joint_behavior"] = "pinned"
    with pytest.raises(SpaceFrameInputError, match="end releases/springs are not implemented"):
        analyse_space_frame(raw)


def test_missing_factor_for_a_load_case_is_rejected():
    raw = _cantilever_model()
    raw["load_combinations"][0]["factors"].pop("Q")
    with pytest.raises(SpaceFrameInputError, match="factor for every load case"):
        analyse_space_frame(raw)


def test_vertical_column_axial_shortening_matches_ea_hand_solution():
    raw = _cantilever_model()
    raw["project"]["project_id"] = "VERTICAL-COLUMN-AXIAL-BENCHMARK"
    raw["project"]["analysis_model_id"] = "vertical-column-axial-v1"
    raw["nodes"][1]["coordinates_mm"] = [0, 0, 3000]
    raw["nodes"][1]["restraints"] = {
        "ux": True, "uy": True, "uz": False,
        "rx": True, "ry": True, "rz": True,
    }
    raw["nodal_loads"] = [{
        "node_id": "B",
        "load_case_id": "Q",
        "force_kN": [0.0, 0.0, -100.0],
        "moment_kNm": [0.0, 0.0, 0.0],
        "source_reference": "fixture://column/axial-load",
        "verification_status": "illustrative_fixture_not_for_design",
    }]
    result = analyse_space_frame(raw)
    top = next(
        item for item in _combo(result, "SLS")["node_results"]
        if item["node_id"] == "B"
    )
    base = next(
        item for item in _combo(result, "SLS")["node_results"]
        if item["node_id"] == "A"
    )

    # delta = N L / (E A) = 100,000 x 3,000 / (200,000 x 1,000) = 1.5 mm.
    assert top["translation_mm"][2] == pytest.approx(-1.5, rel=1e-8)
    assert base["support_reaction_kN"][2] == pytest.approx(100.0, abs=1e-8)
