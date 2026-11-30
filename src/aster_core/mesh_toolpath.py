"""4D simulation plan compiler for sliced triangle meshes.

This emits a time-stamped preview schedule. It deliberately does not emit
machine code, compensate nozzle offsets, plan travel moves or certify printability.
"""
from __future__ import annotations

from dataclasses import dataclass

from .mesh_slicer import MeshSlice, TriangleMesh, slice_mesh
from .infill import generate_scanline_infill
from .models import PrinterProfile


@dataclass(frozen=True)
class MeshDepositionMove:
    layer_index: int
    z_mm: float
    path_index: int
    path_kind: str
    points_xy_mm: tuple[tuple[float, float], ...]
    start_time_seconds: float
    end_time_seconds: float
    path_length_mm: float
    estimated_material_m3: float


@dataclass(frozen=True)
class MeshPrintPlan:
    job_id: str
    printer_profile_id: str
    status: str
    layer_count: int
    moves: tuple[MeshDepositionMove, ...]
    estimated_material_m3: float
    idealised_deposition_time_seconds: float
    slice_results: tuple[MeshSlice, ...]
    issues: tuple[dict[str, str], ...]
    simulation_only: bool = True


def _path_length(points: tuple[tuple[float, float], ...]) -> float:
    from math import hypot
    return sum(
        hypot(points[index + 1][0] - points[index][0],
              points[index + 1][1] - points[index][1])
        for index in range(len(points) - 1)
    )


def _verified_number(capability: object) -> float | None:
    if getattr(capability, "is_verified", False):
        value = getattr(capability, "value", None)
        if isinstance(value, (int, float)):
            return float(value)
    return None


def plan_mesh_for_simulation(
    *,
    job_id: str,
    mesh: TriangleMesh,
    printer: PrinterProfile,
    layer_height_mm: float,
    bead_width_mm: float,
    deposition_speed_mm_s: float,
    first_layer_height_mm: float | None = None,
    infill_spacing_mm: float | None = None,
    infill_angle_degrees: float = 0.0,
) -> MeshPrintPlan:
    if not job_id.strip():
        raise ValueError("job_id must not be empty")
    if layer_height_mm <= 0 or bead_width_mm <= 0 or deposition_speed_mm_s <= 0:
        raise ValueError("Layer height, bead width and deposition speed must be positive")
    if infill_spacing_mm is not None and infill_spacing_mm <= 0:
        raise ValueError("Infill spacing must be positive when enabled")

    issues: list[dict[str, str]] = []
    blockers = False
    lower, upper = mesh.bounds
    extents = {
        "X": upper[0] - lower[0],
        "Y": upper[1] - lower[1],
        "Z": upper[2] - lower[2],
    }
    for axis, extent, capability in (
        ("X", extents["X"], printer.envelope_x_mm),
        ("Y", extents["Y"], printer.envelope_y_mm),
        ("Z", extents["Z"], printer.envelope_z_mm),
    ):
        limit = _verified_number(capability)
        if limit is None:
            issues.append({
                "severity": "warning", "code": f"{axis.lower()}_envelope_unknown",
                "message": f"Verified {axis}-axis envelope is not available for this printer profile."
            })
        elif extent > limit:
            blockers = True
            issues.append({
                "severity": "blocking", "code": f"{axis.lower()}_envelope_exceeded",
                "message": f"Model {axis}-extent {extent:g} mm exceeds verified limit {limit:g} mm."
            })

    max_layer = _verified_number(printer.max_layer_height_mm)
    if max_layer is None:
        issues.append({"severity": "warning", "code": "max_layer_height_unknown",
                       "message": "Maximum layer height is not verified for this printer."})
    elif layer_height_mm > max_layer:
        blockers = True
        issues.append({"severity": "blocking", "code": "layer_height_exceeded",
                       "message": "Requested layer height exceeds the verified printer limit."})

    max_bead = _verified_number(printer.max_bead_width_mm)
    if max_bead is None:
        issues.append({"severity": "warning", "code": "max_bead_width_unknown",
                       "message": "Maximum bead width is not verified for this printer."})
    elif bead_width_mm > max_bead:
        blockers = True
        issues.append({"severity": "blocking", "code": "bead_width_exceeded",
                       "message": "Requested bead width exceeds the verified printer limit."})

    max_speed = _verified_number(printer.max_deposition_speed_mm_s)
    if max_speed is None:
        issues.append({"severity": "warning", "code": "max_deposition_speed_unknown",
                       "message": "Maximum deposition speed is not verified for this printer."})
    elif deposition_speed_mm_s > max_speed:
        blockers = True
        issues.append({"severity": "blocking", "code": "deposition_speed_exceeded",
                       "message": "Requested deposition speed exceeds the verified printer limit."})

    slices = slice_mesh(
        mesh, layer_height_mm, first_layer_height_mm=first_layer_height_mm
    )
    if any(item.open_paths for item in slices):
        issues.append({
            "severity": "warning", "code": "open_slice_paths",
            "message": "Some mesh sections are open. Check mesh topology and decide whether open-wall toolpaths are intentional."
        })
    if any(not item.closed_contours and not item.open_paths for item in slices):
        issues.append({
            "severity": "warning", "code": "empty_slice_layers",
            "message": "One or more requested planes produced no section contours."
        })
    if infill_spacing_mm is None:
        issues.append({
            "severity": "warning", "code": "perimeter_only_no_infill",
            "message": "This preview follows section contours only. Supply an infill spacing to generate geometric scanline infill; structural reinforcement and shell design are separate."
        })
    else:
        issues.append({
            "severity": "warning", "code": "infill_not_engineered",
            "message": "Scanline infill is geometric only. It is not a structural lattice design, shell strategy or validated concrete-printing infill pattern."
        })
    issues.append({
        "severity": "warning", "code": "nozzle_offset_not_applied",
        "message": "Paths follow raw mesh section contours; nozzle-centreline offset, bead overlap and corner compensation are not applied."
    })
    issues.append({
        "severity": "warning", "code": "no_travel_kinematics",
        "message": "Travel moves, acceleration, machine kinematics, collision checks and pump response are not included."
    })

    moves: list[MeshDepositionMove] = []
    elapsed = 0.0
    total_material = 0.0
    previous_z = lower[2]
    for layer in slices:
        actual_layer_height = layer.z_mm - previous_z
        if actual_layer_height <= 0:
            actual_layer_height = layer_height_mm
        path_index = 0
        paths = [
            ("closed_contour", path) for path in layer.closed_contours
        ] + [
            ("open_path", path) for path in layer.open_paths
        ]
        if infill_spacing_mm is not None and layer.closed_contours:
            infill_paths = generate_scanline_infill(
                layer.closed_contours,
                spacing_mm=infill_spacing_mm,
                angle_degrees=infill_angle_degrees if layer.layer_index % 2 == 0
                else infill_angle_degrees + 90.0,
            )
            paths.extend(("infill", path) for path in infill_paths)
        for path_kind, path in paths:
            length = _path_length(path)
            duration = length / deposition_speed_mm_s
            volume_m3 = length * bead_width_mm * actual_layer_height / 1_000_000_000
            moves.append(MeshDepositionMove(
                layer_index=layer.layer_index,
                z_mm=layer.z_mm,
                path_index=path_index,
                path_kind=path_kind,
                points_xy_mm=path,
                start_time_seconds=elapsed,
                end_time_seconds=elapsed + duration,
                path_length_mm=length,
                estimated_material_m3=volume_m3,
            ))
            elapsed += duration
            total_material += volume_m3
            path_index += 1
        previous_z = layer.z_mm

    status = "blocked" if blockers else ("needs_review" if issues else "simulation_candidate")
    return MeshPrintPlan(
        job_id=job_id,
        printer_profile_id=printer.profile_id,
        status=status,
        layer_count=len(slices),
        moves=tuple(moves),
        estimated_material_m3=total_material,
        idealised_deposition_time_seconds=elapsed,
        slice_results=slices,
        issues=tuple(issues),
    )
