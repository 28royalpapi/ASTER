import pytest

from aster_core.frame_action_mapping import (
    FrameActionMappingError,
    map_space_frame_actions_to_column_segments,
)


def _frame_result(*, axes=None, axial=500.0, shear_y=5.0, shear_z=3.0,
                  torsion=0.0, moment_y=10.0, moment_z=20.0):
    return {
        "schema_id": "aster_space_frame_result_v1",
        "project_id": "MAPPING-TEST",
        "analysis_model_id": "frame-model-001",
        "model_status": "illustrative_fixture_not_for_design",
        "results_by_combination": [{
            "combination_id": "ULS-1",
            "member_end_actions": [{
                "element_id": "COL-C1-GF",
                "local_axes_global": axes or [
                    [1.0, 0.0, 0.0],
                    [0.0, 1.0, 0.0],
                    [0.0, 0.0, 1.0],
                ],
                "local_end_actions_i": {
                    "axial_kN": axial,
                    "shear_y_kN": shear_y,
                    "shear_z_kN": shear_z,
                    "torsion_kNm": torsion,
                    "moment_y_kNm": moment_y,
                    "moment_z_kNm": moment_z,
                },
                "local_end_actions_j": {
                    "axial_kN": axial,
                    "shear_y_kN": shear_y,
                    "shear_z_kN": shear_z,
                    "torsion_kNm": torsion,
                    "moment_y_kNm": moment_y,
                    "moment_z_kNm": moment_z,
                },
                "source_reference": "fixture://frame-element/C1",
            }],
        }],
    }


def _binding(**overrides):
    values = {
        "segment_id": "C1-GF",
        "combination_id": "ULS-1",
        "frame_element_id": "COL-C1-GF",
        "member_end": "i",
        "design_axis_x_global": [0.0, 1.0, 0.0],
        "design_axis_y_global": [0.0, 0.0, 1.0],
        "axial_compression_sign": 1,
        "source_reference": "fixture://reviewed-axis-binding/C1-GF",
        "verification_status": "illustrative_fixture_not_for_design",
        "reviewer_role": "fixture_author",
        "reviewer_registration": "NOT_A_REAL_REGISTRATION",
    }
    values.update(overrides)
    return values


def test_local_actions_are_projected_onto_explicit_global_design_axes():
    result = map_space_frame_actions_to_column_segments(
        space_frame_result=_frame_result(),
        bindings=[_binding()],
    )
    row = result[0]
    assert row["axial_compression_kN"] == pytest.approx(500.0)
    assert row["moment_x_kNm"] == pytest.approx(10.0)
    assert row["moment_y_kNm"] == pytest.approx(20.0)
    assert row["shear_x_kN"] == pytest.approx(5.0)
    assert row["shear_y_kN"] == pytest.approx(3.0)
    assert row["loading_classification"] == "biaxial_bending_about_both_principal_axes"


def test_vertical_column_local_axis_orientation_maps_to_global_x_y_design_axes():
    # A vertical member has local x along global +Z, local y along global -Y,
    # and local z along global +X for this solver's deterministic axis choice.
    axes = [
        [0.0, 0.0, 1.0],
        [0.0, -1.0, 0.0],
        [1.0, 0.0, 0.0],
    ]
    result = map_space_frame_actions_to_column_segments(
        space_frame_result=_frame_result(axes=axes, moment_y=20.0, moment_z=10.0,
                                         shear_y=4.0, shear_z=6.0),
        bindings=[_binding(
            design_axis_x_global=[1.0, 0.0, 0.0],
            design_axis_y_global=[0.0, 1.0, 0.0],
        )],
    )
    row = result[0]
    assert row["moment_x_kNm"] == pytest.approx(10.0)
    assert row["moment_y_kNm"] == pytest.approx(20.0)
    assert row["shear_x_kN"] == pytest.approx(6.0)
    assert row["shear_y_kN"] == pytest.approx(4.0)


def test_axial_sign_convention_is_explicit_and_can_convert_compression_to_positive():
    result = map_space_frame_actions_to_column_segments(
        space_frame_result=_frame_result(axial=-425.0),
        bindings=[_binding(axial_compression_sign=-1)],
    )
    assert result[0]["axial_compression_kN"] == pytest.approx(425.0)


def test_column_tension_is_not_passed_to_the_compression_only_column_solver():
    with pytest.raises(FrameActionMappingError, match="axial tension"):
        map_space_frame_actions_to_column_segments(
            space_frame_result=_frame_result(axial=200.0),
            bindings=[_binding(axial_compression_sign=-1)],
        )


def test_missing_compression_sign_is_rejected_instead_of_guessed():
    binding = _binding()
    binding.pop("axial_compression_sign")
    with pytest.raises(FrameActionMappingError, match="explicit axial_compression_sign"):
        map_space_frame_actions_to_column_segments(
            space_frame_result=_frame_result(), bindings=[binding]
        )


def test_design_axes_must_be_orthogonal_and_perpendicular_to_member():
    with pytest.raises(FrameActionMappingError, match="not orthogonal"):
        map_space_frame_actions_to_column_segments(
            space_frame_result=_frame_result(),
            bindings=[_binding(design_axis_y_global=[0.0, 1.0, 0.0])],
        )


def test_every_column_segment_and_combination_binding_must_be_unique():
    with pytest.raises(FrameActionMappingError, match="Duplicate column action binding"):
        map_space_frame_actions_to_column_segments(
            space_frame_result=_frame_result(),
            bindings=[_binding(), _binding()],
        )


def test_mapping_preserves_model_and_source_traceability():
    row = map_space_frame_actions_to_column_segments(
        space_frame_result=_frame_result(), bindings=[_binding()]
    )[0]
    assert row["analysis_model_id"] == "frame-model-001"
    assert row["frame_element_id"] == "COL-C1-GF"
    assert row["frame_member_source_reference"] == "fixture://frame-element/C1"
    assert row["verification_status"] == "illustrative_fixture_not_for_design"


def test_paired_column_end_mapping_preserves_signed_m1_and_positive_m2():
    from aster_core.frame_action_mapping import map_space_frame_column_end_pairs

    frame = _frame_result()
    member = frame["results_by_combination"][0]["member_end_actions"][0]
    member["local_end_actions_i"].update({
        "moment_y_kNm": -5.0, "moment_z_kNm": 30.0,
        "shear_y_kN": 4.0, "shear_z_kN": 3.0,
    })
    member["local_end_actions_j"].update({
        "moment_y_kNm": 20.0, "moment_z_kNm": -25.0,
        "shear_y_kN": -6.0, "shear_z_kN": 2.0,
    })
    binding = _binding(end_moment_sign_x=1, end_moment_sign_y=1)
    result = map_space_frame_column_end_pairs(
        space_frame_result=frame,
        bindings=[binding],
    )[0]

    assert result["member_end"] == "both"
    assert result["moment_x_kNm"] == pytest.approx(20.0)
    assert result["end_moment_1_x_kNm"] == pytest.approx(-5.0)
    assert result["end_moment_2_x_kNm"] == pytest.approx(20.0)
    assert result["moment_y_kNm"] == pytest.approx(30.0)
    assert result["end_moment_1_y_kNm"] == pytest.approx(-25.0)
    assert result["end_moment_2_y_kNm"] == pytest.approx(30.0)
    assert result["shear_x_kN"] == pytest.approx(6.0)
    assert result["shear_y_kN"] == pytest.approx(3.0)
    assert result["member_end_action_sources"] == {
        "i": "fixture://frame-element/C1",
        "j": "fixture://frame-element/C1",
    }


def test_paired_column_end_mapping_requires_explicit_moment_sign_conventions():
    from aster_core.frame_action_mapping import map_space_frame_column_end_pairs

    binding = _binding()
    with pytest.raises(FrameActionMappingError, match="end_moment_sign_x"):
        map_space_frame_column_end_pairs(
            space_frame_result=_frame_result(),
            bindings=[binding],
        )
