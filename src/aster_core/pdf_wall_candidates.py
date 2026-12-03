"""Reviewable wall-boundary-pair candidates from calibrated PDF vector linework.

This heuristic detects near-parallel vector segments with plausible spacing and
longitudinal overlap. It does not prove that a pair is a wall: dimensions,
window/door symbols, furniture, hatching and annotations can look similar.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping


class VectorLineworkError(ValueError):
    """Raised when calibrated linework is incomplete or invalid."""


@dataclass(frozen=True)
class LineSegment:
    path_id: str
    segment_index: int
    start_mm: tuple[float, float]
    end_mm: tuple[float, float]
    length_mm: float
    path_closed: bool
    path_segment_count: int


@dataclass(frozen=True)
class WallBoundaryPairCandidate:
    candidate_id: str
    boundary_a: dict[str, Any]
    boundary_b: dict[str, Any]
    centreline_start_mm: tuple[float, float]
    centreline_end_mm: tuple[float, float]
    estimated_separation_mm: float
    separation_variation_mm: float
    overlap_length_mm: float
    overlap_ratio: float
    parallel_angle_difference_degrees: float
    status: str
    caution: str


def _load_json(path: str | Path) -> dict[str, Any]:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VectorLineworkError(f"Cannot read calibrated vector geometry: {exc}") from exc
    if not isinstance(value, dict):
        raise VectorLineworkError("Calibrated vector root must be an object")
    return value


def _read_point(value: Any, description: str) -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise VectorLineworkError(f"{description} must have two coordinates")
    point = (float(value[0]), float(value[1]))
    if not all(math.isfinite(x) for x in point):
        raise VectorLineworkError(f"{description} must be finite")
    return point


def _build_segments(paths: Any, min_length_mm: float) -> list[LineSegment]:
    if not isinstance(paths, list):
        raise VectorLineworkError("paths must be an array")
    result = []
    for path in paths:
        if not isinstance(path, Mapping):
            continue
        path_id = str(path.get("subpath_id", "")).strip()
        points = path.get("points_model_mm", [])
        if not path_id or not isinstance(points, list) or len(points) < 2:
            continue
        parsed = [_read_point(point, f"{path_id}.points_model_mm") for point in points]
        for index, (a, b) in enumerate(zip(parsed, parsed[1:])):
            length = math.hypot(b[0] - a[0], b[1] - a[1])
            if length < min_length_mm or length <= 1e-8:
                continue
            result.append(LineSegment(path_id, index, a, b, length, bool(path.get("closed", False)), len(parsed) - 1))
    return result


def _pair_segments(
    first: LineSegment,
    second: LineSegment,
    *,
    parallel_tolerance_degrees: float,
    min_separation_mm: float,
    max_separation_mm: float,
    min_overlap_mm: float,
    min_overlap_ratio: float,
) -> WallBoundaryPairCandidate | None:
    ax, ay = first.end_mm[0] - first.start_mm[0], first.end_mm[1] - first.start_mm[1]
    bx, by = second.end_mm[0] - second.start_mm[0], second.end_mm[1] - second.start_mm[1]
    ux, uy = ax / first.length_mm, ay / first.length_mm
    vx, vy = bx / second.length_mm, by / second.length_mm
    dot = max(-1.0, min(1.0, ux * vx + uy * vy))
    angle = math.degrees(math.acos(abs(dot)))
    if angle > parallel_tolerance_degrees:
        return None

    delta_x = second.start_mm[0] - first.start_mm[0]
    delta_y = second.start_mm[1] - first.start_mm[1]
    signed_separation_start = ux * delta_y - uy * delta_x
    signed_separation_end = (
        ux * (second.end_mm[1] - first.start_mm[1])
        - uy * (second.end_mm[0] - first.start_mm[0])
    )
    if signed_separation_start * signed_separation_end < 0:
        return None
    separation_variation = abs(signed_separation_start - signed_separation_end)
    separation = (abs(signed_separation_start) + abs(signed_separation_end)) / 2.0
    allowed_variation = max(25.0, separation * 0.10)
    if separation_variation > allowed_variation:
        return None
    if separation < min_separation_mm or separation > max_separation_mm:
        return None

    second_projection_start = delta_x * ux + delta_y * uy
    second_projection_end = (
        (second.end_mm[0] - first.start_mm[0]) * ux
        + (second.end_mm[1] - first.start_mm[1]) * uy
    )
    low = max(0.0, min(second_projection_start, second_projection_end))
    high = min(first.length_mm, max(second_projection_start, second_projection_end))
    overlap = max(0.0, high - low)
    ratio = overlap / min(first.length_mm, second.length_mm)
    if overlap < min_overlap_mm or ratio < min_overlap_ratio:
        return None

    normal_x, normal_y = -uy, ux
    mid_offset = (signed_separation_start + signed_separation_end) / 4.0
    start = (
        first.start_mm[0] + ux * low + normal_x * mid_offset,
        first.start_mm[1] + uy * low + normal_y * mid_offset,
    )
    end = (
        first.start_mm[0] + ux * high + normal_x * mid_offset,
        first.start_mm[1] + uy * high + normal_y * mid_offset,
    )
    boundary_a = {
        "path_id": first.path_id,
        "segment_index": first.segment_index,
        "start_mm": first.start_mm,
        "end_mm": first.end_mm,
        "length_mm": round(first.length_mm, 4),
    }
    boundary_b = {
        "path_id": second.path_id,
        "segment_index": second.segment_index,
        "start_mm": second.start_mm,
        "end_mm": second.end_mm,
        "length_mm": round(second.length_mm, 4),
    }
    identity = "|".join(sorted((
        f"{first.path_id}:{first.segment_index}",
        f"{second.path_id}:{second.segment_index}",
    )))
    stable_id = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
    return WallBoundaryPairCandidate(
        candidate_id=f"WALL-PAIR-{stable_id}",
        boundary_a=boundary_a,
        boundary_b=boundary_b,
        centreline_start_mm=(round(start[0], 4), round(start[1], 4)),
        centreline_end_mm=(round(end[0], 4), round(end[1], 4)),
        estimated_separation_mm=round(separation, 4),
        separation_variation_mm=round(separation_variation, 4),
        overlap_length_mm=round(overlap, 4),
        overlap_ratio=round(ratio, 4),
        parallel_angle_difference_degrees=round(angle, 4),
        status="candidate_requires_human_review",
        caution=(
            "Parallel, spaced linework is not proof of a wall. Verify plan symbols, "
            "dimensions, openings, material notes, drawing scale and cross-sheet evidence."
        ),
    )


def detect_wall_boundary_pairs(
    calibrated_geometry: Mapping[str, Any],
    *,
    min_wall_thickness_mm: float = 75.0,
    max_wall_thickness_mm: float = 450.0,
    min_overlap_mm: float = 300.0,
    min_overlap_ratio: float = 0.60,
    parallel_tolerance_degrees: float = 1.5,
    min_segment_length_mm: float = 300.0,
    max_pair_comparisons: int = 5_000_000,
) -> dict[str, Any]:
    status = calibrated_geometry.get("status")
    if status != "calibrated_validated_by_control_points":
        raise VectorLineworkError(
            "Wall candidate detection requires calibrated geometry with passing independent control points"
        )
    design_use = calibrated_geometry.get("design_use_status")
    if design_use != "scale_validated_pending_geometry_semantics":
        raise VectorLineworkError("Calibrated page is not cleared for geometric candidate generation")
    if not 0 < min_wall_thickness_mm < max_wall_thickness_mm:
        raise VectorLineworkError("Wall thickness interval must be positive and increasing")
    if min_overlap_mm <= 0 or not 0 < min_overlap_ratio <= 1:
        raise VectorLineworkError("Overlap requirements must be positive and the ratio must be in (0, 1]")
    if not 0 < parallel_tolerance_degrees < 15:
        raise VectorLineworkError("parallel_tolerance_degrees must be between 0 and 15")
    if min_segment_length_mm <= 0:
        raise VectorLineworkError("min_segment_length_mm must be positive")
    if max_pair_comparisons < 1:
        raise VectorLineworkError("max_pair_comparisons must be positive")

    segments = _build_segments(calibrated_geometry.get("paths", []), min_segment_length_mm)
    candidates: list[WallBoundaryPairCandidate] = []
    pair_comparisons = 0
    truncated = False
    for first_index, first in enumerate(segments):
        for second in segments[first_index + 1:]:
            if first.path_id == second.path_id:
                index_gap = abs(first.segment_index - second.segment_index)
                adjacent = index_gap == 1 or (
                    first.path_closed and second.path_closed
                    and index_gap == first.path_segment_count - 1
                )
                if adjacent:
                    continue
            if pair_comparisons >= max_pair_comparisons:
                truncated = True
                break
            pair_comparisons += 1
            candidate = _pair_segments(
                first, second,
                parallel_tolerance_degrees=parallel_tolerance_degrees,
                min_separation_mm=min_wall_thickness_mm,
                max_separation_mm=max_wall_thickness_mm,
                min_overlap_mm=min_overlap_mm,
                min_overlap_ratio=min_overlap_ratio,
            )
            if candidate is not None:
                candidates.append(candidate)
        if truncated:
            break

    candidates.sort(
        key=lambda item: (
            -item.overlap_length_mm,
            item.estimated_separation_mm,
            item.candidate_id,
        )
    )
    return {
        "schema_version": "1.0.0",
        "status": "candidate_detection_partial_pair_limit" if truncated else "candidate_detection_complete",
        "pair_comparisons": pair_comparisons,
        "pair_comparison_limit": max_pair_comparisons,
        "source_page_number": calibrated_geometry.get("source_page_number"),
        "source_sidecar": calibrated_geometry.get("source_sidecar"),
        "calibration_status": calibrated_geometry.get("status"),
        "line_segment_count": len(segments),
        "candidate_count": len(candidates),
        "parameters": {
            "min_wall_thickness_mm": min_wall_thickness_mm,
            "max_wall_thickness_mm": max_wall_thickness_mm,
            "min_overlap_mm": min_overlap_mm,
            "min_overlap_ratio": min_overlap_ratio,
            "parallel_tolerance_degrees": parallel_tolerance_degrees,
            "min_segment_length_mm": min_segment_length_mm,
        },
        "candidates": [asdict(item) for item in candidates],
        "limitations": [
            "The detector identifies geometric patterns only; it does not classify them as confirmed walls.",
            "Dimension lines, window/door outlines, stairs, furniture and annotations may create false candidates.",
            "Wall openings, junctions, wall types, material, load-bearing status and facade role still require separate interpretation.",
            "The detector uses the supplied thickness interval as a search filter, not as an engineering specification.",
            "No structural element, member size, load-bearing status or code compliance is derived by this detector.",
        ],
    }


def detect_wall_pairs_file(
    calibrated_path: str | Path,
    output_path: str | Path,
    **parameters: Any,
) -> dict[str, Any]:
    raw = _load_json(calibrated_path)
    result = detect_wall_boundary_pairs(raw, **parameters)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return result
