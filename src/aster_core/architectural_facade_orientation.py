"""Resolve the four architectural facades from a reviewed primary entrance.

This is a deterministic geometry step between a reviewed floor plan and the
architectural BIM builder. It does not perform PDF vision/OCR and will not
guess the front of a building when entrance/frontage evidence is missing.

Coordinates are millimetres in the project's common plan coordinate system.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence


class FacadeOrientationError(ValueError):
    """Raised when facade orientation cannot be resolved from supplied evidence."""


@dataclass(frozen=True)
class FacadeAssignment:
    storey_id: str
    wall_id: str
    facade: str
    outward_normal: tuple[float, float]
    confidence: float
    basis: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _finite(value: Any, name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise FacadeOrientationError(f"{name} must be numeric") from exc
    if not math.isfinite(number):
        raise FacadeOrientationError(f"{name} must be finite")
    return number


def _point(value: Any, name: str) -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise FacadeOrientationError(f"{name} must be [x_mm, y_mm]")
    return _finite(value[0], f"{name}[0]"), _finite(value[1], f"{name}[1]")


def _unit(vector: Sequence[float], name: str) -> tuple[float, float]:
    if len(vector) != 2:
        raise FacadeOrientationError(f"{name} must have two components")
    x, y = _finite(vector[0], f"{name}[0]"), _finite(vector[1], f"{name}[1]")
    length = math.hypot(x, y)
    if length <= 1e-9:
        raise FacadeOrientationError(f"{name} must not be zero")
    return x / length, y / length


def _polygon_centroid(points: Sequence[tuple[float, float]]) -> tuple[float, float]:
    if len(points) < 3:
        raise FacadeOrientationError("footprint_polygon_mm requires at least three vertices")
    twice_area = 0.0
    cx = cy = 0.0
    for index, point in enumerate(points):
        nxt = points[(index + 1) % len(points)]
        cross = point[0] * nxt[1] - nxt[0] * point[1]
        twice_area += cross
        cx += (point[0] + nxt[0]) * cross
        cy += (point[1] + nxt[1]) * cross
    if abs(twice_area) <= 1e-8:
        raise FacadeOrientationError("Footprint polygon has zero area")
    return cx / (3.0 * twice_area), cy / (3.0 * twice_area)


def _wall_normal(
    wall: Mapping[str, Any],
    centroid: tuple[float, float],
    wall_label: str,
) -> tuple[float, float]:
    supplied = wall.get("outward_normal")
    if supplied is not None:
        return _unit(supplied, f"{wall_label}.outward_normal")

    points = wall.get("points_mm")
    if not isinstance(points, list) or len(points) < 2:
        raise FacadeOrientationError(f"{wall_label}.points_mm must contain at least two points")
    start = _point(points[0], f"{wall_label}.points_mm[0]")
    end = _point(points[-1], f"{wall_label}.points_mm[-1]")
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    if length <= 1e-8:
        raise FacadeOrientationError(f"{wall_label} has a zero-length centreline")
    midpoint = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
    # Candidate normals perpendicular to the wall tangent. Choose the one
    # pointing away from the footprint centroid. This is suitable for simple
    # convex footprints; concave/irregular footprints should supply normals.
    candidates = ((dy / length, -dx / length), (-dy / length, dx / length))
    radial = (midpoint[0] - centroid[0], midpoint[1] - centroid[1])
    scores = [normal[0] * radial[0] + normal[1] * radial[1] for normal in candidates]
    if abs(scores[0] - scores[1]) <= 1e-6:
        raise FacadeOrientationError(
            f"{wall_label} outward normal is ambiguous; supply outward_normal for this wall"
        )
    return candidates[0] if scores[0] > scores[1] else candidates[1]


def _facade_for_normal(
    normal: tuple[float, float],
    front: tuple[float, float],
    *,
    minimum_alignment: float,
) -> tuple[str | None, float]:
    # front points outward from the building. The observer stands outside
    # and looks inward (-front); their left is the CCW perpendicular to that
    # viewing direction, i.e. (front_y, -front_x).
    left = (front[1], -front[0])
    right = (-front[1], front[0])
    directions = {
        "front": front,
        "rear": (-front[0], -front[1]),
        "left": left,
        "right": right,
    }
    scores = {name: normal[0] * axis[0] + normal[1] * axis[1] for name, axis in directions.items()}
    name = max(scores, key=scores.get)
    confidence = max(0.0, min(1.0, scores[name]))
    if scores[name] < minimum_alignment:
        return None, confidence
    return name, confidence


def resolve_architectural_facades(
    raw_project: Mapping[str, Any],
    *,
    minimum_alignment: float = 0.50,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Assign front/rear/left/right to exterior walls from reviewed entrance evidence.

    A primary entrance must be explicitly identified in the project data, or a
    user-confirmed front outward vector must be supplied. A generic door is not
    silently assumed to be the main entrance.
    """
    if raw_project.get("schema_version") != "1.0.0" or raw_project.get("units") != "mm":
        raise FacadeOrientationError("Project must use schema_version 1.0.0 and units='mm'")
    if not 0.0 < minimum_alignment <= 1.0:
        raise FacadeOrientationError("minimum_alignment must be in (0, 1]")

    project = json.loads(json.dumps(raw_project))
    building = project.get("building")
    if not isinstance(building, Mapping):
        raise FacadeOrientationError("building must be an object")
    storeys = building.get("storeys")
    if not isinstance(storeys, list) or not storeys:
        raise FacadeOrientationError("building.storeys must contain at least one storey")

    front_reference = project.get("front_reference", {})
    if not isinstance(front_reference, Mapping):
        raise FacadeOrientationError("front_reference must be an object")

    front_vector = front_reference.get("outward_vector")
    reference_basis = ""
    reference_wall_id = None
    if front_vector is not None:
        if front_reference.get("review_state") not in {"user_confirmed", "source_verified"}:
            raise FacadeOrientationError(
                "A supplied front outward_vector requires review_state=user_confirmed or source_verified"
            )
        front = _unit(front_vector, "front_reference.outward_vector")
        reference_basis = "reviewed_front_outward_vector"
    else:
        entrance = front_reference.get("primary_entrance")
        if not isinstance(entrance, Mapping):
            return {
                "schema_version": "1.0.0",
                "status": "front_orientation_confirmation_required",
                "project": project,
                "question": (
                    "Which exterior door is the main entrance/front of the building? "
                    "Please identify its storey and wall, or confirm the front outward direction."
                ),
                "assignments": [],
                "unclassified_wall_ids": [],
                "warnings": [
                    "A door is not automatically the front entrance; a rear/service door may also exist."
                ],
            }
        if entrance.get("review_state") not in {"user_confirmed", "source_verified"}:
            raise FacadeOrientationError("Primary entrance must be user_confirmed or source_verified")
        entrance_storey = str(entrance.get("storey_id", "")).strip()
        reference_wall_id = str(entrance.get("wall_id", "")).strip()
        opening_id = str(entrance.get("opening_id", "")).strip()
        storey = next((item for item in storeys if item.get("storey_id") == entrance_storey), None)
        if storey is None:
            raise FacadeOrientationError("Primary entrance references an unknown storey")
        walls = storey.get("walls", [])
        wall = next((item for item in walls if item.get("id") == reference_wall_id), None)
        if wall is None or wall.get("exterior") is not True:
            raise FacadeOrientationError("Primary entrance wall must be a known exterior wall")
        openings = wall.get("openings", [])
        opening = next((item for item in openings if item.get("id") == opening_id), None)
        if opening is None or opening.get("kind") != "door":
            raise FacadeOrientationError("Primary entrance must reference a door opening on that exterior wall")
        footprint_raw = building.get("footprint_polygon_mm")
        if not isinstance(footprint_raw, list):
            raise FacadeOrientationError(
                "Primary-entrance orientation requires footprint_polygon_mm or a reviewed front outward_vector"
            )
        centroid = _polygon_centroid([_point(p, "footprint_polygon_mm") for p in footprint_raw])
        front = _wall_normal(wall, centroid, f"{entrance_storey}:{reference_wall_id}")
        reference_basis = f"reviewed_primary_entrance:{entrance_storey}:{reference_wall_id}:{opening_id}"

    assignments: list[FacadeAssignment] = []
    unclassified: list[str] = []
    conflicts: list[str] = []
    for storey in storeys:
        storey_id = str(storey.get("storey_id", "")).strip()
        walls = storey.get("walls", [])
        if not isinstance(walls, list):
            raise FacadeOrientationError(f"{storey_id}.walls must be a list")
        footprint_raw = building.get("footprint_polygon_mm")
        if not isinstance(footprint_raw, list):
            # When a reviewed vector is supplied, each wall still needs an
            # explicit outward normal or a polygon to derive one.
            centroid = None
        else:
            centroid = _polygon_centroid([_point(p, "footprint_polygon_mm") for p in footprint_raw])
        for wall in walls:
            if not isinstance(wall, Mapping) or wall.get("exterior") is not True:
                continue
            wall_id = str(wall.get("id", "")).strip()
            if not wall_id:
                raise FacadeOrientationError(f"{storey_id} has an exterior wall without an id")
            if wall.get("outward_normal") is None and centroid is None:
                raise FacadeOrientationError(
                    f"{storey_id}:{wall_id} requires outward_normal when no footprint polygon is supplied"
                )
            try:
                normal = _wall_normal(wall, centroid or (0.0, 0.0), f"{storey_id}:{wall_id}")
            except FacadeOrientationError:
                unclassified.append(f"{storey_id}:{wall_id}")
                continue
            facade, confidence = _facade_for_normal(normal, front, minimum_alignment=minimum_alignment)
            if facade is None:
                unclassified.append(f"{storey_id}:{wall_id}")
                continue
            existing = wall.get("facade")
            if existing and existing != facade and not overwrite_existing:
                conflicts.append(
                    f"{storey_id}:{wall_id}: existing facade '{existing}' conflicts with geometry-derived '{facade}'"
                )
                continue
            assignments.append(FacadeAssignment(
                storey_id=storey_id,
                wall_id=wall_id,
                facade=facade,
                outward_normal=normal,
                confidence=round(confidence, 6),
                basis=reference_basis,
            ))
            wall["facade"] = facade

    if conflicts:
        status = "facade_assignment_conflicts"
    elif unclassified:
        status = "facade_assignment_partial"
    elif not assignments:
        status = "no_exterior_walls_found"
    else:
        status = "facades_resolved_from_reviewed_front"
    return {
        "schema_version": "1.0.0",
        "status": status,
        "project": project,
        "front_direction": {"x": front[0], "y": front[1]},
        "front_reference_basis": reference_basis,
        "assignments": [item.to_dict() for item in assignments],
        "unclassified_wall_ids": sorted(unclassified),
        "conflicts": conflicts,
        "facade_summary": {
            facade: sum(1 for item in assignments if item.facade == facade)
            for facade in ("front", "rear", "left", "right")
        },
        "limitations": [
            "Front/rear/left/right are relative to the reviewed primary entrance/front direction, not assumed from page orientation.",
            "For concave or irregular footprints, provide a verified outward_normal for each exterior wall.",
            "A successful facade assignment does not identify doors/windows from raw PDF imagery and does not prove structural load-bearing status.",
            "Missing facades are reported; ASTER must not mirror or invent missing geometry.",
        ],
    }


def resolve_architectural_facades_file(
    project_path: str | Path,
    output_path: str | Path,
    *,
    minimum_alignment: float = 0.50,
    overwrite_existing: bool = False,
) -> Path:
    source = Path(project_path)
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FacadeOrientationError(f"Cannot read project JSON: {exc}") from exc
    result = resolve_architectural_facades(
        raw, minimum_alignment=minimum_alignment, overwrite_existing=overwrite_existing
    )
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return target
