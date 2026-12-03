import json

import pytest

from aster_core.drawing_scale_calibration import (
    DrawingCalibrationError,
    calibrate_pdf_vector_sidecar,
)


def _sidecar(path):
    path.write_text(json.dumps({
        "schema_version": "1.0.0",
        "page_number": 1,
        "status": "extracted",
        "coordinate_space": "pdf_page_points_origin_bottom_left",
        "paths": [{
            "subpath_id": "P1-1",
            "closed": True,
            "points_page_pt": [[0, 0], [100, 0], [100, 100], [0, 100], [0, 0]],
            "point_count": 5,
            "source_object_index": 0,
            "source_bounds_page_pt": [0, 0, 100, 100],
        }],
    }), encoding="utf-8")


def _calibration():
    return {
        "page_number": 1,
        "dimension_id": "DIM-A-B",
        "source_reference": "A-101 page 1 dimension chain AB",
        "verified_by_user": True,
        "page_point_a_pt": [0, 0],
        "page_point_b_pt": [100, 0],
        "model_point_a_mm": [0, 0],
        "model_point_b_mm": [1000, 0],
        "max_control_residual_mm": 2,
        "control_points": [
            {"control_id": "C1", "page_point_pt": [0, 100], "model_point_mm": [0, 1000]},
            {"control_id": "C2", "page_point_pt": [100, 100], "model_point_mm": [1000, 1000]},
        ],
    }


def test_two_point_scale_and_independent_controls_calibrate_page_geometry(tmp_path):
    sidecar = tmp_path / "vectors.json"
    output = tmp_path / "calibrated.json"
    _sidecar(sidecar)

    result = calibrate_pdf_vector_sidecar(sidecar, _calibration(), output)

    assert result["status"] == "calibrated_validated_by_control_points"
    assert result["design_use_status"] == "scale_validated_pending_geometry_semantics"
    assert result["scale_mm_per_pdf_point"] == 10
    assert result["maximum_control_residual_mm"] == 0
    assert result["paths"][0]["points_model_mm"][2] == [1000, 1000]
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["source_page_number"] == 1
    assert saved["known_dimension_mm"] == 1000


def test_similarity_transform_handles_rotated_plan_axes(tmp_path):
    sidecar = tmp_path / "vectors.json"
    output = tmp_path / "rotated.json"
    _sidecar(sidecar)
    calibration = _calibration()
    calibration.update({
        "page_point_a_pt": [10, 10],
        "page_point_b_pt": [10, 110],
        "model_point_a_mm": [100, 200],
        "model_point_b_mm": [1100, 200],
        "control_points": [
            {"control_id": "C1", "page_point_pt": [10, 60], "model_point_mm": [600, 200]},
        ],
    })
    result = calibrate_pdf_vector_sidecar(sidecar, calibration, output)
    assert result["status"] == "calibrated_validated_by_control_points"
    assert result["rotation_degrees"] == -90.0


def test_control_point_residual_above_tolerance_rejects_calibration(tmp_path):
    sidecar = tmp_path / "vectors.json"
    _sidecar(sidecar)
    calibration = _calibration()
    calibration["control_points"][0]["model_point_mm"] = [0, 1050]
    result = calibrate_pdf_vector_sidecar(sidecar, calibration, tmp_path / "rejected.json")
    assert result["status"] == "calibration_rejected_control_residual"
    assert result["design_use_status"] == "blocked"
    assert result["maximum_control_residual_mm"] == 50


def test_no_independent_controls_is_preview_only_and_not_engineering_ready(tmp_path):
    sidecar = tmp_path / "vectors.json"
    _sidecar(sidecar)
    calibration = _calibration()
    calibration["control_points"] = []
    result = calibrate_pdf_vector_sidecar(sidecar, calibration, tmp_path / "preview.json")
    assert result["status"] == "calibrated_pending_independent_check"
    assert result["design_use_status"] == "not_ready_without_independent_controls"


def test_unverified_dimension_or_wrong_page_cannot_calibrate(tmp_path):
    sidecar = tmp_path / "vectors.json"
    _sidecar(sidecar)
    calibration = _calibration()
    calibration["verified_by_user"] = False
    with pytest.raises(DrawingCalibrationError, match="explicitly source-verified"):
        calibrate_pdf_vector_sidecar(sidecar, calibration, tmp_path / "no.json")
    calibration["verified_by_user"] = True
    calibration["page_number"] = 2
    with pytest.raises(DrawingCalibrationError, match="does not match"):
        calibrate_pdf_vector_sidecar(sidecar, calibration, tmp_path / "no.json")
