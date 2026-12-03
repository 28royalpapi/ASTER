"""Scalable structural topology and preliminary gravity-load accounting.

This module generates explicit column/beam/slab inventories for multi-storey
buildings. It is a model-assembly and characteristic-load take-down tool, not a
3D finite-element solver, member design code checker, reinforcement designer or
construction approval system.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping


class MultiStoreyStructuralError(ValueError):
    """Raised when a multi-storey structural input is incomplete or inconsistent."""


def _number(value: Any, field: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise MultiStoreyStructuralError(f"{field} must be numeric") from exc
    if not math.isfinite(result):
        raise MultiStoreyStructuralError(f"{field} must be finite")
    return result


def _positive(value: Any, field: str) -> float:
    result = _number(value, field)
    if result <= 0:
        raise MultiStoreyStructuralError(f"{field} must be positive")
    return result


def _nonnegative(value: Any, field: str) -> float:
    result = _number(value, field)
    if result < 0:
        raise MultiStoreyStructuralError(f"{field} must be non-negative")
    return result


def _source(value: Mapping[str, Any], field: str) -> tuple[str, str]:
    status = str(value.get("property_status", "")).strip()
    source = str(value.get("source_reference", "")).strip()
    if status not in {"verified", "assumed", "illustrative"}:
        raise MultiStoreyStructuralError(
            f"{field}.property_status must be verified, assumed or illustrative"
        )
    if not source:
        raise MultiStoreyStructuralError(f"{field}.source_reference is required")
    return status, source


def _section_area(section: Mapping[str, Any], field: str, *, column: bool) -> tuple[float, dict[str, Any]]:
    if not isinstance(section, Mapping):
        raise MultiStoreyStructuralError(f"{field} must be an object")
    status, source = _source(section, field)
    shape = str(section.get("shape", "")).strip().lower()
    section_id = str(section.get("section_id", "")).strip()
    if not section_id:
        raise MultiStoreyStructuralError(f"{field}.section_id is required")
    if shape in {"square", "rectangular"}:
        width = _positive(section.get("width_mm"), f"{field}.width_mm")
        depth = width if shape == "square" else _positive(section.get("depth_mm"), f"{field}.depth_mm")
        area = width * depth
        dimensions = {"width_mm": width, "depth_mm": depth}
    elif shape == "circular" and column:
        diameter = _positive(section.get("diameter_mm"), f"{field}.diameter_mm")
        area = math.pi * diameter * diameter / 4.0
        dimensions = {"diameter_mm": diameter}
    else:
        allowed = "square, rectangular or circular" if column else "square or rectangular"
        raise MultiStoreyStructuralError(f"{field}.shape must be {allowed}")
    density = _positive(section.get("concrete_density_kn_m3"), f"{field}.concrete_density_kn_m3")
    return area, {
        "section_id": section_id,
        "shape": shape,
        **dimensions,
        "area_mm2": area,
        "concrete_density_kn_m3": density,
        "property_status": status,
        "source_reference": source,
    }


def _storey_records(project: Mapping[str, Any], max_storeys: int) -> list[dict[str, Any]]:
    if project.get("schema_version") != "1.0.0" or project.get("units") != "mm":
        raise MultiStoreyStructuralError("architectural project must use schema 1.0.0 and millimetres")
    building = project.get("building")
    if not isinstance(building, Mapping):
        raise MultiStoreyStructuralError("architectural project.building is required")
    if building.get("storey_confirmation") not in {"single_storey_confirmed", "multi_storey_confirmed"}:
        raise MultiStoreyStructuralError("storey count must be explicitly confirmed")
    raw = building.get("storeys")
    if not isinstance(raw, list) or not raw:
        raise MultiStoreyStructuralError("building.storeys must contain at least one confirmed storey")
    if len(raw) > max_storeys:
        raise MultiStoreyStructuralError(
            f"project has {len(raw)} storeys; configured ASTER limit is {max_storeys}"
        )
    records = []
    seen = set()
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise MultiStoreyStructuralError("each storey must be an object")
        storey_id = str(item.get("storey_id", "")).strip()
        if not storey_id or storey_id in seen:
            raise MultiStoreyStructuralError("storey_id values must be non-empty and unique")
        seen.add(storey_id)
        bottom = _number(item.get("elevation_mm"), f"{storey_id}.elevation_mm")
        height = _positive(item.get("height_mm"), f"{storey_id}.height_mm")
        records.append({
            "storey_index": index,
            "storey_id": storey_id,
            "bottom_elevation_mm": bottom,
            "top_elevation_mm": bottom + height,
            "height_mm": height,
        })
    for previous, current in zip(records, records[1:]):
        if current["bottom_elevation_mm"] <= previous["bottom_elevation_mm"]:
            raise MultiStoreyStructuralError("storeys must be ordered from lowest to highest")
        gap = current["bottom_elevation_mm"] - previous["top_elevation_mm"]
        if abs(gap) > 1.0:
            raise MultiStoreyStructuralError(
                f"vertical discontinuity between {previous['storey_id']} and {current['storey_id']} "
                f"({gap:.3f} mm); resolve transfer/mezzanine geometry explicitly before generation"
            )
    return records


def _grid(project: Mapping[str, Any]) -> tuple[list[float], list[float]]:
    raw = project.get("structural_grid")
    if not isinstance(raw, Mapping):
        raise MultiStoreyStructuralError("architectural project.structural_grid is required")
    values = []
    for key in ("x_axes_mm", "y_axes_mm"):
        axis = raw.get(key)
        if not isinstance(axis, list) or len(axis) < 2:
            raise MultiStoreyStructuralError(f"structural_grid.{key} must contain at least two coordinates")
        parsed = [_number(item, f"structural_grid.{key}") for item in axis]
        if any(right <= left for left, right in zip(parsed, parsed[1:])):
            raise MultiStoreyStructuralError(f"structural_grid.{key} must be strictly increasing and unique")
        values.append(parsed)
    return values[0], values[1]


def _per_storey_map(raw: Any, storeys: list[dict[str, Any]], field: str) -> dict[str, Mapping[str, Any]]:
    if not isinstance(raw, list):
        raise MultiStoreyStructuralError(f"{field} must be an array with one entry per storey")
    result = {}
    for item in raw:
        if not isinstance(item, Mapping):
            raise MultiStoreyStructuralError(f"each {field} entry must be an object")
        sid = str(item.get("storey_id", "")).strip()
        if not sid or sid in result:
            raise MultiStoreyStructuralError(f"{field} storey_id values must be non-empty and unique")
        result[sid] = item
    expected = {item["storey_id"] for item in storeys}
    if set(result) != expected:
        missing = sorted(expected - set(result))
        extra = sorted(set(result) - expected)
        raise MultiStoreyStructuralError(
            f"{field} must match the confirmed storeys exactly (missing={missing}, extra={extra})"
        )
    return result


def _column_section_for(
    storey_record: Mapping[str, Any],
    ix: int,
    iy: int,
    *,
    sid: str,
) -> tuple[float, dict[str, Any]]:
    default = storey_record.get("default_section")
    area, section = _section_area(default, f"column_sections_by_storey[{sid}].default_section", column=True)
    overrides = storey_record.get("overrides", [])
    if not isinstance(overrides, list):
        raise MultiStoreyStructuralError(f"column section overrides for {sid} must be an array")
    found = None
    positions = set()
    for override in overrides:
        if not isinstance(override, Mapping):
            raise MultiStoreyStructuralError(f"column override for {sid} must be an object")
        key = (override.get("x_grid_index"), override.get("y_grid_index"))
        if any(not isinstance(value, int) or isinstance(value, bool) for value in key):
            raise MultiStoreyStructuralError("column override requires integer x_grid_index and y_grid_index")
        if key in positions:
            raise MultiStoreyStructuralError(f"duplicate column override at {key} on {sid}")
        positions.add(key)
        if key == (ix, iy):
            found = override.get("section")
    if found is not None:
        return _section_area(found, f"column_sections_by_storey[{sid}].override[{ix},{iy}]", column=True)
    return area, section


def _beam_section_for(record: Mapping[str, Any], sid: str) -> tuple[float, dict[str, Any]]:
    return _section_area(record.get("section"), f"beam_sections_by_storey[{sid}].section", column=False)


def _slab_load_for(record: Mapping[str, Any], sid: str) -> dict[str, Any]:
    status, source = _source(record, f"slab_loads_by_storey[{sid}]")
    thickness = _positive(record.get("thickness_mm"), f"slab_loads_by_storey[{sid}].thickness_mm")
    density = _positive(record.get("concrete_density_kn_m3"), f"slab_loads_by_storey[{sid}].concrete_density_kn_m3")
    permanent = {
        key: _nonnegative(record.get(key, 0.0), f"slab_loads_by_storey[{sid}].{key}")
        for key in (
            "finishes_kn_m2",
            "ceiling_services_kn_m2",
            "partitions_kn_m2",
            "other_permanent_kn_m2",
        )
    }
    imposed = _nonnegative(record.get("imposed_kn_m2"), f"slab_loads_by_storey[{sid}].imposed_kn_m2")
    slab_self_weight = thickness / 1000.0 * density
    return {
        "thickness_mm": thickness,
        "concrete_density_kn_m3": density,
        "slab_self_weight_kn_m2": slab_self_weight,
        **permanent,
        "characteristic_Gk_kn_m2": slab_self_weight + sum(permanent.values()),
        "characteristic_Qk_kn_m2": imposed,
        "property_status": status,
        "source_reference": source,
    }


def build_multi_storey_structural_model(
    architectural_project: Mapping[str, Any],
    structural_specification: Mapping[str, Any],
    *,
    max_storeys: int = 80,
    max_generated_members: int = 100_000,
) -> dict[str, Any]:
    """Generate a regular-grid column/beam/slab model and Gk/Qk gravity inventory.

    Floor panel loads are divided equally to their four corner grid columns.
    Beam and column self-weight is added using explicit section geometry and
    material density. This is a transparent preliminary tributary-load ledger,
    not a substitute for slab/beam analysis or a coupled 3D frame solution.
    """
    if not 1 <= max_storeys <= 120:
        raise MultiStoreyStructuralError("max_storeys must be between 1 and 120")
    if max_generated_members < 1:
        raise MultiStoreyStructuralError("max_generated_members must be positive")
    if structural_specification.get("schema_version") != "1.0.0":
        raise MultiStoreyStructuralError("structural specification schema_version must be 1.0.0")
    project_id = str(architectural_project.get("project_id", "")).strip()
    if not project_id:
        raise MultiStoreyStructuralError("architectural project_id is required")

    storeys = _storey_records(architectural_project, max_storeys)
    x_axes, y_axes = _grid(architectural_project)
    column_inputs = _per_storey_map(
        structural_specification.get("column_sections_by_storey"), storeys, "column_sections_by_storey"
    )
    slab_inputs = _per_storey_map(
        structural_specification.get("slab_loads_by_storey"), storeys, "slab_loads_by_storey"
    )
    system_type = str(structural_specification.get("floor_system", "")).strip()
    if system_type not in {"beam_slab", "flat_slab"}:
        raise MultiStoreyStructuralError("floor_system must be beam_slab or flat_slab")
    beam_inputs = {}
    if system_type == "beam_slab":
        beam_inputs = _per_storey_map(
            structural_specification.get("beam_sections_by_storey"), storeys, "beam_sections_by_storey"
        )

    excluded_raw = structural_specification.get("excluded_slab_panels", [])
    if not isinstance(excluded_raw, list):
        raise MultiStoreyStructuralError("excluded_slab_panels must be an array")
    excluded_panels = {}
    for item in excluded_raw:
        if not isinstance(item, Mapping):
            raise MultiStoreyStructuralError("each excluded slab panel must be an object")
        ix, iy = item.get("x_bay_index"), item.get("y_bay_index")
        reason = str(item.get("reason", "")).strip()
        if (not isinstance(ix, int) or isinstance(ix, bool) or
                not isinstance(iy, int) or isinstance(iy, bool) or not reason):
            raise MultiStoreyStructuralError("excluded slab panel requires integer bay indices and a reason")
        if not 0 <= ix < len(x_axes) - 1 or not 0 <= iy < len(y_axes) - 1:
            raise MultiStoreyStructuralError(f"excluded slab panel {(ix, iy)} is outside the structural grid")
        key = (ix, iy)
        if key in excluded_panels:
            raise MultiStoreyStructuralError(f"duplicate excluded slab panel {key}")
        excluded_panels[key] = reason

    columns = []
    beams = []
    slabs = []
    column_loads: dict[tuple[int, int, int], dict[str, float]] = {}
    column_members: dict[tuple[int, int, int], dict[str, Any]] = {}
    expected_column_count = len(storeys) * len(x_axes) * len(y_axes)
    panel_count = len(storeys) * ((len(x_axes) - 1) * (len(y_axes) - 1) - len(excluded_panels))
    beam_count = 0 if system_type == "flat_slab" else (
        len(storeys) * (
            len(y_axes) * (len(x_axes) - 1) + len(x_axes) * (len(y_axes) - 1)
        )
    )
    if expected_column_count + panel_count + beam_count > max_generated_members:
        raise MultiStoreyStructuralError(
            "generated structural inventory exceeds max_generated_members; simplify the grid or raise the explicit limit"
        )

    slab_loads_by_floor = {}
    beam_self_weight_total = 0.0
    column_self_weight_total = 0.0
    for story in storeys:
        si = story["storey_index"]
        sid = story["storey_id"]
        column_loads_for_story = {
            (ix, iy): {"Gk_kn": 0.0, "Qk_kn": 0.0}
            for ix in range(len(x_axes)) for iy in range(len(y_axes))
        }
        slab_load = _slab_load_for(slab_inputs[sid], sid)
        slab_loads_by_floor[sid] = slab_load

        # Slab panel load: characteristic permanent and imposed loads are
        # separately retained, and each panel is apportioned to four corners.
        for ix in range(len(x_axes) - 1):
            width_m = (x_axes[ix + 1] - x_axes[ix]) / 1000.0
            for iy in range(len(y_axes) - 1):
                key = (ix, iy)
                if key in excluded_panels:
                    continue
                depth_m = (y_axes[iy + 1] - y_axes[iy]) / 1000.0
                area_m2 = width_m * depth_m
                gk = slab_load["characteristic_Gk_kn_m2"] * area_m2
                qk = slab_load["characteristic_Qk_kn_m2"] * area_m2
                panel_id = f"SLAB-{sid}-X{ix:02d}-Y{iy:02d}"
                corners = [
                    (ix, iy), (ix + 1, iy), (ix, iy + 1), (ix + 1, iy + 1)
                ]
                slabs.append({
                    "panel_id": panel_id,
                    "storey_id": sid,
                    "bottom_elevation_mm": story["top_elevation_mm"] - slab_load["thickness_mm"],
                    "top_elevation_mm": story["top_elevation_mm"],
                    "x_bay_index": ix,
                    "y_bay_index": iy,
                    "corner_grid_indices": [
                        {"x_grid_index": cx, "y_grid_index": cy} for cx, cy in corners
                    ],
                    "width_m": width_m,
                    "depth_m": depth_m,
                    "area_m2": area_m2,
                    "loads_kn_m2": {
                        "characteristic_Gk": slab_load["characteristic_Gk_kn_m2"],
                        "characteristic_Qk": slab_load["characteristic_Qk_kn_m2"],
                    },
                    "total_panel_load_kn": {
                        "Gk": gk,
                        "Qk": qk,
                    },
                    "load_distribution": "equal_quarter_to_four_corner_grid_columns",
                    "reinforcement_design_status": "not_calculated",
                    "source_reference": slab_load["source_reference"],
                })
                for corner in corners:
                    target = column_loads_for_story[corner]
                    target["Gk_kn"] += gk / 4.0
                    target["Qk_kn"] += qk / 4.0

        # Every grid intersection receives a column segment on every storey.
        for ix, x in enumerate(x_axes):
            for iy, y in enumerate(y_axes):
                area_mm2, section = _column_section_for(column_inputs[sid], ix, iy, sid=sid)
                density = section["concrete_density_kn_m3"]
                height_m = story["height_mm"] / 1000.0
                self_weight = area_mm2 / 1_000_000.0 * height_m * density
                member_id = f"COL-{sid}-X{ix:02d}-Y{iy:02d}"
                member = {
                    "member_id": member_id,
                    "storey_id": sid,
                    "grid_x_index": ix,
                    "grid_y_index": iy,
                    "x_mm": x,
                    "y_mm": y,
                    "bottom_elevation_mm": story["bottom_elevation_mm"],
                    "top_elevation_mm": story["top_elevation_mm"],
                    "height_mm": story["height_mm"],
                    "section": section,
                    "self_weight_Gk_kn": self_weight,
                    "longitudinal_reinforcement_status": "not_calculated",
                    "transverse_reinforcement_status": "not_calculated",
                    "resistance_check_status": "not_calculated",
                }
                columns.append(member)
                column_members[(si, ix, iy)] = member
                column_loads_for_story[(ix, iy)]["Gk_kn"] += self_weight
                column_self_weight_total += self_weight

        # Beam lines are generated in both plan directions for beam-and-slab
        # floors. Each beam's own dead weight is transferred half to each end
        # column solely for this preliminary vertical load ledger.
        if system_type == "beam_slab":
            beam_area, beam_section = _beam_section_for(beam_inputs[sid], sid)
            density = beam_section["concrete_density_kn_m3"]
            for iy, y in enumerate(y_axes):
                for ix in range(len(x_axes) - 1):
                    length_m = (x_axes[ix + 1] - x_axes[ix]) / 1000.0
                    line_weight = beam_area / 1_000_000.0 * density
                    weight = line_weight * length_m
                    member_id = f"BEAM-X-{sid}-Y{iy:02d}-BAY{ix:02d}"
                    beams.append({
                        "member_id": member_id,
                        "storey_id": sid,
                        "axis": "x",
                        "start_grid": {"x_grid_index": ix, "y_grid_index": iy},
                        "end_grid": {"x_grid_index": ix + 1, "y_grid_index": iy},
                        "start_mm": [x_axes[ix], y],
                        "end_mm": [x_axes[ix + 1], y],
                        "length_m": length_m,
                        "section": beam_section,
                        "self_weight_Gk_kn": weight,
                        "resistance_check_status": "not_calculated",
                        "reinforcement_detailing_status": "not_calculated",
                    })
                    column_loads_for_story[(ix, iy)]["Gk_kn"] += weight / 2.0
                    column_loads_for_story[(ix + 1, iy)]["Gk_kn"] += weight / 2.0
                    beam_self_weight_total += weight
            for ix, x in enumerate(x_axes):
                for iy in range(len(y_axes) - 1):
                    length_m = (y_axes[iy + 1] - y_axes[iy]) / 1000.0
                    line_weight = beam_area / 1_000_000.0 * density
                    weight = line_weight * length_m
                    member_id = f"BEAM-Y-{sid}-X{ix:02d}-BAY{iy:02d}"
                    beams.append({
                        "member_id": member_id,
                        "storey_id": sid,
                        "axis": "y",
                        "start_grid": {"x_grid_index": ix, "y_grid_index": iy},
                        "end_grid": {"x_grid_index": ix, "y_grid_index": iy + 1},
                        "start_mm": [x, y_axes[iy]],
                        "end_mm": [x, y_axes[iy + 1]],
                        "length_m": length_m,
                        "section": beam_section,
                        "self_weight_Gk_kn": weight,
                        "resistance_check_status": "not_calculated",
                        "reinforcement_detailing_status": "not_calculated",
                    })
                    column_loads_for_story[(ix, iy)]["Gk_kn"] += weight / 2.0
                    column_loads_for_story[(ix, iy + 1)]["Gk_kn"] += weight / 2.0
                    beam_self_weight_total += weight

        for (ix, iy), loads in column_loads_for_story.items():
            column_loads[(si, ix, iy)] = loads

    # Optional explicitly supplied nodal gravity actions. No loads are invented.
    additional_raw = structural_specification.get("additional_column_loads", [])
    if not isinstance(additional_raw, list):
        raise MultiStoreyStructuralError("additional_column_loads must be an array")
    additional_load_total = {"Gk_kn": 0.0, "Qk_kn": 0.0}
    for item in additional_raw:
        if not isinstance(item, Mapping):
            raise MultiStoreyStructuralError("each additional column load must be an object")
        sid = str(item.get("storey_id", "")).strip()
        matches = [s for s in storeys if s["storey_id"] == sid]
        ix, iy = item.get("x_grid_index"), item.get("y_grid_index")
        if not matches or not isinstance(ix, int) or isinstance(ix, bool) or not isinstance(iy, int) or isinstance(iy, bool):
            raise MultiStoreyStructuralError("additional column load needs a valid storey_id and integer grid indices")
        if not 0 <= ix < len(x_axes) or not 0 <= iy < len(y_axes):
            raise MultiStoreyStructuralError("additional column load grid index is outside the structural grid")
        source = str(item.get("source_reference", "")).strip()
        if not source:
            raise MultiStoreyStructuralError("additional column loads require source_reference")
        case = str(item.get("load_type", "")).strip()
        if case not in {"Gk", "Qk"}:
            raise MultiStoreyStructuralError("additional column load load_type must be Gk or Qk")
        value = _nonnegative(item.get("load_kn"), "additional_column_load.load_kn")
        si = matches[0]["storey_index"]
        column_loads[(si, ix, iy)][f"{case}_kn"] += value
        additional_load_total[f"{case}_kn"] += value

    # Cumulative axial gravity ledger, evaluated from roof to foundation for
    # every vertical column stack. The result is not an N-M member resistance check.
    load_takedown = []
    for ix, x in enumerate(x_axes):
        for iy, y in enumerate(y_axes):
            above = {"Gk_kn": 0.0, "Qk_kn": 0.0}
            for story in reversed(storeys):
                si = story["storey_index"]
                local = column_loads[(si, ix, iy)]
                bottom = {
                    key: above[key] + local[key] for key in ("Gk_kn", "Qk_kn")
                }
                member = column_members[(si, ix, iy)]
                member["characteristic_axial_at_top_kn"] = dict(above)
                member["characteristic_axial_at_bottom_kn"] = dict(bottom)
                load_takedown.append({
                    "column_stack_id": f"COL-STACK-X{ix:02d}-Y{iy:02d}",
                    "member_id": member["member_id"],
                    "storey_id": story["storey_id"],
                    "grid_x_index": ix,
                    "grid_y_index": iy,
                    "x_mm": x,
                    "y_mm": y,
                    "local_storey_Gk_kn": local["Gk_kn"],
                    "local_storey_Qk_kn": local["Qk_kn"],
                    "cumulative_Gk_at_bottom_kn": bottom["Gk_kn"],
                    "cumulative_Qk_at_bottom_kn": bottom["Qk_kn"],
                    "cumulative_Gk_plus_Qk_at_bottom_kn": bottom["Gk_kn"] + bottom["Qk_kn"],
                    "axial_design_status": "characteristic_gravity_demand_only_not_resistance_checked",
                })
                above = bottom

    total_slab_g = sum(panel["total_panel_load_kn"]["Gk"] for panel in slabs)
    total_slab_q = sum(panel["total_panel_load_kn"]["Qk"] for panel in slabs)
    total_g = total_slab_g + beam_self_weight_total + column_self_weight_total + additional_load_total["Gk_kn"]
    total_q = total_slab_q + additional_load_total["Qk_kn"]
    base_g = sum(
        item["cumulative_Gk_at_bottom_kn"]
        for item in load_takedown if item["storey_id"] == storeys[0]["storey_id"]
    )
    base_q = sum(
        item["cumulative_Qk_at_bottom_kn"]
        for item in load_takedown if item["storey_id"] == storeys[0]["storey_id"]
    )
    residual_g = base_g - total_g
    residual_q = base_q - total_q
    tolerance = max(1e-6, 1e-8 * max(total_g + total_q, 1.0))
    balance_passed = abs(residual_g) <= tolerance and abs(residual_q) <= tolerance
    if not balance_passed:
        raise MultiStoreyStructuralError(
            f"global gravity ledger does not balance (Gk residual={residual_g:.9g} kN, Qk residual={residual_q:.9g} kN)"
        )

    floor_summaries = []
    for story in storeys:
        sid = story["storey_id"]
        si = story["storey_index"]
        floor_gk = sum(
            column_loads[(si, ix, iy)]["Gk_kn"]
            for ix in range(len(x_axes)) for iy in range(len(y_axes))
        )
        floor_qk = sum(
            column_loads[(si, ix, iy)]["Qk_kn"]
            for ix in range(len(x_axes)) for iy in range(len(y_axes))
        )
        floor_beam_self_weight = sum(
            item["self_weight_Gk_kn"] for item in beams if item["storey_id"] == sid
        )
        floor_column_self_weight = sum(
            item["self_weight_Gk_kn"] for item in columns if item["storey_id"] == sid
        )
        floor_summaries.append({
            **story,
            "column_count": sum(1 for item in columns if item["storey_id"] == sid),
            "beam_count": sum(1 for item in beams if item["storey_id"] == sid),
            "slab_panel_count": sum(1 for item in slabs if item["storey_id"] == sid),
            "slab_characteristic_Gk_kn": sum(
                item["total_panel_load_kn"]["Gk"] for item in slabs if item["storey_id"] == sid
            ),
            "slab_characteristic_Qk_kn": sum(
                item["total_panel_load_kn"]["Qk"] for item in slabs if item["storey_id"] == sid
            ),
            "beam_self_weight_Gk_kn": floor_beam_self_weight,
            "column_self_weight_Gk_kn": floor_column_self_weight,
            "floor_total_Gk_kn": floor_gk,
            "floor_total_Qk_kn": floor_qk,
        })

    calculation_book = {
        "title": f"ASTER preliminary multi-storey structural inventory and gravity load take-down — {project_id}",
        "status": "preliminary_characteristic_load_accounting",
        "units": {"length": "m and mm as labelled", "force": "kN", "area": "m2", "load": "kN/m2"},
        "inputs": {
            "confirmed_storeys": len(storeys),
            "grid_x_axes_mm": x_axes,
            "grid_y_axes_mm": y_axes,
            "floor_system": system_type,
            "material_and_load_source_references": sorted({
                str(value.get("source_reference", "")).strip()
                for value in (
                    [item["section"] for item in columns]
                    + [item["section"] for item in beams]
                    + slabs
                )
                if value.get("source_reference")
            }),
            "column_section_ids_by_storey": {
                story["storey_id"]: sorted({
                    item["section"]["section_id"]
                    for item in columns if item["storey_id"] == story["storey_id"]
                })
                for story in storeys
            },
            "beam_section_ids_by_storey": {
                story["storey_id"]: sorted({
                    item["section"]["section_id"]
                    for item in beams if item["storey_id"] == story["storey_id"]
                })
                for story in storeys
            },
        },
        "method": [
            "Convert each bay width and depth from mm to m; panel area A = bx × by.",
            "Slab self-weight g_sw = (t / 1000) × concrete density, in kN/m2.",
            "Permanent floor action Gk = g_sw + finishes + ceiling/services + partitions + other permanent allowance.",
            "Imposed floor action Qk is entered explicitly; ASTER does not infer occupancy category or code value.",
            "Panel total actions are Gk_panel = Gk × A and Qk_panel = Qk × A.",
            "For this preliminary ledger only, each rectangular panel action is divided equally between its four corner grid columns.",
            "Beam self-weight per metre = section area / 1,000,000 × concrete density; half of each span weight is assigned to each end column.",
            "Column self-weight = section area / 1,000,000 × storey height / 1000 × concrete density.",
            "Cumulative column characteristic axial action is accumulated from the roof down; Gk and Qk are kept separate.",
            "A global ledger check compares the sum of base-column Gk/Qk with all generated floor, beam, column and explicit nodal actions.",
        ],
        "global_equilibrium_check": {
            "status": "passed" if balance_passed else "failed",
            "base_column_Gk_kn": base_g,
            "source_total_Gk_kn": total_g,
            "Gk_residual_kn": residual_g,
            "base_column_Qk_kn": base_q,
            "source_total_Qk_kn": total_q,
            "Qk_residual_kn": residual_q,
            "tolerance_kn": tolerance,
        },
        "code_combinations": "not_generated",
        "member_resistance_checks": "not_calculated",
        "reinforcement_calculations": "not_calculated",
        "lateral_loads_and_stability": "not_calculated",
        "foundation_design": "not_calculated",
    }

    return {
        "schema_version": "1.0.0",
        "project_id": project_id,
        "status": "multi_storey_structural_topology_and_characteristic_gravity_ledger_complete",
        "engineering_use_status": "preliminary_inventory_and_gravity_load_accounting_only_not_structural_design_or_approval",
        "storey_count": len(storeys),
        "max_storeys_configured": max_storeys,
        "floor_system": system_type,
        "grid": {
            "x_axes_mm": x_axes,
            "y_axes_mm": y_axes,
            "column_grid_points": len(x_axes) * len(y_axes),
            "bay_count": (len(x_axes) - 1) * (len(y_axes) - 1),
        },
        "element_counts": {
            "column_segments": len(columns),
            "beam_spans": len(beams),
            "slab_panels": len(slabs),
            "total_structural_elements": len(columns) + len(beams) + len(slabs),
        },
        "storeys": floor_summaries,
        "columns": columns,
        "beams": beams,
        "slabs": slabs,
        "column_gravity_load_takedown": load_takedown,
        "global_gravity_totals_kn": {
            "slab_Gk": total_slab_g,
            "slab_Qk": total_slab_q,
            "beam_self_weight_Gk": beam_self_weight_total,
            "column_self_weight_Gk": column_self_weight_total,
            "additional_Gk": additional_load_total["Gk_kn"],
            "additional_Qk": additional_load_total["Qk_kn"],
            "total_Gk": total_g,
            "total_Qk": total_q,
            "total_Gk_plus_Qk": total_g + total_q,
        },
        "calculation_book": calculation_book,
        "limitations": [
            "This is a regular-grid topology generator, not an automatic structural design system.",
            "All column locations are assumed to exist at every structural-grid intersection on every storey; transfer columns, setbacks, outriggers, discontinuous columns and irregular grids need explicit future modelling.",
            "The preliminary gravity ledger uses equal four-corner panel allocation and half-span beam self-weight reactions; it is not a slab, beam or frame analysis.",
            "No frame stiffness, axial-flexural interaction, moment redistribution, shear, torsion, deflection, crack width, punching shear, diaphragm action, P-Delta, buckling, wind, seismic, robustness or accidental action analysis is performed.",
            "No BS, Eurocode, ACI, AISC or other code load combinations or resistance checks are generated.",
            "Column longitudinal bars, links/stirrups, anchorage, laps, confinement, beam bars, slab reinforcement and detailing are not designed.",
            "The generated inventory is suitable for reviewable downstream model assembly and must not be used directly for construction.",
        ],
        "next_required_engineering_stages": [
            "review the imported structural grid, floor elevations, column positions, transfer levels and slab openings",
            "assemble a coupled 3D frame/shell model with diaphragms, boundary conditions and load paths",
            "apply jurisdiction- and edition-specific actions and combinations, including wind and seismic where applicable",
            "run global stability, P-Delta, buckling, drift and dynamic checks as required",
            "design each column, beam, slab, wall and foundation under the selected code and national parameters",
            "generate reinforcement schedules, bar bending details and independently checked manual calculation books",
            "link approved structural element identifiers to sequenced construction activities for structural-only 4D playback",
        ],
    }


def build_multi_storey_structural_model_file(
    project_path: str | Path,
    specification_path: str | Path,
    output_path: str | Path,
    *,
    max_storeys: int = 80,
    max_generated_members: int = 100_000,
) -> dict[str, Any]:
    try:
        project = json.loads(Path(project_path).read_text(encoding="utf-8"))
        specification = json.loads(Path(specification_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MultiStoreyStructuralError(f"cannot read structural model inputs: {exc}") from exc
    if not isinstance(project, Mapping) or not isinstance(specification, Mapping):
        raise MultiStoreyStructuralError("project and structural specification roots must be JSON objects")
    result = build_multi_storey_structural_model(
        project, specification, max_storeys=max_storeys,
        max_generated_members=max_generated_members,
    )
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return result
