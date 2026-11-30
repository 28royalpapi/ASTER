"""Explicit mapping from imported DXF layers to ASTER building element geometry.

ASTER never assumes a line is a wall just because it visually resembles one.
The user or an engineer assigns a layer rule and supplies wall height/elevation.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .dxf_io import PlanImport
from .engine import WallPath


ElementKind = Literal["wall_centerline", "reference", "ignore"]


@dataclass(frozen=True)
class DxfLayerRule:
    layer_name: str
    element_kind: ElementKind
    wall_height_mm: float | None = None
    base_elevation_mm: float = 0.0
    source_line_basis: str = "centreline"

    def __post_init__(self) -> None:
        if self.element_kind == "wall_centerline":
            if self.wall_height_mm is None or self.wall_height_mm <= 0:
                raise ValueError("Wall layer rules require a positive wall_height_mm")
            if self.source_line_basis != "centreline":
                raise ValueError("This first mapper accepts centreline geometry only")
        if self.base_elevation_mm < 0:
            raise ValueError("Base elevation cannot be negative")


@dataclass(frozen=True)
class DxfFloorPlanMapping:
    wall_paths: tuple[WallPath, ...]
    reference_curves: tuple[str, ...]
    ignored_curves: tuple[str, ...]
    unmapped_layers: tuple[str, ...]
    warnings: tuple[str, ...]


def map_dxf_layers(
    imported: PlanImport,
    rules: tuple[DxfLayerRule, ...],
) -> DxfFloorPlanMapping:
    by_layer: dict[str, DxfLayerRule] = {}
    for rule in rules:
        if rule.layer_name in by_layer:
            raise ValueError(f"Duplicate DXF layer rule: {rule.layer_name}")
        by_layer[rule.layer_name] = rule

    walls: list[WallPath] = []
    references: list[str] = []
    ignored: list[str] = []
    unmapped: set[str] = set()
    warnings: list[str] = list(imported.warnings)

    for index, curve in enumerate(imported.curves):
        rule = by_layer.get(curve.layer)
        if rule is None:
            unmapped.add(curve.layer)
            continue
        if rule.element_kind == "ignore":
            ignored.append(curve.entity_id)
        elif rule.element_kind == "reference":
            references.append(curve.entity_id)
        elif rule.element_kind == "wall_centerline":
            if len(curve.points_mm) < 2:
                warnings.append(f"Entity {curve.entity_id} has insufficient coordinates and was skipped.")
                continue
            walls.append(WallPath(
                points_mm=curve.points_mm,
                height_mm=float(rule.wall_height_mm),
                base_elevation_mm=rule.base_elevation_mm,
            ))

    if unmapped:
        warnings.append(
            "Unmapped DXF layers remain reference-only: " + ", ".join(sorted(unmapped))
        )
    if not walls:
        warnings.append("No wall centreline geometry was mapped; this import is not yet a building wall model.")
    warnings.append(
        "DXF layer mapping does not infer wall thickness, load-bearing role, openings, reinforcement, columns or slab design."
    )
    return DxfFloorPlanMapping(
        wall_paths=tuple(walls),
        reference_curves=tuple(references),
        ignored_curves=tuple(ignored),
        unmapped_layers=tuple(sorted(unmapped)),
        warnings=tuple(warnings),
    )
