"""Evidence-gated calibration of PDF page vectors into architectural millimetres.

PDF page points are never treated as millimetres automatically. A user/source-
verified dimension maps two page coordinates to two model coordinates. Separate
control points test the resulting similarity transform.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping


class DrawingCalibrationError(ValueError):
    """Raised when drawing calibration evidence is incomplete or inconsistent."""


def _point(value: Any, name: str) -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise DrawingCalibrationError(f"{name} must be a two-coordinate point")
    try:
        x, y = float(value[0]), float(value[1])
    except (TypeError, ValueError) as exc:
        raise DrawingCalibrationError(f"{name} must contain numeric coordinates") from exc
    if not math.isfinite(x) or not math.isfinite(y):
        raise DrawingCalibrationError(f"{name} must contain finite coordinates")
    return x, y


def _distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def _load_json(path: str | Path, description: str) -> dict[str, Any]:
    source = Path(path)
    try:
        value = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DrawingCalibrationError(f"Cannot read {description}: {exc}") from exc
    if not isinstance(value, dict):
        raise DrawingCalibrationError(f"{description} root must be an object")
    return value


def _transform_parameters(
    page_a: tuple[float, float],
    page_b: tuple[float, float],
    model_a: tuple[float, float],
    model_b: tuple[float, float],
) -> tuple[float, float]:
    page_dx, page_dy = page_b[0] - page_a[0], page_b[1] - page_a[1]
    model_dx, model_dy = model_b[0] - model_a[0], model_b[1] - model_a[1]
    page_length = math.hypot(page_dx, page_dy)
    model_length = math.hypot(model_dx, model_dy)
    if page_length <= 1e-9 or model_length <= 1e-9:
        raise DrawingCalibrationError("Calibration line endpoints must be distinct")
    scale = model_length / page_length
    rotation = math.atan2(model_dy, model_dx) - math.atan2(page_dy, page_dx)
    return scale, rotation


def _transform_point(
    point: tuple[float, float],
    page_origin: tuple[float, float],
    scale: float,
    rotation: float,
    model_origin: tuple[float, float],
) -> tuple[float, float]:
    dx, dy = point[0] - page_origin[0], point[1] - page_origin[1]
    cosine, sine = math.cos(rotation), math.sin(rotation)
    return (
        model_origin[0] + scale * (cosine * dx - sine * dy),
        model_origin[1] + scale * (sine * dx + cosine * dy),
    )


def calibrate_pdf_vector_sidecar(
    vector_sidecar: str | Path,
    calibration: Mapping[str, Any],
    output_path: str | Path,
) -> dict[str, Any]:
    """Transform raw PDF points to millimetres and measure independent controls.

    No control point yields a preview calibration only, blocked from engineering
    use. Control residuals above the supplied tolerance reject the calibration.
    """
    vectors = _load_json(vector_sidecar, "PDF vector sidecar")
    if vectors.get("schema_version") != "1.0.0":
        raise DrawingCalibrationError("Unsupported vector sidecar schema version")
    if vectors.get("status") not in {
        "extracted", "partial_path_object_limit", "partial_segment_limit", "partial_vertex_limit"
    }:
        raise DrawingCalibrationError("Vector sidecar has no usable extracted geometry")
    if vectors.get("coordinate_space") != "pdf_page_points_origin_bottom_left":
        raise DrawingCalibrationError("Vector sidecar coordinate space is not supported")

    required = (
        "page_number", "dimension_id", "source_reference", "verified_by_user",
        "page_point_a_pt", "page_point_b_pt", "model_point_a_mm",
        "model_point_b_mm", "max_control_residual_mm",
    )
    missing = [name for name in required if name not in calibration]
    if missing:
        raise DrawingCalibrationError("Calibration missing: " + ", ".join(missing))
    if int(calibration["page_number"]) != int(vectors["page_number"]):
        raise DrawingCalibrationError("Calibration page_number does not match vector sidecar page")
    if calibration.get("verified_by_user") is not True:
        raise DrawingCalibrationError("Calibration dimension must be explicitly source-verified or user-confirmed")
    if not str(calibration.get("dimension_id", "")).strip() or not str(calibration.get("source_reference", "")).strip():
        raise DrawingCalibrationError("Calibration requires a dimension ID and drawing page/region source reference")

    page_a = _point(calibration["page_point_a_pt"], "page_point_a_pt")
    page_b = _point(calibration["page_point_b_pt"], "page_point_b_pt")
    model_a = _point(calibration["model_point_a_mm"], "model_point_a_mm")
    model_b = _point(calibration["model_point_b_mm"], "model_point_b_mm")
    tolerance = float(calibration["max_control_residual_mm"])
    if not math.isfinite(tolerance) or tolerance <= 0:
        raise DrawingCalibrationError("max_control_residual_mm must be positive and finite")

    scale, rotation = _transform_parameters(page_a, page_b, model_a, model_b)
    page_distance = _distance(page_a, page_b)
    model_distance = _distance(model_a, model_b)
    residuals: list[dict[str, Any]] = []
    control_points = calibration.get("control_points", [])
    if not isinstance(control_points, list):
        raise DrawingCalibrationError("control_points must be a list")
    for index, item in enumerate(control_points):
        if not isinstance(item, Mapping):
            raise DrawingCalibrationError(f"control_points[{index}] must be an object")
        source_point = _point(item.get("page_point_pt"), f"control_points[{index}].page_point_pt")
        expected = _point(item.get("model_point_mm"), f"control_points[{index}].model_point_mm")
        predicted = _transform_point(source_point, page_a, scale, rotation, model_a)
        error = _distance(predicted, expected)
        residuals.append({
            "control_id": str(item.get("control_id", f"CONTROL-{index+1}")),
            "page_point_pt": list(source_point),
            "expected_model_point_mm": list(expected),
            "predicted_model_point_mm": [round(predicted[0], 5), round(predicted[1], 5)],
            "residual_mm": round(error, 5),
        })

    max_residual = max((x["residual_mm"] for x in residuals), default=None)
    if residuals and max_residual is not None and max_residual > tolerance:
        status = "calibration_rejected_control_residual"
    elif residuals:
        status = "calibrated_validated_by_control_points"
    else:
        status = "calibrated_pending_independent_check"

    calibrated_paths = []
    for path in vectors.get("paths", []):
        if not isinstance(path, Mapping):
            continue
        source_points = path.get("points_page_pt", [])
        transformed = []
        for point_index, raw_point in enumerate(source_points):
            point = _point(raw_point, f"{path.get('subpath_id', 'path')}.points[{point_index}]")
            result = _transform_point(point, page_a, scale, rotation, model_a)
            transformed.append([round(result[0], 5), round(result[1], 5)])
        calibrated_paths.append({
            "subpath_id": path.get("subpath_id"),
            "closed": bool(path.get("closed", False)),
            "source_page_points": source_points,
            "points_model_mm": transformed,
            "point_count": len(transformed),
            "source_object_index": path.get("source_object_index"),
            "source_bounds_page_pt": path.get("source_bounds_page_pt"),
        })

    output = {
        "schema_version": "1.0.0",
        "status": status,
        "source_sidecar": str(vector_sidecar),
        "source_page_number": vectors["page_number"],
        "coordinate_transform": "uniform_scale_rotation_translation_no_reflection",
        "scale_mm_per_pdf_point": round(scale, 10),
        "rotation_radians": round(rotation, 12),
        "rotation_degrees": round(math.degrees(rotation), 8),
        "page_anchor_a_pt": list(page_a),
        "page_anchor_b_pt": list(page_b),
        "model_anchor_a_mm": list(model_a),
        "model_anchor_b_mm": list(model_b),
        "page_anchor_distance_pt": round(page_distance, 8),
        "known_dimension_mm": round(model_distance, 5),
        "dimension_id": calibration["dimension_id"],
        "source_reference": calibration["source_reference"],
        "verified_by_user": True,
        "control_point_count": len(residuals),
        "control_residuals": residuals,
        "maximum_control_residual_mm": max_residual,
        "control_tolerance_mm": tolerance,
        "design_use_status": (
            "blocked" if status == "calibration_rejected_control_residual"
            else "not_ready_without_independent_controls" if not residuals
            else "scale_validated_pending_geometry_semantics"
        ),
        "path_count": len(calibrated_paths),
        "paths": calibrated_paths,
        "limitations": [
            "Calibration applies a uniform scale, 2D rotation and translation; it does not correct skew, perspective or non-uniform distortion.",
            "PDF vector paths remain unclassified drawing geometry; calibration does not identify walls, doors, windows, rooms or structural elements.",
            "Independent control points are required before the coordinate system is treated as validated for engineering use.",
            "A scale-calibrated PDF is not automatically a structurally verified or construction-ready BIM model.",
        ],
    }
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return output
