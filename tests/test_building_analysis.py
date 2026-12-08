import copy
import json
from pathlib import Path

import pytest

from aster_core.building_analysis import (
    BuildingAnalysisInputError,
    analyse_building_structural_model,
    classify_column_action,
)


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/building_analysis_six_columns_two_storeys_illustrative.json"


def _model():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def _column(result, segment_id):
    return next(item for item in result["column_results"] if item["segment_id"] == segment_id)


def _combination(column):
    assert len(column["combinations"]) == 1
    return column["combinations"][0]


def test_building_model_counts_six_columns_and_twelve_storey_segments():
    result = analyse_building_structural_model(_model())

    assert result["column_segment_count"] == 12
    assert result["unique_column_stack_count"] == 6
    assert result["floor_panel_count"] == 4
    assert result["load_combination_count"] == 1
    assert len(result["column_results"]) == 12
    assert len(result["bim_element_records"]) == 16
    assert all(item["ifc_class"] in {"IfcColumn", "IfcSlab"}
               for item in result["bim_element_records"])
    assert result["issue_for_construction"] is False


def test_panel_loads_are_aggregated_to_the_correct_column_stacks():
    result = analyse_building_structural_model(_model())
    edge = _column(result, "C1-GF")
    middle = _column(result, "C2-GF")

    # C1 supports one quarter of one panel on each of two levels.
    assert edge["characteristic_permanent_load_kN"] == pytest.approx(150.0)
    assert edge["characteristic_variable_load_kN"] == pytest.approx(40.0)

    # C2 supports one quarter of each adjacent panel on each level, plus the
    # middle beam line load allocated to it by the explicit reaction shares.
    assert middle["characteristic_permanent_load_kN"] == pytest.approx(450.0)
    assert middle["characteristic_variable_load_kN"] == pytest.approx(92.5)


def test_column_self_weight_is_cumulative_and_decreases_at_upper_storey():
    result = analyse_building_structural_model(_model())
    lower = _column(result, "C2-GF")
    upper = _column(result, "C2-FF")

    one_storey_weight = 0.225 * 0.225 * 3.0 * 24.0
    assert lower["column_self_weight_including_above_segments_kN"] == pytest.approx(
        2 * one_storey_weight
    )
    assert upper["column_self_weight_including_above_segments_kN"] == pytest.approx(
        one_storey_weight
    )
    assert _combination(lower)["design_axial_load_kN"] > _combination(upper)["design_axial_load_kN"]


def test_same_column_stack_can_require_different_bars_at_different_storeys():
    result = analyse_building_structural_model(_model())
    lower = _combination(_column(result, "C2-GF"))["design_result"]
    upper = _combination(_column(result, "C2-FF"))["design_result"]

    assert lower["status"] == "preliminary_member_check_pass_engineering_review_required"
    assert upper["status"] == "preliminary_member_check_pass_engineering_review_required"
    assert lower["longitudinal_bar_designation"] == "4Y20"
    assert upper["longitudinal_bar_designation"] == "4Y12"
    assert lower["design_axial_load_kN"] > upper["design_axial_load_kN"]


def test_axial_uniaxial_and_biaxial_column_actions_are_classified_correctly():
    assert classify_column_action(0.0, 0.0) == "axial_action_no_applied_frame_moment_recorded"
    assert classify_column_action(12.0, 0.0) == "uniaxial_bending_about_one_principal_axis"
    assert classify_column_action(0.0, -8.0) == "uniaxial_bending_about_one_principal_axis"
    assert classify_column_action(12.0, 8.0) == "biaxial_bending_about_both_principal_axes"

    result = analyse_building_structural_model(_model())
    uniaxial = _combination(_column(result, "C4-GF"))
    biaxial = _combination(_column(result, "C3-GF"))
    assert uniaxial["loading_classification"] == "uniaxial_bending_about_one_principal_axis"
    assert biaxial["loading_classification"] == "biaxial_bending_about_both_principal_axes"
    assert "Biaxial column interaction" in " ".join(
        biaxial["design_result"].get("unsupported_reasons", [])
    )


def test_column_design_results_keep_their_combination_and_source_traceability():
    result = analyse_building_structural_model(_model())
    c2 = _combination(_column(result, "C2-GF"))
    assert c2["combination_id"] == "ULS-FIXTURE"
    assert c2["analysis_model_id"] == "fixture-frame-analysis-not-a-real-analysis"
    assert c2["moment_source_reference"].startswith("fixture://")
    assert c2["shear_design_status"] == "not_implemented_in_current_column_solver"
    assert result["professional_review_required"] is True


def test_support_shares_must_sum_to_one_for_permanent_and_variable_loads():
    raw = _model()
    raw["floor_panels"][0]["support_shares"][0]["permanent_share"] = 0.5
    with pytest.raises(BuildingAnalysisInputError, match="support shares must each sum to 1"):
        analyse_building_structural_model(raw)


def test_missing_frame_action_is_not_silently_treated_as_zero_moment():
    raw = _model()
    raw["frame_actions"].pop()
    with pytest.raises(BuildingAnalysisInputError, match="Missing verified frame action records"):
        analyse_building_structural_model(raw)


def test_raw_or_unreviewed_drawing_geometry_cannot_be_used_as_analysis_model():
    raw = _model()
    raw["project"]["analysis_model_status"] = "raw_architectural_pdf"
    with pytest.raises(BuildingAnalysisInputError, match="raw architectural/DXF geometry"):
        analyse_building_structural_model(raw)


def test_load_combination_cannot_mix_a_different_code_edition():
    raw = _model()
    raw["load_combinations"][0]["edition"] = "2004"
    with pytest.raises(BuildingAnalysisInputError, match="differs from the project design basis"):
        analyse_building_structural_model(raw)


def test_offset_column_stack_is_rejected_until_transfer_analysis_exists():
    raw = _model()
    raw["column_segments"][1]["x_mm"] += 150
    with pytest.raises(BuildingAnalysisInputError, match="shifts horizontally"):
        analyse_building_structural_model(raw)


def test_unimplemented_code_route_is_not_silently_run_through_bs8110_solver():
    raw = _model()
    raw["project"]["design_standard"] = "EN 1992-1-1"
    raw["project"]["design_edition"] = "2023"
    raw["load_combinations"][0]["standard"] = "EN 1992-1-1"
    raw["load_combinations"][0]["edition"] = "2023"
    with pytest.raises(BuildingAnalysisInputError, match="only BS 8110-1:1997"):
        analyse_building_structural_model(raw)


def test_frame_axial_action_takes_precedence_without_applying_load_factors_twice():
    raw = _model()
    raw["frame_actions"][0]["axial_compression_kN"] = 1234.5
    result = analyse_building_structural_model(raw)
    c1 = _column(result, "C1-GF")
    combo = _combination(c1)

    assert combo["design_axial_load_kN"] == pytest.approx(1234.5)
    assert combo["design_axial_load_source"] == "space_frame_member_end_action"
    assert combo["frame_axial_action_kN"] == pytest.approx(1234.5)
    assert combo["gravity_takedown_axial_load_kN"] != pytest.approx(1234.5)
    assert combo["frame_vs_takedown_axial_difference_kN"] == pytest.approx(
        1234.5 - combo["gravity_takedown_axial_load_kN"]
    )


def test_absent_frame_axial_action_uses_explicit_load_takedown_result():
    result = analyse_building_structural_model(_model())
    combo = _combination(_column(result, "C1-GF"))
    assert combo["design_axial_load_source"] == "panel_and_line_load_take_down"
    assert combo["frame_axial_action_kN"] is None
    assert combo["design_axial_load_kN"] == pytest.approx(
        combo["gravity_takedown_axial_load_kN"]
    )


def test_frame_member_end_moments_are_passed_to_braced_slender_column_design():
    raw = _model()
    lower = next(
        item for item in raw["column_segments"]
        if item["segment_id"] == "C1-GF"
    )
    upper = next(
        item for item in raw["column_segments"]
        if item["segment_id"] == "C1-FF"
    )
    lower["top_elevation_mm"] = 6000
    lower["design_parameters"]["effective_length_factor_x"] = 1.0
    lower["design_parameters"]["effective_length_factor_y"] = 0.5
    upper["bottom_elevation_mm"] = 6000
    upper["top_elevation_mm"] = 9000
    raw["frame_actions"][0].update({
        "axial_compression_kN": 500.0,
        "moment_x_kNm": 20.0,
        "end_moment_1_x_kNm": -5.0,
        "end_moment_2_x_kNm": 20.0,
    })
    result = analyse_building_structural_model(raw)
    combo = _combination(_column(result, "C1-GF"))

    assert combo["end_moment_1_x_kNm"] == pytest.approx(-5.0)
    assert combo["end_moment_2_x_kNm"] == pytest.approx(20.0)
    assert combo["design_axial_load_kN"] == pytest.approx(500.0)
    assert combo["design_axial_load_source"] == "space_frame_member_end_action"
    assert combo["design_result"]["classification_x"] == "slender"
    assert combo["design_result"]["additional_moment_x_kNm"] > 0.0
