"""Parametric architectural BIM reconstruction and GLB export.

This module turns an evidence-reviewed architectural geometry package into a
semantic, multi-storey 3D model. It deliberately separates architectural
geometry from structural design: a wall is not assumed to be load-bearing,
and structural grid points are proposals until analysed and reviewed.

Input geometry is in millimetres. GLB coordinates are exported in metres.
"""
from __future__ import annotations

import json
import math
import struct
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


SCHEMA_VERSION = "1.0.0"
FACADE_NAMES = {"front", "rear", "left", "right"}
VERIFIED_VIEW_STATES = {"source_verified", "user_confirmed"}


class ArchitecturalModelError(ValueError):
    """Raised when the architectural model input is incomplete or inconsistent."""


@dataclass(frozen=True)
class BimElement:
    element_id: str
    ifc_class: str
    element_type: str
    storey_id: str
    name: str
    properties: dict[str, Any]
    triangles_mm: tuple[tuple[tuple[float, float, float], ...], ...]


@dataclass(frozen=True)
class StructuralCandidate:
    candidate_id: str
    candidate_type: str
    storey_id: str
    start_mm: tuple[float, float, float]
    end_mm: tuple[float, float, float]
    basis: str
    status: str = "concept_candidate_not_designed"


@dataclass(frozen=True)
class ArchitecturalBimModel:
    project_id: str
    project_name: str
    schema_version: str
    status: str
    storeys: tuple[dict[str, Any], ...]
    views: tuple[dict[str, Any], ...]
    facades: dict[str, dict[str, Any]]
    elements: tuple[BimElement, ...]
    structural_candidates: tuple[StructuralCandidate, ...]
    elevation_checks: tuple[dict[str, Any], ...]
    warnings: tuple[str, ...]
    source_register: tuple[dict[str, Any], ...]

    def to_dict(self, *, include_geometry: bool = False) -> dict[str, Any]:
        elements: list[dict[str, Any]] = []
        for element in self.elements:
            record = {
                "element_id": element.element_id,
                "ifc_class": element.ifc_class,
                "element_type": element.element_type,
                "storey_id": element.storey_id,
                "name": element.name,
                "properties": element.properties,
                "triangle_count": len(element.triangles_mm),
            }
            if include_geometry:
                record["triangles_mm"] = element.triangles_mm
            elements.append(record)
        return {
            "schema_version": self.schema_version,
            "project_id": self.project_id,
            "project_name": self.project_name,
            "status": self.status,
            "storeys": self.storeys,
            "views": self.views,
            "facades": self.facades,
            "elements": elements,
            "structural_candidates": [asdict(x) for x in self.structural_candidates],
            "elevation_checks": self.elevation_checks,
            "warnings": self.warnings,
            "source_register": self.source_register,
            "summary": {
                "storey_count": len(self.storeys),
                "element_count": len(self.elements),
                "element_counts_by_class": _counts(self.elements, "ifc_class"),
                "triangle_count": sum(len(x.triangles_mm) for x in self.elements),
                "structural_candidate_count": len(self.structural_candidates),
            },
            "engineering_limitations": [
                "This is a semantic architectural BIM reconstruction, not a verified structural design.",
                "Architectural walls are not automatically load-bearing structural walls.",
                "Structural candidate axes are not member sizes, reinforcement designs or capacity checks.",
                "Input geometry must be extracted from drawings and source-linked; this module does not perform PDF OCR or vision recognition.",
                "The model does not certify code compliance, fire performance, durability or building lifespan.",
            ],
        }


@dataclass(frozen=True)
class _Opening:
    opening_id: str
    kind: str
    offset_mm: float
    width_mm: float
    sill_mm: float
    height_mm: float
    name: str


def _counts(items: Sequence[Any], field: str) -> dict[str, int]:
    result: dict[str, int] = {}
    for item in items:
        key = str(getattr(item, field))
        result[key] = result.get(key, 0) + 1
    return dict(sorted(result.items()))


def load_architectural_project(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ArchitecturalModelError(f"Cannot read architectural project: {exc}") from exc
    if not isinstance(raw, dict):
        raise ArchitecturalModelError("Architectural project root must be a JSON object")
    return raw


def _number(value: Any, name: str, *, minimum: float | None = None) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ArchitecturalModelError(f"{name} must be numeric") from exc
    if not math.isfinite(number):
        raise ArchitecturalModelError(f"{name} must be finite")
    if minimum is not None and number < minimum:
        raise ArchitecturalModelError(f"{name} must be at least {minimum:g}")
    return number


def _point2(value: Any, name: str) -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ArchitecturalModelError(f"{name} must be [x_mm, y_mm]")
    return (_number(value[0], f"{name}[0]"), _number(value[1], f"{name}[1]"))


def _point3(value: Any, name: str) -> tuple[float, float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ArchitecturalModelError(f"{name} must be [x_mm, y_mm, z_mm]")
    return tuple(_number(value[i], f"{name}[{i}]") for i in range(3))  # type: ignore[return-value]


def _distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def _polyline_length(points: Sequence[tuple[float, float]]) -> float:
    return sum(_distance(points[i], points[i + 1]) for i in range(len(points) - 1))


def _station_point(
    points: Sequence[tuple[float, float]], station: float
) -> tuple[tuple[float, float], tuple[float, float]]:
    walked = 0.0
    for index in range(len(points) - 1):
        a, b = points[index], points[index + 1]
        length = _distance(a, b)
        if length <= 1e-9:
            continue
        if station <= walked + length + 1e-8:
            ratio = min(1.0, max(0.0, (station - walked) / length))
            tangent = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
            return (
                (a[0] + (b[0] - a[0]) * ratio, a[1] + (b[1] - a[1]) * ratio),
                tangent,
            )
        walked += length
    a, b = points[-2], points[-1]
    length = _distance(a, b)
    if length <= 1e-9:
        raise ArchitecturalModelError("Wall polyline contains a zero-length final segment")
    return (b, ((b[0] - a[0]) / length, (b[1] - a[1]) / length))


def _box_triangles(
    origin: tuple[float, float, float],
    axis_x: tuple[float, float, float],
    axis_y: tuple[float, float, float],
    axis_z: tuple[float, float, float],
    length_x: float,
    length_y: float,
    length_z: float,
) -> list[tuple[tuple[float, float, float], ...]]:
    if min(length_x, length_y, length_z) <= 1e-7:
        return []
    ox, oy, oz = origin
    ax, ay, az = axis_x
    bx, by, bz = axis_y
    cx, cy, cz = axis_z

    def v(x: float, y: float, z: float) -> tuple[float, float, float]:
        return (
            ox + ax * x + bx * y + cx * z,
            oy + ay * x + by * y + cy * z,
            oz + az * x + bz * y + cz * z,
        )

    p = [
        v(0, 0, 0), v(length_x, 0, 0), v(length_x, length_y, 0), v(0, length_y, 0),
        v(0, 0, length_z), v(length_x, 0, length_z),
        v(length_x, length_y, length_z), v(0, length_y, length_z),
    ]
    quads = [
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    result = []
    for a, b, c, d in quads:
        result.append((p[a], p[b], p[c]))
        result.append((p[a], p[c], p[d]))
    return result


def _polygon_area(points: Sequence[tuple[float, float]]) -> float:
    return 0.5 * sum(
        points[i][0] * points[(i + 1) % len(points)][1]
        - points[(i + 1) % len(points)][0] * points[i][1]
        for i in range(len(points))
    )


def _cross2(
    a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]
) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _point_in_triangle(
    p: tuple[float, float],
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
) -> bool:
    e = 1e-8
    c1, c2, c3 = _cross2(a, b, p), _cross2(b, c, p), _cross2(c, a, p)
    return (c1 >= -e and c2 >= -e and c3 >= -e) or (c1 <= e and c2 <= e and c3 <= e)


def _triangulate_polygon(points_in: Sequence[tuple[float, float]]) -> list[tuple[int, int, int]]:
    points = list(points_in)
    if len(points) > 1 and _distance(points[0], points[-1]) <= 1e-8:
        points.pop()
    if len(points) < 3:
        raise ArchitecturalModelError("Polygon requires at least three distinct vertices")
    if len({(round(x, 7), round(y, 7)) for x, y in points}) != len(points):
        raise ArchitecturalModelError("Polygon contains duplicate vertices")
    area = _polygon_area(points)
    if abs(area) <= 1e-7:
        raise ArchitecturalModelError("Polygon area is zero")
    orientation = 1.0 if area > 0 else -1.0
    remaining = list(range(len(points)))
    triangles: list[tuple[int, int, int]] = []
    guard = 0
    while len(remaining) > 3:
        ear_found = False
        for pos, current in enumerate(remaining):
            previous = remaining[pos - 1]
            following = remaining[(pos + 1) % len(remaining)]
            if orientation * _cross2(points[previous], points[current], points[following]) <= 1e-8:
                continue
            if any(
                _point_in_triangle(points[index], points[previous], points[current], points[following])
                for index in remaining if index not in {previous, current, following}
            ):
                continue
            triangles.append((previous, current, following))
            remaining.pop(pos)
            ear_found = True
            break
        guard += 1
        if not ear_found or guard > len(points) * len(points):
            raise ArchitecturalModelError("Could not triangulate polygon; check for self-intersections")
    triangles.append((remaining[0], remaining[1], remaining[2]))
    if orientation < 0:
        triangles = [(a, c, b) for a, b, c in triangles]
    return triangles


def _extruded_polygon(
    points: Sequence[tuple[float, float]],
    z0: float,
    thickness: float,
) -> list[tuple[tuple[float, float, float], ...]]:
    if thickness <= 0:
        raise ArchitecturalModelError("Slab thickness must be positive")
    indices = _triangulate_polygon(points)
    tris: list[tuple[tuple[float, float, float], ...]] = []
    for a, b, c in indices:
        pa, pb, pc = points[a], points[b], points[c]
        bottom = ((pa[0], pa[1], z0), (pb[0], pb[1], z0), (pc[0], pc[1], z0))
        top = ((pa[0], pa[1], z0 + thickness), (pb[0], pb[1], z0 + thickness), (pc[0], pc[1], z0 + thickness))
        tris.extend([bottom, (top[0], top[2], top[1])])
    for index, a in enumerate(points):
        b = points[(index + 1) % len(points)]
        p0, p1 = (a[0], a[1], z0), (b[0], b[1], z0)
        p2, p3 = (b[0], b[1], z0 + thickness), (a[0], a[1], z0 + thickness)
        tris.extend([(p0, p1, p2), (p0, p2, p3)])
    return tris


def _parse_openings(raw: Any, wall_id: str, wall_length: float, wall_height: float) -> list[_Opening]:
    if not isinstance(raw, list):
        raise ArchitecturalModelError(f"Openings for wall {wall_id} must be a list")
    openings: list[_Opening] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise ArchitecturalModelError(f"Opening {wall_id}[{index}] must be an object")
        opening_id = str(item.get("id", "")).strip()
        if not opening_id or opening_id in seen:
            raise ArchitecturalModelError(f"Opening IDs on wall {wall_id} must be non-empty and unique")
        seen.add(opening_id)
        kind = str(item.get("kind", "")).lower()
        if kind not in {"door", "window"}:
            raise ArchitecturalModelError(f"Opening {opening_id} kind must be door or window")
        offset = _number(item.get("offset_mm"), f"{opening_id}.offset_mm", minimum=0)
        width = _number(item.get("width_mm"), f"{opening_id}.width_mm", minimum=1)
        sill = _number(item.get("sill_mm", 0), f"{opening_id}.sill_mm", minimum=0)
        height = _number(item.get("height_mm"), f"{opening_id}.height_mm", minimum=1)
        if offset + width > wall_length + 1e-6:
            raise ArchitecturalModelError(f"Opening {opening_id} extends beyond host wall {wall_id}")
        if sill + height > wall_height + 1e-6:
            raise ArchitecturalModelError(f"Opening {opening_id} extends above host wall {wall_id}")
        if kind == "door" and sill > 1e-6:
            raise ArchitecturalModelError(f"Door {opening_id} must start at the wall base in this model version")
        openings.append(_Opening(
            opening_id=opening_id, kind=kind, offset_mm=offset,
            width_mm=width, sill_mm=sill, height_mm=height,
            name=str(item.get("name", opening_id)),
        ))
    openings.sort(key=lambda x: x.offset_mm)
    for left, right in zip(openings, openings[1:]):
        if left.offset_mm + left.width_mm > right.offset_mm + 1e-6:
            raise ArchitecturalModelError(f"Openings {left.opening_id} and {right.opening_id} overlap on wall {wall_id}")
    return openings


def _wall_mesh(
    points: Sequence[tuple[float, float]],
    thickness: float,
    base_z: float,
    height: float,
    openings: Sequence[_Opening],
) -> list[tuple[tuple[float, float, float], ...]]:
    if len(points) < 2 or thickness <= 0 or height <= 0:
        raise ArchitecturalModelError("Wall requires a polyline, positive thickness and positive height")
    segment_lengths = [_distance(points[i], points[i + 1]) for i in range(len(points) - 1)]
    if any(length <= 1e-7 for length in segment_lengths):
        raise ArchitecturalModelError("Wall polyline contains a zero-length segment")
    total = sum(segment_lengths)
    tris: list[tuple[tuple[float, float, float], ...]] = []
    walked = 0.0
    z_breaks = sorted({0.0, height, *[
        value for opening in openings for value in (opening.sill_mm, opening.sill_mm + opening.height_mm)
    ]})
    for index, length in enumerate(segment_lengths):
        a, b = points[index], points[index + 1]
        dx, dy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        nx, ny = -dy, dx
        station0, station1 = walked, walked + length
        breaks = {station0, station1}
        for opening in openings:
            if station0 < opening.offset_mm < station1:
                breaks.add(opening.offset_mm)
            opening_end = opening.offset_mm + opening.width_mm
            if station0 < opening_end < station1:
                breaks.add(opening_end)
        x_breaks = sorted(breaks)
        for u0, u1 in zip(x_breaks, x_breaks[1:]):
            mid_u = (u0 + u1) / 2
            for z0, z1 in zip(z_breaks, z_breaks[1:]):
                mid_z = (z0 + z1) / 2
                inside_opening = any(
                    opening.offset_mm < mid_u < opening.offset_mm + opening.width_mm
                    and opening.sill_mm < mid_z < opening.sill_mm + opening.height_mm
                    for opening in openings
                )
                if inside_opening:
                    continue
                local0, local1 = u0 - station0, u1 - station0
                origin = (
                    a[0] + dx * local0 - nx * thickness / 2,
                    a[1] + dy * local0 - ny * thickness / 2,
                    base_z + z0,
                )
                tris.extend(_box_triangles(
                    origin,
                    (dx, dy, 0), (nx, ny, 0), (0, 0, 1),
                    local1 - local0, thickness, z1 - z0,
                ))
        walked += length
    if walked > total + 1e-5:
        raise ArchitecturalModelError("Internal wall chainage error")
    return tris


def _opening_mesh(
    points: Sequence[tuple[float, float]],
    opening: _Opening,
    base_z: float,
    wall_thickness: float,
) -> list[tuple[tuple[float, float, float], ...]]:
    centre, tangent = _station_point(points, opening.offset_mm + opening.width_mm / 2)
    nx, ny = -tangent[1], tangent[0]
    panel_depth = 35.0 if opening.kind == "door" else 18.0
    origin = (
        centre[0] - tangent[0] * opening.width_mm / 2 - nx * panel_depth / 2,
        centre[1] - tangent[1] * opening.width_mm / 2 - ny * panel_depth / 2,
        base_z + opening.sill_mm,
    )
    panel = _box_triangles(
        origin, (tangent[0], tangent[1], 0), (nx, ny, 0), (0, 0, 1),
        opening.width_mm, panel_depth, opening.height_mm,
    )
    if opening.kind == "door":
        return panel

    frame_width = min(60.0, opening.width_mm / 8, opening.height_mm / 8)
    frame: list[tuple[tuple[float, float, float], ...]] = []
    frame_depth = max(35.0, wall_thickness * 0.35)
    for x, y, z, lx, ly, lz in (
        (0, 0, 0, opening.width_mm, frame_width, frame_depth),
        (0, 0, opening.height_mm - frame_width, opening.width_mm, frame_width, frame_depth),
        (0, 0, frame_width, frame_width, frame_width, opening.height_mm - 2 * frame_width),
        (opening.width_mm - frame_width, 0, frame_width, frame_width, frame_width, opening.height_mm - 2 * frame_width),
    ):
        frame_origin = (
            centre[0] - tangent[0] * opening.width_mm / 2 + tangent[0] * x - nx * frame_depth / 2,
            centre[1] - tangent[1] * opening.width_mm / 2 + tangent[1] * x - ny * frame_depth / 2,
            base_z + opening.sill_mm + z,
        )
        frame.extend(_box_triangles(
            frame_origin, (tangent[0], tangent[1], 0), (nx, ny, 0), (0, 0, 1),
            lx, ly, lz,
        ))
    return panel + frame


def _add_element(
    elements: list[BimElement],
    *,
    element_id: str,
    ifc_class: str,
    element_type: str,
    storey_id: str,
    name: str,
    properties: Mapping[str, Any],
    triangles: Iterable[tuple[tuple[float, float, float], ...]],
) -> None:
    geometry = tuple(tuple(tuple(float(v) for v in point) for point in tri) for tri in triangles)
    if not geometry:
        raise ArchitecturalModelError(f"Element {element_id} has no generated geometry")
    elements.append(BimElement(
        element_id=element_id, ifc_class=ifc_class, element_type=element_type,
        storey_id=storey_id, name=name, properties=dict(properties),
        triangles_mm=geometry,
    ))


def _inside_polygon(point: tuple[float, float], polygon: Sequence[tuple[float, float]]) -> bool:
    x, y = point
    # Boundary points count as inside: structural grid nodes often lie on the perimeter.
    for index, a in enumerate(polygon):
        b = polygon[(index + 1) % len(polygon)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        cross = (x - a[0]) * dy - (y - a[1]) * dx
        dot = (x - a[0]) * dx + (y - a[1]) * dy
        length_sq = dx * dx + dy * dy
        if abs(cross) <= 1e-7 and -1e-7 <= dot <= length_sq + 1e-7:
            return True
    inside = False
    j = len(polygon) - 1
    for i in range(len(polygon)):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        intersects = ((yi > y) != (yj > y)) and (
            x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-20) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def _make_views(raw_views: Any, storeys: Sequence[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str], dict[str, dict[str, Any]]]:
    if not isinstance(raw_views, list):
        raise ArchitecturalModelError("views must be a list")
    known = {x["storey_id"] for x in storeys}
    views: list[dict[str, Any]] = []
    warnings: list[str] = []
    facades: dict[str, dict[str, Any]] = {
        side: {"view_ids": [], "storey_ids": [], "coverage": "missing", "cross_check_status": "not_run", "element_ids": []}
        for side in sorted(FACADE_NAMES)
    }
    seen: set[str] = set()
    for item in raw_views:
        if not isinstance(item, Mapping):
            raise ArchitecturalModelError("Each view must be an object")
        view_id = str(item.get("view_id", "")).strip()
        if not view_id or view_id in seen:
            raise ArchitecturalModelError("View IDs must be non-empty and unique")
        seen.add(view_id)
        view_type = str(item.get("view_type", "")).lower()
        if view_type not in {"floor_plan", "elevation", "section", "roof_plan", "detail"}:
            raise ArchitecturalModelError(f"View {view_id} has unsupported view_type")
        linked = [str(x) for x in item.get("storey_ids", [])]
        if not set(linked).issubset(known):
            raise ArchitecturalModelError(f"View {view_id} references an unknown storey")
        scope = str(item.get("scope", "unknown"))
        evidence = item.get("scope_evidence", [])
        usable_evidence = [
            x for x in evidence
            if isinstance(x, Mapping)
            and x.get("kind") in {"level_marker", "dimension", "section_reference", "view_extent", "grid_reference", "user_decision"}
            and str(x.get("evidence_id", "")).strip()
        ] if isinstance(evidence, list) else []
        review_state = str(item.get("review_state", "extracted_unverified"))
        if linked and not usable_evidence:
            warnings.append(f"{view_id}: floor/storey links lack level, dimension, section, grid, view-extent or user-decision evidence.")
        if scope == "single_storey" and len(linked) != 1:
            raise ArchitecturalModelError(f"{view_id}: single_storey scope requires exactly one storey")
        if scope in {"whole_building", "multi_storey"} and len(linked) < 2:
            raise ArchitecturalModelError(f"{view_id}: {scope} scope requires at least two storeys")
        orientation = str(item.get("orientation", "")).lower()
        if view_type == "elevation" and orientation in FACADE_NAMES:
            facade = facades[orientation]
            facade["view_ids"].append(view_id)
            facade["storey_ids"] = sorted(set(facade["storey_ids"]) | set(linked), key=lambda x: next(i for i,s in enumerate(storeys) if s["storey_id"] == x))
            facade["coverage"] = "evidence_linked" if usable_evidence and review_state in VERIFIED_VIEW_STATES else "provisional"
        if view_type == "floor_plan":
            if scope != "single_storey" or len(linked) != 1:
                raise ArchitecturalModelError(f"{view_id}: each floor_plan view must identify exactly one storey")
        views.append({
            "view_id": view_id,
            "view_type": view_type,
            "title": str(item.get("title", view_id)),
            "orientation": orientation or None,
            "storey_ids": linked,
            "scope": scope,
            "review_state": review_state,
            "source_reference": item.get("source_reference"),
            "scope_evidence": list(evidence) if isinstance(evidence, list) else [],
            "opening_observations": list(item.get("opening_observations", [])),
            "level_observations": list(item.get("level_observations", [])),
            "scope_status": "evidence_linked" if usable_evidence else "unverified",
        })
    for side, record in facades.items():
        if not record["view_ids"]:
            warnings.append(f"Missing {side} elevation; four-sided architectural review is incomplete.")
        elif len(record["storey_ids"]) != len(storeys):
            warnings.append(f"{side} elevation does not reference every building storey.")
    plan_storeys = {
        storey_id
        for view in views if view["view_type"] == "floor_plan"
        for storey_id in view["storey_ids"]
    }
    for storey in storeys:
        if storey["storey_id"] not in plan_storeys:
            warnings.append(f"No floor-plan view is linked to storey {storey['storey_id']}.")
    return views, warnings, facades


def _check_elevation_consistency(views, facades, elements, storeys):
    """Compare elevation observations with floor-plan-derived BIM facts."""
    checks = []
    storey_by_id = {item["storey_id"]: item for item in storeys}
    wall_by_id = {item.element_id: item for item in elements if item.ifc_class == "IfcWall"}
    openings = {item.element_id: item for item in elements if item.ifc_class in {"IfcDoor", "IfcWindow"}}
    for view in views:
        side = view.get("orientation")
        if view["view_type"] != "elevation" or side not in FACADE_NAMES:
            continue
        linked = set(view["storey_ids"])
        expected = {}
        for opening_id, opening in openings.items():
            host = wall_by_id.get(str(opening.properties.get("host_wall_id", "")))
            if host and host.properties.get("facade") == side and opening.storey_id in linked:
                expected[opening_id] = opening
        observed_raw = view.get("opening_observations", [])
        observed = {str(item.get("element_id")): item for item in observed_raw if isinstance(item, Mapping) and item.get("element_id")} if isinstance(observed_raw, list) else {}
        missing = sorted(set(expected) - set(observed))
        unknown = sorted(set(observed) - set(expected))
        mismatches = []
        for element_id in sorted(set(expected) & set(observed)):
            actual = expected[element_id].properties
            for field in ("width_mm", "height_mm", "sill_mm"):
                if field not in observed[element_id]:
                    mismatches.append(f"{element_id}: elevation observation missing {field}")
                    continue
                measured = _number(observed[element_id][field], f"{element_id}.elevation.{field}")
                target = _number(actual[field], f"{element_id}.plan.{field}")
                tolerance = _number(observed[element_id].get("tolerance_mm", 5), f"{element_id}.tolerance_mm", minimum=0)
                if abs(measured - target) > tolerance:
                    mismatches.append(f"{element_id}: {field} differs; plan={target:g} mm elevation={measured:g} mm tolerance={tolerance:g} mm")
        levels_raw = view.get("level_observations", [])
        levels = {str(item.get("storey_id")): item for item in levels_raw if isinstance(item, Mapping) and item.get("storey_id")} if isinstance(levels_raw, list) else {}
        missing_levels = sorted(linked - set(levels))
        for storey_id in sorted(linked & set(levels)):
            measured = _number(levels[storey_id].get("elevation_mm"), f"{view['view_id']}.{storey_id}.elevation_mm")
            target = storey_by_id[storey_id]["elevation_mm"]
            tolerance = _number(levels[storey_id].get("tolerance_mm", 5), f"{view['view_id']}.{storey_id}.tolerance_mm", minimum=0)
            if abs(measured - target) > tolerance:
                mismatches.append(f"{storey_id}: floor datum differs; plan={target:g} mm elevation={measured:g} mm")
        matched = not missing and not unknown and not mismatches and not missing_levels
        facades[side]["cross_check_status"] = "matched" if matched else "incomplete_or_mismatch"
        checks.append({"view_id": view["view_id"], "facade": side, "status": "matched" if matched else "incomplete_or_mismatch", "expected_openings": len(expected), "observed_openings": len(observed), "missing_opening_ids": missing, "unknown_opening_ids": unknown, "missing_level_storeys": missing_levels, "mismatches": mismatches})
    return checks

def _structural_grid_candidates(
    grid: Any,
    storeys: Sequence[dict[str, Any]],
    footprint: Sequence[tuple[float, float]] | None,
) -> list[StructuralCandidate]:
    if not grid:
        return []
    if not isinstance(grid, Mapping):
        raise ArchitecturalModelError("structural_grid must be an object")
    xs = [_number(x, "structural_grid.x_axes_mm") for x in grid.get("x_axes_mm", [])]
    ys = [_number(y, "structural_grid.y_axes_mm") for y in grid.get("y_axes_mm", [])]
    if len(xs) < 2 or len(ys) < 2:
        raise ArchitecturalModelError("A structural grid requires at least two X and two Y axes")
    if len(set(xs)) != len(xs) or len(set(ys)) != len(ys):
        raise ArchitecturalModelError("Structural grid axes must be unique")
    xs.sort()
    ys.sort()
    selected_storeys = set(grid.get("storey_ids", [x["storey_id"] for x in storeys]))
    known = {x["storey_id"] for x in storeys}
    if not selected_storeys.issubset(known):
        raise ArchitecturalModelError("Structural grid references an unknown storey")
    basis = str(grid.get("basis", "architectural_grid_candidate"))
    result: list[StructuralCandidate] = []
    nodes: dict[tuple[str, int, int], tuple[float, float, float]] = {}
    for storey in storeys:
        if storey["storey_id"] not in selected_storeys:
            continue
        z = storey["elevation_mm"] + storey["height_mm"]
        for ix, x in enumerate(xs):
            for iy, y in enumerate(ys):
                if footprint and not _inside_polygon((x, y), footprint):
                    continue
                node = (x, y, z)
                nodes[(storey["storey_id"], ix, iy)] = node
                result.append(StructuralCandidate(
                    candidate_id=f"{storey['storey_id']}:column-grid-{ix+1}-{iy+1}",
                    candidate_type="column_axis_candidate", storey_id=storey["storey_id"],
                    start_mm=(x, y, storey["elevation_mm"]), end_mm=node,
                    basis=basis,
                ))
        for ix in range(len(xs)):
            for iy in range(len(ys)):
                for dx, dy, axis_label in ((1, 0, "x"), (0, 1, "y")):
                    key_a = (storey["storey_id"], ix, iy)
                    key_b = (storey["storey_id"], ix + dx, iy + dy)
                    if key_a not in nodes or key_b not in nodes:
                        continue
                    result.append(StructuralCandidate(
                        candidate_id=f"{storey['storey_id']}:beam-axis-{axis_label}-{ix}-{iy}",
                        candidate_type="beam_axis_candidate", storey_id=storey["storey_id"],
                        start_mm=nodes[key_a], end_mm=nodes[key_b], basis=basis,
                    ))
    return result


def build_architectural_bim(raw: Mapping[str, Any]) -> ArchitecturalBimModel:
    """Build semantic 3D building elements and a floor/elevation evidence graph."""
    if raw.get("schema_version") != SCHEMA_VERSION:
        raise ArchitecturalModelError(f"schema_version must be {SCHEMA_VERSION}")
    project_id = str(raw.get("project_id", "")).strip()
    project_name = str(raw.get("project_name", "")).strip()
    if not project_id or not project_name:
        raise ArchitecturalModelError("project_id and project_name are required")
    if raw.get("units") != "mm":
        raise ArchitecturalModelError("Input geometry must declare units='mm'")

    building = raw.get("building")
    if not isinstance(building, Mapping):
        raise ArchitecturalModelError("building must be an object")
    storey_inputs = building.get("storeys", [])
    if not isinstance(storey_inputs, list) or not storey_inputs:
        raise ArchitecturalModelError("building.storeys must contain at least one storey")

    storeys: list[dict[str, Any]] = []
    storey_raw_by_id: dict[str, Mapping[str, Any]] = {}
    previous_elevation = -float("inf")
    for item in storey_inputs:
        if not isinstance(item, Mapping):
            raise ArchitecturalModelError("Each storey must be an object")
        sid = str(item.get("storey_id", "")).strip()
        if not sid or sid in storey_raw_by_id:
            raise ArchitecturalModelError("Storey IDs must be non-empty and unique")
        elevation = _number(item.get("elevation_mm"), f"{sid}.elevation_mm")
        height = _number(item.get("height_mm"), f"{sid}.height_mm", minimum=1)
        if elevation <= previous_elevation:
            raise ArchitecturalModelError("Storeys must be ordered by strictly increasing elevation")
        previous_elevation = elevation
        repeat = item.get("repeated_from_storey_id")
        if repeat:
            if repeat not in storey_raw_by_id:
                raise ArchitecturalModelError(f"{sid} repeats unknown or later storey {repeat}")
            for key in ("walls", "slabs", "spaces", "columns", "beams"):
                if item.get(key):
                    raise ArchitecturalModelError(f"Repeated storey {sid} must not duplicate its {key} geometry")
        storey_raw_by_id[sid] = item
        storeys.append({
            "storey_id": sid, "name": str(item.get("name", sid)),
            "elevation_mm": elevation, "height_mm": height,
            "repeated_from_storey_id": str(repeat) if repeat else None,
            "floor_plan_source": item.get("floor_plan_source"),
        })

    confirmation = str(building.get("storey_confirmation", "unknown"))
    if confirmation not in {"single_storey_confirmed", "multi_storey_confirmed", "unknown"}:
        raise ArchitecturalModelError("storey_confirmation must be single_storey_confirmed, multi_storey_confirmed or unknown")
    if confirmation == "single_storey_confirmed" and len(storeys) != 1:
        raise ArchitecturalModelError("single_storey_confirmed requires exactly one storey")
    if confirmation == "multi_storey_confirmed" and len(storeys) < 2:
        raise ArchitecturalModelError("multi_storey_confirmed requires at least two storeys")

    view_records, view_warnings, facades = _make_views(raw.get("views", []), storeys)
    warnings = list(view_warnings)
    import_warnings = raw.get("import_warnings", [])
    if isinstance(import_warnings, list):
        warnings.extend(str(item) for item in import_warnings)
    if confirmation == "unknown":
        warnings.append("Storey count is unconfirmed. Ask the user whether the supplied plan is the whole building or only one floor.")
    if raw.get("elevation_cross_check_enabled") is not True:
        warnings.append("Elevation cross-check is not enabled; façade openings and floor-to-floor heights have not been reconciled against elevations.")

    footprint_raw = building.get("footprint_polygon_mm")
    footprint = [_point2(p, "building.footprint_polygon_mm") for p in footprint_raw] if footprint_raw else None
    if footprint:
        _triangulate_polygon(footprint)

    elements: list[BimElement] = []
    global_element_ids: set[str] = set()
    for storey in storeys:
        sid = storey["storey_id"]
        source = storey_raw_by_id[sid]
        if storey["repeated_from_storey_id"]:
            source = storey_raw_by_id[storey["repeated_from_storey_id"]]
        base_z = storey["elevation_mm"]
        for key in ("walls", "slabs", "spaces", "columns", "beams"):
            if not isinstance(source.get(key, []), list):
                raise ArchitecturalModelError(f"{sid}.{key} must be a list")

        walls = source.get("walls", [])
        wall_ids: set[str] = set()
        for wall in walls:
            if not isinstance(wall, Mapping):
                raise ArchitecturalModelError(f"{sid} wall must be an object")
            local_id = str(wall.get("id", "")).strip()
            if not local_id or local_id in wall_ids:
                raise ArchitecturalModelError(f"{sid} wall IDs must be non-empty and unique")
            wall_ids.add(local_id)
            element_id = f"{sid}:{local_id}"
            if element_id in global_element_ids:
                raise ArchitecturalModelError(f"Duplicate BIM element ID: {element_id}")
            points = [_point2(p, f"{element_id}.points_mm") for p in wall.get("points_mm", [])]
            thickness = _number(wall.get("thickness_mm"), f"{element_id}.thickness_mm", minimum=1)
            height = _number(wall.get("height_mm", storey["height_mm"]), f"{element_id}.height_mm", minimum=1)
            wall_base = _number(wall.get("base_offset_mm", 0), f"{element_id}.base_offset_mm", minimum=0)
            wall_length = _polyline_length(points)
            openings = _parse_openings(wall.get("openings", []), element_id, wall_length, height)
            triangles = _wall_mesh(points, thickness, base_z + wall_base, height, openings)
            _add_element(
                elements, element_id=element_id, ifc_class="IfcWall",
                element_type="exterior" if wall.get("exterior") else "interior",
                storey_id=sid, name=str(wall.get("name", local_id)),
                properties={
                    "thickness_mm": thickness, "height_mm": height,
                    "base_elevation_mm": base_z + wall_base,
                    "exterior": bool(wall.get("exterior", False)),
                    "facade": wall.get("facade"),
                    "material": wall.get("material", "unspecified"),
                    "load_bearing_status": wall.get("load_bearing_status", "unknown"),
                    "source_reference": wall.get("source_reference"),
                    "source_line_basis": wall.get("source_line_basis", "centreline"),
                    "openings": [asdict(x) for x in openings],
                },
                triangles=triangles,
            )
            global_element_ids.add(element_id)
            facade_name = wall.get("facade")
            if wall.get("exterior") and facade_name in FACADE_NAMES:
                facades[facade_name]["element_ids"].append(element_id)
            elif wall.get("exterior"):
                warnings.append(f"{element_id}: exterior wall has no front/rear/left/right facade assignment.")
            for opening in openings:
                opening_element_id = f"{element_id}:{opening.opening_id}"
                if opening_element_id in global_element_ids:
                    raise ArchitecturalModelError(f"Duplicate BIM element ID: {opening_element_id}")
                _add_element(
                    elements, element_id=opening_element_id,
                    ifc_class="IfcDoor" if opening.kind == "door" else "IfcWindow",
                    element_type=opening.kind, storey_id=sid, name=opening.name,
                    properties={
                        "host_wall_id": element_id, "offset_mm": opening.offset_mm,
                        "width_mm": opening.width_mm, "height_mm": opening.height_mm,
                        "sill_mm": opening.sill_mm, "source_reference": wall.get("source_reference"),
                    },
                    triangles=_opening_mesh(points, opening, base_z + wall_base, thickness),
                )
                global_element_ids.add(opening_element_id)

        for slab in source.get("slabs", []):
            local_id = str(slab.get("id", "")).strip()
            element_id = f"{sid}:{local_id}"
            if not local_id or element_id in global_element_ids:
                raise ArchitecturalModelError(f"Invalid or duplicate slab ID on {sid}")
            polygon = [_point2(p, f"{element_id}.polygon_mm") for p in slab.get("polygon_mm", [])]
            elevation = base_z + _number(slab.get("base_offset_mm", 0), f"{element_id}.base_offset_mm")
            thickness = _number(slab.get("thickness_mm"), f"{element_id}.thickness_mm", minimum=1)
            _add_element(
                elements, element_id=element_id, ifc_class="IfcSlab",
                element_type=str(slab.get("slab_type", "floor")),
                storey_id=sid, name=str(slab.get("name", local_id)),
                properties={"base_elevation_mm": elevation, "thickness_mm": thickness, "source_reference": slab.get("source_reference")},
                triangles=_extruded_polygon(polygon, elevation, thickness),
            )
            global_element_ids.add(element_id)

        for space in source.get("spaces", []):
            local_id = str(space.get("id", "")).strip()
            element_id = f"{sid}:{local_id}"
            if not local_id or element_id in global_element_ids:
                raise ArchitecturalModelError(f"Invalid or duplicate space ID on {sid}")
            polygon = [_point2(p, f"{element_id}.polygon_mm") for p in space.get("polygon_mm", [])]
            offset = _number(space.get("base_offset_mm", 0), f"{element_id}.base_offset_mm", minimum=0)
            height = _number(space.get("height_mm", storey["height_mm"]), f"{element_id}.height_mm", minimum=1)
            area_mm2 = abs(_polygon_area(polygon))
            perimeter_mm = sum(_distance(polygon[i], polygon[(i + 1) % len(polygon)]) for i in range(len(polygon)))
            _add_element(
                elements, element_id=element_id, ifc_class="IfcSpace",
                element_type="room", storey_id=sid, name=str(space.get("name", local_id)),
                properties={
                    "room_use": space.get("room_use", "unspecified"),
                    "floor_area_m2": area_mm2 / 1_000_000,
                    "perimeter_m": perimeter_mm / 1000,
                    "volume_m3": area_mm2 * height / 1_000_000_000,
                    "base_elevation_mm": base_z + offset,
                    "height_mm": height,
                    "source_reference": space.get("source_reference"),
                },
                triangles=_extruded_polygon(polygon, base_z + offset, height),
            )
            global_element_ids.add(element_id)
        for column in source.get("columns", []):
            local_id = str(column.get("id", "")).strip()
            element_id = f"{sid}:{local_id}"
            centre = _point2(column.get("centre_mm"), f"{element_id}.centre_mm")
            width = _number(column.get("width_mm"), f"{element_id}.width_mm", minimum=1)
            depth = _number(column.get("depth_mm"), f"{element_id}.depth_mm", minimum=1)
            height = _number(column.get("height_mm", storey["height_mm"]), f"{element_id}.height_mm", minimum=1)
            offset = _number(column.get("base_offset_mm", 0), f"{element_id}.base_offset_mm", minimum=0)
            triangles = _box_triangles(
                (centre[0] - width / 2, centre[1] - depth / 2, base_z + offset),
                (1, 0, 0), (0, 1, 0), (0, 0, 1), width, depth, height,
            )
            _add_element(
                elements, element_id=element_id, ifc_class="IfcColumn",
                element_type="column", storey_id=sid, name=str(column.get("name", local_id)),
                properties={"centre_mm": centre, "width_mm": width, "depth_mm": depth, "height_mm": height, "base_elevation_mm": base_z + offset, "design_status": column.get("design_status", "unverified_input")},
                triangles=triangles,
            )
            if element_id in global_element_ids:
                raise ArchitecturalModelError(f"Duplicate BIM element ID: {element_id}")
            global_element_ids.add(element_id)

        for beam in source.get("beams", []):
            local_id = str(beam.get("id", "")).strip()
            element_id = f"{sid}:{local_id}"
            start = _point2(beam.get("start_mm"), f"{element_id}.start_mm")
            end = _point2(beam.get("end_mm"), f"{element_id}.end_mm")
            length = _distance(start, end)
            if length <= 1e-6:
                raise ArchitecturalModelError(f"Beam {element_id} has zero length")
            width = _number(beam.get("width_mm"), f"{element_id}.width_mm", minimum=1)
            depth = _number(beam.get("depth_mm"), f"{element_id}.depth_mm", minimum=1)
            bottom = base_z + _number(beam.get("bottom_elevation_offset_mm", 0), f"{element_id}.bottom_elevation_offset_mm")
            dx, dy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
            triangles = _box_triangles(
                (start[0], start[1], bottom), (dx, dy, 0), (-dy, dx, 0), (0, 0, 1),
                length, width, depth,
            )
            _add_element(
                elements, element_id=element_id, ifc_class="IfcBeam",
                element_type="beam", storey_id=sid, name=str(beam.get("name", local_id)),
                properties={"start_mm": start, "end_mm": end, "width_mm": width, "depth_mm": depth, "bottom_elevation_mm": bottom, "design_status": beam.get("design_status", "unverified_input")},
                triangles=triangles,
            )
            if element_id in global_element_ids:
                raise ArchitecturalModelError(f"Duplicate BIM element ID: {element_id}")
            global_element_ids.add(element_id)

    for roof in raw.get("roof_panels", []):
        panel_id = str(roof.get("id", "")).strip()
        storey_id = str(roof.get("storey_id", "roof"))
        element_id = f"roof:{panel_id}"
        vertices = [_point3(p, f"{element_id}.vertices_mm") for p in roof.get("vertices_mm", [])]
        if len(vertices) != 4:
            warnings.append(f"{element_id}: only quadrilateral roof panels are supported in this version.")
            continue
        thickness = _number(roof.get("thickness_mm"), f"{element_id}.thickness_mm", minimum=1)
        a, b, c = vertices[:3]
        ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        ac = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        normal = (
            ab[1] * ac[2] - ab[2] * ac[1],
            ab[2] * ac[0] - ab[0] * ac[2],
            ab[0] * ac[1] - ab[1] * ac[0],
        )
        magnitude = math.sqrt(sum(x*x for x in normal))
        if magnitude <= 1e-8:
            raise ArchitecturalModelError(f"{element_id} has degenerate roof plane")
        normal = tuple(x / magnitude for x in normal)
        bottom = [tuple(v[i] - normal[i] * thickness for i in range(3)) for v in vertices]
        triangles = [
            (vertices[0], vertices[1], vertices[2]), (vertices[0], vertices[2], vertices[3]),
            (bottom[0], bottom[2], bottom[1]), (bottom[0], bottom[3], bottom[2]),
        ]
        for i in range(4):
            j = (i + 1) % 4
            triangles.extend([(vertices[i], bottom[i], bottom[j]), (vertices[i], bottom[j], vertices[j])])
        _add_element(
            elements, element_id=element_id, ifc_class="IfcRoof",
            element_type=str(roof.get("roof_type", "roof_panel")),
            storey_id=storey_id, name=str(roof.get("name", panel_id)),
            properties={"thickness_mm": thickness, "vertices_mm": vertices, "source_reference": roof.get("source_reference")},
            triangles=triangles,
        )

    elevation_checks: list[dict[str, Any]] = []
    if raw.get("elevation_cross_check_enabled") is True:
        elevation_checks = _check_elevation_consistency(view_records, facades, elements, storeys)
        for check in elevation_checks:
            if check["status"] != "matched":
                warnings.append(f"{check['view_id']}: elevation-to-plan cross-check incomplete or inconsistent: {check}")
        if not elevation_checks:
            warnings.append("Elevation cross-check enabled but no cardinal elevation views were supplied.")
    else:
        warnings.append("Elevation-to-plan comparison was not run; facade openings and storey heights remain unverified.")

    grid = raw.get("structural_grid")
    candidates = _structural_grid_candidates(grid, storeys, footprint)
    if grid:
        warnings.append("Structural grid intersections and spans are preliminary axes only; member sizing, analysis and reinforcement design have not been performed.")

    if not elements:
        raise ArchitecturalModelError("No 3D elements were generated from the supplied architectural geometry")
    complete_facades = all(facades[x]["view_ids"] for x in FACADE_NAMES)
    if not complete_facades:
        warnings.append("A four-sided façade set is incomplete; do not report the architectural envelope as fully reviewed.")
    status = "model_generated"
    if confirmation == "unknown":
        status = "storey_confirmation_required"
    elif (any(facades[x]["coverage"] != "evidence_linked" for x in FACADE_NAMES)
          or any(facades[x]["cross_check_status"] != "matched" for x in FACADE_NAMES)):
        status = "model_generated_with_view_review_required"

    return ArchitecturalBimModel(
        project_id=project_id, project_name=project_name, schema_version=SCHEMA_VERSION,
        status=status, storeys=tuple(storeys), views=tuple(view_records),
        facades=facades, elements=tuple(elements),
        structural_candidates=tuple(candidates), elevation_checks=tuple(elevation_checks),
        warnings=tuple(dict.fromkeys(warnings)),
        source_register=tuple(raw.get("source_register", [])),
    )


def _glb_materials() -> tuple[list[dict[str, Any]], dict[str, int]]:
    specs = [
        ("wall", [0.78, 0.78, 0.74, 1.0]),
        ("slab", [0.62, 0.65, 0.68, 1.0]),
        ("door", [0.36, 0.20, 0.10, 1.0]),
        ("window", [0.30, 0.68, 0.82, 0.55]),
        ("column", [0.68, 0.68, 0.72, 1.0]),
        ("beam", [0.56, 0.58, 0.62, 1.0]),
        ("roof", [0.48, 0.22, 0.16, 1.0]),
        ("space", [0.20, 0.58, 0.78, 0.16]),
        ("other", [0.75, 0.75, 0.75, 1.0]),
    ]
    materials, lookup = [], {}
    for name, colour in specs:
        alpha = colour[3]
        materials.append({
            "name": name,
            "pbrMetallicRoughness": {
                "baseColorFactor": colour,
                "metallicFactor": 0.0,
                "roughnessFactor": 0.82,
            },
            "alphaMode": "BLEND" if alpha < 1 else "OPAQUE",
            "doubleSided": True,
        })
        lookup[name] = len(materials) - 1
    return materials, lookup


def export_glb(model: ArchitecturalBimModel, path: str | Path) -> Path:
    """Write a standards-compliant glTF 2.0 binary scene with semantic extras."""
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    materials, material_ids = _glb_materials()
    binary = bytearray()
    buffer_views: list[dict[str, Any]] = []
    accessors: list[dict[str, Any]] = []
    meshes: list[dict[str, Any]] = []
    nodes: list[dict[str, Any]] = []

    def append_floats(values: Sequence[float], target: int) -> tuple[int, int]:
        while len(binary) % 4:
            binary.append(0)
        offset = len(binary)
        encoded = struct.pack("<" + "f" * len(values), *values)
        binary.extend(encoded)
        view_index = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(encoded), "target": target})
        return view_index, len(values) // 3

    for element in model.elements:
        positions: list[float] = []
        normals: list[float] = []
        min_values = [float("inf")] * 3
        max_values = [float("-inf")] * 3
        for triangle in element.triangles_mm:
            a, b, c = triangle
            ab = tuple(b[i] - a[i] for i in range(3))
            ac = tuple(c[i] - a[i] for i in range(3))
            normal = (
                ab[1] * ac[2] - ab[2] * ac[1],
                ab[2] * ac[0] - ab[0] * ac[2],
                ab[0] * ac[1] - ab[1] * ac[0],
            )
            norm = math.sqrt(sum(x*x for x in normal))
            if norm <= 1e-12:
                continue
            normal = tuple(x / norm for x in normal)
            for point in triangle:
                converted = tuple(value * 0.001 for value in point)
                positions.extend(converted)
                normals.extend(normal)
                for axis in range(3):
                    min_values[axis] = min(min_values[axis], converted[axis])
                    max_values[axis] = max(max_values[axis], converted[axis])
        if not positions:
            continue
        pos_view, count = append_floats(positions, 34962)
        norm_view, _ = append_floats(normals, 34962)
        pos_accessor = len(accessors)
        accessors.append({
            "bufferView": pos_view, "byteOffset": 0, "componentType": 5126,
            "count": count, "type": "VEC3", "min": min_values, "max": max_values,
        })
        norm_accessor = len(accessors)
        accessors.append({
            "bufferView": norm_view, "byteOffset": 0, "componentType": 5126,
            "count": count, "type": "VEC3",
        })
        key = element.element_type if element.element_type in material_ids else "other"
        if element.ifc_class == "IfcWall":
            key = "wall"
        elif element.ifc_class == "IfcSlab":
            key = "slab"
        elif element.ifc_class == "IfcDoor":
            key = "door"
        elif element.ifc_class == "IfcWindow":
            key = "window"
        elif element.ifc_class == "IfcColumn":
            key = "column"
        elif element.ifc_class == "IfcBeam":
            key = "beam"
        elif element.ifc_class == "IfcRoof":
            key = "roof"
        elif element.ifc_class == "IfcSpace":
            key = "space"
        mesh_index = len(meshes)
        meshes.append({
            "name": element.name,
            "primitives": [{
                "attributes": {"POSITION": pos_accessor, "NORMAL": norm_accessor},
                "material": material_ids[key],
                "mode": 4,
            }],
        })
        nodes.append({
            "name": element.element_id,
            "mesh": mesh_index,
            "extras": {
                "element_id": element.element_id,
                "ifc_class": element.ifc_class,
                "element_type": element.element_type,
                "storey_id": element.storey_id,
                "properties": element.properties,
            },
        })

    gltf = {
        "asset": {"version": "2.0", "generator": "ASTER Architectural BIM Core"},
        "scene": 0,
        "scenes": [{"nodes": list(range(len(nodes)))}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": buffer_views,
        "accessors": accessors,
    }
    json_chunk = json.dumps(gltf, separators=(",", ":"), allow_nan=False).encode("utf-8")
    json_chunk += b" " * ((4 - len(json_chunk) % 4) % 4)
    binary.extend(b"\x00" * ((4 - len(binary) % 4) % 4))
    total_length = 12 + 8 + len(json_chunk) + (8 + len(binary) if binary else 0)
    with output.open("wb") as stream:
        stream.write(struct.pack("<4sII", b"glTF", 2, total_length))
        stream.write(struct.pack("<I4s", len(json_chunk), b"JSON"))
        stream.write(json_chunk)
        if binary:
            stream.write(struct.pack("<I4s", len(binary), b"BIN\x00"))
            stream.write(binary)
    return output


def build_architectural_model_file(
    input_path: str | Path,
    *,
    output_json: str | Path,
    output_glb: str | Path,
) -> ArchitecturalBimModel:
    raw = load_architectural_project(input_path)
    model = build_architectural_bim(raw)
    json_path = Path(output_json)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(model.to_dict(), indent=2, allow_nan=False) + "\n", encoding="utf-8")
    export_glb(model, output_glb)
    return model
