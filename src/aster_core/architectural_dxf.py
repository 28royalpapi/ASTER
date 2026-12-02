"""Explicit layer-mapped DXF architectural floor-plan intake.

This is a deterministic CAD ingestion path. It converts supported DXF LINE and
LWPOLYLINE entities into the canonical ASTER architectural BIM input. It does
not perform symbol recognition or infer structural roles from visual shape.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from .dxf_io import DxfImportError, import_dxf
from .architectural_bim import ArchitecturalModelError


class ArchitecturalDxfImportError(ValueError):
    """Raised when CAD geometry cannot be mapped into ASTER's plan model."""


def _resolve(base: Path, value: str) -> Path:
    candidate = Path(value)
    return candidate if candidate.is_absolute() else (base / candidate).resolve()


def _read_config(path: str | Path) -> tuple[dict[str, Any], Path]:
    source = Path(path).resolve()
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ArchitecturalDxfImportError(f"Cannot read DXF architectural import config: {exc}") from exc
    if not isinstance(raw, dict):
        raise ArchitecturalDxfImportError("DXF import config root must be an object")
    return raw, source.parent


def import_architectural_dxf_config(path: str | Path) -> dict[str, Any]:
    """Read configured storey DXFs and return canonical architectural BIM input."""
    config, base_dir = _read_config(path)
    if config.get("schema_version") != "1.0.0":
        raise ArchitecturalDxfImportError("schema_version must be 1.0.0")
    for field in ("project_id", "project_name"):
        if not str(config.get(field, "")).strip():
            raise ArchitecturalDxfImportError(f"{field} is required")

    building_in = config.get("building")
    if not isinstance(building_in, Mapping):
        raise ArchitecturalDxfImportError("building must be an object")
    input_storeys = building_in.get("storeys", [])
    if not isinstance(input_storeys, list) or not input_storeys:
        raise ArchitecturalDxfImportError("building.storeys must contain at least one floor")

    storeys: list[dict[str, Any]] = []
    source_register = list(config.get("source_register", []))
    import_warnings: list[str] = []
    for raw_storey in input_storeys:
        if not isinstance(raw_storey, Mapping):
            raise ArchitecturalDxfImportError("Each DXF storey record must be an object")
        storey_id = str(raw_storey.get("storey_id", "")).strip()
        dxf_path_raw = raw_storey.get("dxf_path")
        if not storey_id or not dxf_path_raw:
            raise ArchitecturalDxfImportError("Each storey requires storey_id and dxf_path")

        dxf_path = _resolve(base_dir, str(dxf_path_raw))
        try:
            drawing = import_dxf(
                dxf_path,
                unit_scale_to_mm=(
                    float(raw_storey["dxf_unit_scale_to_mm"])
                    if raw_storey.get("dxf_unit_scale_to_mm") is not None else None
                ),
            )
        except (OSError, DxfImportError, ValueError) as exc:
            raise ArchitecturalDxfImportError(f"{storey_id}: {exc}") from exc

        wall_rules = raw_storey.get("wall_layer_rules", [])
        space_rules = raw_storey.get("space_layer_rules", [])
        if not isinstance(wall_rules, list) or not isinstance(space_rules, list):
            raise ArchitecturalDxfImportError(f"{storey_id}: wall_layer_rules and space_layer_rules must be lists")
        wall_by_layer: dict[str, Mapping[str, Any]] = {}
        space_by_layer: dict[str, Mapping[str, Any]] = {}
        for rule in wall_rules:
            if not isinstance(rule, Mapping) or not str(rule.get("layer_name", "")).strip():
                raise ArchitecturalDxfImportError(f"{storey_id}: wall layer rule requires layer_name")
            layer = str(rule["layer_name"])
            if layer in wall_by_layer or layer in space_by_layer:
                raise ArchitecturalDxfImportError(f"{storey_id}: duplicate DXF layer mapping {layer}")
            if rule.get("source_line_basis", "centreline") != "centreline":
                raise ArchitecturalDxfImportError(
                    f"{storey_id}/{layer}: only explicitly declared wall centreline geometry is supported"
                )
            for field in ("thickness_mm", "height_mm"):
                if field not in rule or float(rule[field]) <= 0:
                    raise ArchitecturalDxfImportError(f"{storey_id}/{layer}: positive {field} is required")
            facade = rule.get("facade")
            if facade is not None and facade not in {"front", "rear", "left", "right"}:
                raise ArchitecturalDxfImportError(f"{storey_id}/{layer}: facade must be front/rear/left/right")
            wall_by_layer[layer] = rule
        for rule in space_rules:
            if not isinstance(rule, Mapping) or not str(rule.get("layer_name", "")).strip():
                raise ArchitecturalDxfImportError(f"{storey_id}: space layer rule requires layer_name")
            layer = str(rule["layer_name"])
            if layer in wall_by_layer or layer in space_by_layer:
                raise ArchitecturalDxfImportError(f"{storey_id}: duplicate DXF layer mapping {layer}")
            if not rule.get("room_use") and not rule.get("name"):
                raise ArchitecturalDxfImportError(f"{storey_id}/{layer}: name or room_use is required")
            space_by_layer[layer] = rule

        walls: list[dict[str, Any]] = []
        spaces: list[dict[str, Any]] = []
        mapped_ids: set[str] = set()
        unmapped_layers: set[str] = set()
        ignored_entity_types = set(drawing.skipped_entity_types)
        for curve in drawing.curves:
            wall_rule = wall_by_layer.get(curve.layer)
            space_rule = space_by_layer.get(curve.layer)
            if wall_rule:
                element_id = str(wall_rule.get("id_prefix", curve.layer)) + "-" + curve.entity_id
                if element_id in mapped_ids:
                    raise ArchitecturalDxfImportError(f"{storey_id}: duplicate mapped entity ID {element_id}")
                mapped_ids.add(element_id)
                openings_map = wall_rule.get("openings_by_entity", {})
                openings = list(openings_map.get(curve.entity_id, [])) if isinstance(openings_map, Mapping) else []
                walls.append({
                    "id": element_id,
                    "name": str(wall_rule.get("name", curve.layer)) + " " + curve.entity_id,
                    "points_mm": [list(point) for point in curve.points_mm],
                    "thickness_mm": float(wall_rule["thickness_mm"]),
                    "base_offset_mm": float(wall_rule.get("base_offset_mm", 0)),
                    "height_mm": float(wall_rule["height_mm"]),
                    "exterior": bool(wall_rule.get("exterior", False)),
                    "facade": wall_rule.get("facade"),
                    "material": wall_rule.get("material", "unspecified"),
                    "load_bearing_status": wall_rule.get("load_bearing_status", "unknown"),
                    "source_line_basis": "centreline",
                    "source_reference": f"{dxf_path.name}:entity:{curve.entity_id}:layer:{curve.layer}",
                    "openings": openings,
                })
            elif space_rule:
                if not curve.closed:
                    import_warnings.append(
                        f"{storey_id}/{curve.entity_id}: room boundary on {curve.layer} is not closed and was not used."
                    )
                    continue
                element_id = str(space_rule.get("id_prefix", curve.layer)) + "-" + curve.entity_id
                if element_id in mapped_ids:
                    raise ArchitecturalDxfImportError(f"{storey_id}: duplicate mapped space ID {element_id}")
                mapped_ids.add(element_id)
                spaces.append({
                    "id": element_id,
                    "name": str(space_rule.get("name", space_rule.get("room_use", element_id))),
                    "room_use": space_rule.get("room_use", "unspecified"),
                    "polygon_mm": [list(point) for point in curve.points_mm],
                    "base_offset_mm": float(space_rule.get("base_offset_mm", 0)),
                    "height_mm": float(space_rule.get("height_mm", raw_storey["height_mm"])),
                    "source_reference": f"{dxf_path.name}:entity:{curve.entity_id}:layer:{curve.layer}",
                })
            else:
                unmapped_layers.add(curve.layer)

        if drawing.warnings:
            import_warnings.extend(f"{storey_id}: {warning}" for warning in drawing.warnings)
        if ignored_entity_types:
            import_warnings.append(
                f"{storey_id}: unsupported DXF entity types skipped: {', '.join(sorted(ignored_entity_types))}"
            )
        if unmapped_layers:
            import_warnings.append(
                f"{storey_id}: layers remain reference-only and were not interpreted: {', '.join(sorted(unmapped_layers))}"
            )
        if not walls:
            import_warnings.append(f"{storey_id}: no wall geometry was mapped; no structural inference is possible from this floor plan.")

        file_id = str(raw_storey.get("file_id", f"DXF-{storey_id}"))
        digest = hashlib.sha256(dxf_path.read_bytes()).hexdigest()
        source_register.append({
            "file_id": file_id,
            "filename": dxf_path.name,
            "file_format": "DXF",
            "status": "imported_layer_mapped_subset",
            "sha256": digest,
            "source_units_code": drawing.source_units_code,
            "unit_scale_to_mm": drawing.unit_scale_to_mm,
            "skipped_entity_types": list(drawing.skipped_entity_types),
            "mapped_wall_count": len(walls),
            "mapped_space_count": len(spaces),
        })
        storeys.append({
            "storey_id": storey_id,
            "name": str(raw_storey.get("name", storey_id)),
            "elevation_mm": float(raw_storey["elevation_mm"]),
            "height_mm": float(raw_storey["height_mm"]),
            "floor_plan_source": {
                "file_id": file_id,
                "filename": dxf_path.name,
                "format": "DXF",
                "source_units_code": drawing.source_units_code,
                "sha256": digest,
            },
            "walls": walls,
            "spaces": spaces,
            "slabs": list(raw_storey.get("slabs", [])),
            "columns": list(raw_storey.get("columns", [])),
            "beams": list(raw_storey.get("beams", [])),
        })

    result = {
        "schema_version": "1.0.0",
        "project_id": config["project_id"],
        "project_name": config["project_name"],
        "units": "mm",
        "elevation_cross_check_enabled": bool(config.get("elevation_cross_check_enabled", False)),
        "building": {
            "storey_confirmation": building_in.get("storey_confirmation", "unknown"),
            "footprint_polygon_mm": building_in.get("footprint_polygon_mm"),
            "storeys": storeys,
        },
        "views": list(config.get("views", [])),
        "roof_panels": list(config.get("roof_panels", [])),
        "structural_grid": config.get("structural_grid"),
        "source_register": source_register,
        "import_warnings": import_warnings,
    }
    return result
