import json

from aster_core.frame_action_mapping_cli import main


def test_frame_action_mapping_cli_writes_building_column_action_records(
    tmp_path, monkeypatch, capsys
):
    frame_result = {
        "schema_id": "aster_space_frame_result_v1",
        "analysis_model_id": "frame-model-fixture",
        "model_status": "illustrative_fixture_not_for_design",
        "results_by_combination": [{
            "combination_id": "ULS-1",
            "member_end_actions": [{
                "element_id": "COL-C1-GF",
                "local_axes_global": [
                    [1.0, 0.0, 0.0],
                    [0.0, 1.0, 0.0],
                    [0.0, 0.0, 1.0],
                ],
                "local_end_actions_i": {
                    "axial_kN": 500.0, "shear_y_kN": 5.0, "shear_z_kN": 3.0,
                    "torsion_kNm": 0.0, "moment_y_kNm": -5.0, "moment_z_kNm": 30.0,
                },
                "local_end_actions_j": {
                    "axial_kN": 500.0, "shear_y_kN": -6.0, "shear_z_kN": 2.0,
                    "torsion_kNm": 0.0, "moment_y_kNm": 20.0, "moment_z_kNm": -25.0,
                },
                "source_reference": "fixture://frame/C1",
            }],
        }],
    }
    bindings = {
        "bindings": [{
            "segment_id": "C1-GF", "combination_id": "ULS-1",
            "frame_element_id": "COL-C1-GF",
            "design_axis_x_global": [0.0, 1.0, 0.0],
            "design_axis_y_global": [0.0, 0.0, 1.0],
            "axial_compression_sign": 1,
            "end_moment_sign_x": 1, "end_moment_sign_y": 1,
            "source_reference": "fixture://axis-review/C1-GF",
            "verification_status": "illustrative_fixture_not_for_design",
            "reviewer_role": "fixture_author",
            "reviewer_registration": "NOT_A_REAL_REGISTRATION",
        }]
    }
    frame_path = tmp_path / "frame.json"
    binding_path = tmp_path / "bindings.json"
    output_path = tmp_path / "mapped-actions.json"
    frame_path.write_text(json.dumps(frame_result), encoding="utf-8")
    binding_path.write_text(json.dumps(bindings), encoding="utf-8")
    monkeypatch.setattr(
        "sys.argv",
        [
            "aster-map-frame-actions",
            "--frame-result", str(frame_path),
            "--bindings", str(binding_path),
            "--output", str(output_path),
        ],
    )

    code = main()
    payload = json.loads(output_path.read_text(encoding="utf-8"))
    row = payload["frame_actions"][0]

    assert code == 0
    assert capsys.readouterr().out.strip() == str(output_path.resolve())
    assert row["segment_id"] == "C1-GF"
    assert row["axial_compression_kN"] == 500.0
    assert row["moment_x_kNm"] == 20.0
    assert row["end_moment_1_x_kNm"] == -5.0
    assert row["end_moment_2_x_kNm"] == 20.0
    assert row["moment_y_kNm"] == 30.0
