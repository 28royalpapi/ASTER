"""Deterministic first-pass layer planning for straight/polyline wall paths.

This module is intentionally conservative. It plans normalized paths for a
simulator; it does not generate machine-specific G-code or certify a building.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil, hypot
from typing import Sequence

from .models import PrinterProfile


@dataclass(frozen=True)
class WallPath:
    """A wall centreline represented by XY points in millimetres."""
    points_mm: tuple[tuple[float, float], ...]
    height_mm: float
    base_elevation_mm: float = 0.0
    element_id: str | None = None


@dataclass(frozen=True)
class PlanRequest:
    job_id: str
    wall_paths: tuple[WallPath, ...]
    layer_height_mm: float
    bead_width_mm: float
    requested_speed_mm_s: float
    floor_count: int = 1


@dataclass(frozen=True)
class LayerMove:
    """One deposition event in the 4D sequence (geometry + time)."""
    layer_index: int
    z_mm: float
    path_index: int
    points_xyz_mm: tuple[tuple[float, float, float], ...]
    start_time_seconds: float
    end_time_seconds: float
    operation: str = "deposit"
    deposit_height_mm: float = 0.0


@dataclass(frozen=True)
class PlanIssue:
    code: str
    severity: str
    message: str


@dataclass(frozen=True)
class PrintPlan:
    job_id: str
    printer_profile_id: str
    status: str
    layer_count: int
    moves: tuple[LayerMove, ...]
    total_path_length_mm: float
    estimated_material_m3: float
    estimated_motion_time_seconds: float
    issues: tuple[PlanIssue, ...]
    estimate_limits: tuple[str, ...]


class PlanningError(ValueError):
    """Raised when the request is mathematically invalid or lacks geometry."""


def _polyline_length(points: Sequence[tuple[float, float]]) -> float:
    return sum(
        hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1])
        for i in range(len(points) - 1)
    )


def _verified_limit(value: object) -> float | None:
    if getattr(value, "is_verified", False):
        number = getattr(value, "value", None)
        if isinstance(number, (int, float)):
            return float(number)
    return None


def plan_print(request: PlanRequest, printer: PrinterProfile) -> PrintPlan:
    """Create a first-pass 4D deposition schedule and machine-neutral paths.

    A plan with a blocking issue is returned as blocked for review, not silently
    clamped to printer limits. Unknown capabilities generate warnings.
    """
    if not request.job_id.strip():
        raise PlanningError("job_id must not be empty")
    if not request.wall_paths:
        raise PlanningError("At least one wall path is required")
    if request.layer_height_mm <= 0 or request.bead_width_mm <= 0:
        raise PlanningError("Layer height and bead width must be positive")
    if request.requested_speed_mm_s <= 0:
        raise PlanningError("Requested print speed must be positive")
    if request.floor_count < 1:
        raise PlanningError("floor_count must be at least one")

    issues: list[PlanIssue] = []
    blockers = False

    for index, wall in enumerate(request.wall_paths):
        if wall.height_mm <= 0 or len(wall.points_mm) < 2 or wall.base_elevation_mm < 0:
            raise PlanningError(f"Wall path {index} needs positive height, non-negative base elevation and at least two points")
        if any(not (isinstance(x, (int, float)) and isinstance(y, (int, float)))
               for x, y in wall.points_mm):
            raise PlanningError(f"Wall path {index} contains non-numeric coordinates")

    max_layer = _verified_limit(printer.max_layer_height_mm)
    if max_layer is None:
        issues.append(PlanIssue(
            "layer_height_limit_unknown", "warning",
            "Printer maximum layer height is not verified; layer setting requires machine-owner confirmation."
        ))
    elif request.layer_height_mm > max_layer:
        blockers = True
        issues.append(PlanIssue(
            "layer_height_exceeded", "blocking",
            f"Requested layer height {request.layer_height_mm:g} mm exceeds verified printer limit {max_layer:g} mm."
        ))

    min_layer = _verified_limit(printer.min_layer_height_mm)
    if min_layer is not None and request.layer_height_mm < min_layer:
        blockers = True
        issues.append(PlanIssue(
            "layer_height_below_minimum", "blocking",
            f"Requested layer height {request.layer_height_mm:g} mm is below verified minimum {min_layer:g} mm."
        ))

    max_width = _verified_limit(printer.max_bead_width_mm)
    if max_width is None:
        issues.append(PlanIssue(
            "bead_width_limit_unknown", "warning",
            "Maximum bead width is not verified for this profile."
        ))
    elif request.bead_width_mm > max_width:
        blockers = True
        issues.append(PlanIssue(
            "bead_width_exceeded", "blocking",
            f"Requested bead width {request.bead_width_mm:g} mm exceeds verified limit {max_width:g} mm."
        ))

    max_speed = _verified_limit(printer.max_deposition_speed_mm_s)
    if max_speed is None:
        issues.append(PlanIssue(
            "deposition_speed_limit_unknown", "warning",
            "Maximum deposition speed is not verified; requested speed must be confirmed against the exact machine configuration."
        ))
    elif request.requested_speed_mm_s > max_speed:
        blockers = True
        issues.append(PlanIssue(
            "deposition_speed_exceeded", "blocking",
            f"Requested speed {request.requested_speed_mm_s:g} mm/s exceeds verified limit {max_speed:g} mm/s."
        ))

    max_stories = _verified_limit(printer.max_stories)
    if max_stories is None:
        issues.append(PlanIssue(
            "story_capacity_unknown", "warning",
            "No verified story-count capability is recorded. Printer reach alone must not be converted into a floor-count claim."
        ))
    elif request.floor_count > max_stories:
        blockers = True
        issues.append(PlanIssue(
            "story_capacity_exceeded", "blocking",
            f"Requested {request.floor_count} floors exceeds the documented capability claim of {int(max_stories)}."
        ))

    all_points = [point for wall in request.wall_paths for point in wall.points_mm]
    width = max(x for x, _ in all_points) - min(x for x, _ in all_points)
    depth = max(y for _, y in all_points) - min(y for _, y in all_points)
    height = max(wall.base_elevation_mm + wall.height_mm for wall in request.wall_paths)

    for axis, actual, cap in (
        ("X", width, printer.envelope_x_mm),
        ("Y", depth, printer.envelope_y_mm),
        ("Z", height, printer.envelope_z_mm),
    ):
        maximum = _verified_limit(cap)
        if maximum is None:
            issues.append(PlanIssue(
                f"axis_{axis.lower()}_envelope_unknown", "warning",
                f"Verified {axis}-axis printable envelope is unavailable for this profile."
            ))
        elif actual > maximum:
            blockers = True
            issues.append(PlanIssue(
                f"axis_{axis.lower()}_envelope_exceeded", "blocking",
                f"Requested {axis}-extent {actual:g} mm exceeds verified envelope {maximum:g} mm."
            ))

    # Build candidates per wall, then sort by absolute elevation. This lets
    # ground-floor walls finish before upper-floor walls whose bases are higher.
    candidates: list[tuple[float, int, int, float, WallPath]] = []
    for path_index, wall in enumerate(request.wall_paths):
        wall_layers = ceil(wall.height_mm / request.layer_height_mm)
        for layer_index in range(wall_layers):
            local_top = min((layer_index + 1) * request.layer_height_mm, wall.height_mm)
            deposit_height = local_top - layer_index * request.layer_height_mm
            absolute_z = wall.base_elevation_mm + local_top
            candidates.append((absolute_z, path_index, layer_index, deposit_height, wall))
    candidates.sort(key=lambda item: (item[0], item[1]))

    total_length = 0.0
    material_volume_mm3 = 0.0
    elapsed = 0.0
    moves: list[LayerMove] = []
    for absolute_z, path_index, layer_index, deposit_height, wall in candidates:
        path_length = _polyline_length(wall.points_mm)
        duration = path_length / request.requested_speed_mm_s
        xyz = tuple((x, y, absolute_z) for x, y in wall.points_mm)
        moves.append(LayerMove(
            layer_index=layer_index,
            z_mm=absolute_z,
            path_index=path_index,
            points_xyz_mm=xyz,
            start_time_seconds=elapsed,
            end_time_seconds=elapsed + duration,
            deposit_height_mm=deposit_height,
        ))
        elapsed += duration
        total_length += path_length
        material_volume_mm3 += path_length * request.bead_width_mm * deposit_height

    layer_count = len({move.z_mm for move in moves})
    material_m3 = material_volume_mm3 / 1_000_000_000
    status = "blocked" if blockers else ("needs_review" if issues else "simulation_candidate")
    limits = (
        "Time estimate excludes acceleration, cornering, travel moves, priming, pauses, pump response, setup and cleaning.",
        "Material estimate uses a rectangular bead cross-section approximation; it is not a mix-design quantity.",
        "Wall paths are repeated at each layer; openings, reinforcement, supports, intersections and non-planar paths are not yet modelled.",
        "The output is machine-neutral and is not executable printer code.",
        "No structural, durability, fire, code-compliance or construction-safety approval is implied.",
    )
    return PrintPlan(
        job_id=request.job_id,
        printer_profile_id=printer.profile_id,
        status=status,
        layer_count=layer_count,
        moves=tuple(moves),
        total_path_length_mm=total_length,
        estimated_material_m3=material_m3,
        estimated_motion_time_seconds=elapsed,
        issues=tuple(issues),
        estimate_limits=limits,
    )
