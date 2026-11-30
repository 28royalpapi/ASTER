"""Slab option representation and transparent reinforcement quantity schedules.

This module estimates quantities only. It does not design slab reinforcement or
verify flexure, shear, punching, deflection, crack control or fire performance.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil, pi


@dataclass(frozen=True)
class ReinforcementLayer:
    bar_designation: str
    bar_diameter_mm: float
    spacing_mm: float
    direction: str
    effective_length_m: float
    distribution_width_m: float

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> "ReinforcementLayer":
        return cls(
            bar_designation=str(raw["bar_designation"]),
            bar_diameter_mm=float(raw["bar_diameter_mm"]),
            spacing_mm=float(raw["spacing_mm"]),
            direction=str(raw["direction"]),
            effective_length_m=float(raw["effective_length_m"]),
            distribution_width_m=float(raw["distribution_width_m"]),
        )

    def __post_init__(self) -> None:
        if self.bar_diameter_mm <= 0 or self.spacing_mm <= 0:
            raise ValueError("Bar diameter and spacing must be positive")
        if self.effective_length_m <= 0 or self.distribution_width_m <= 0:
            raise ValueError("Reinforcement dimensions must be positive")
        if self.direction not in {"x", "y", "top", "bottom", "transverse", "longitudinal"}:
            raise ValueError("Unsupported reinforcement direction")


@dataclass(frozen=True)
class BarSchedule:
    bar_designation: str
    direction: str
    bar_count: int
    bar_length_m: float
    total_length_m: float
    approximate_mass_kg: float
    mass_basis: str


def schedule_reinforcement(layer: ReinforcementLayer) -> BarSchedule:
    """Calculate a geometric bar count and nominal mass for a stated layout."""
    count = ceil(layer.distribution_width_m * 1000 / layer.spacing_mm) + 1
    total = count * layer.effective_length_m
    mass_per_m = layer.bar_diameter_mm ** 2 / 162
    return BarSchedule(
        bar_designation=layer.bar_designation,
        direction=layer.direction,
        bar_count=count,
        bar_length_m=layer.effective_length_m,
        total_length_m=total,
        approximate_mass_kg=total * mass_per_m,
        mass_basis="Nominal theoretical mass d²/162 kg/m; excludes laps, hooks, chairs, wastage and cutting optimisation.",
    )


@dataclass(frozen=True)
class SlabOption:
    option_id: str
    slab_system: str
    construction_method: str
    span_x_m: float
    span_y_m: float
    overall_depth_mm: float
    printed_formwork: bool
    reinforcement_layers: tuple[ReinforcementLayer, ...]
    structural_design_reference: str | None
    design_status: str

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> "SlabOption":
        return cls(
            option_id=str(raw["option_id"]),
            slab_system=str(raw["slab_system"]),
            construction_method=str(raw["construction_method"]),
            span_x_m=float(raw["span_x_m"]),
            span_y_m=float(raw["span_y_m"]),
            overall_depth_mm=float(raw["overall_depth_mm"]),
            printed_formwork=bool(raw.get("printed_formwork", False)),
            reinforcement_layers=tuple(ReinforcementLayer.from_dict(x) for x in raw.get("reinforcement_layers", [])),
            structural_design_reference=raw.get("structural_design_reference"),
            design_status=str(raw.get("design_status", "concept_only")),
        )

    def __post_init__(self) -> None:
        if self.span_x_m <= 0 or self.span_y_m <= 0 or self.overall_depth_mm <= 0:
            raise ValueError("Slab spans and depth must be positive")
        if self.design_status not in {"concept_only", "engineer_checked", "independently_verified"}:
            raise ValueError("Unsupported slab design status")


def compare_slab_options(options: tuple[SlabOption, ...]) -> tuple[dict[str, object], ...]:
    """Return comparable geometric and steel-quantity summaries, not rankings."""
    summaries = []
    for option in options:
        schedules = tuple(schedule_reinforcement(x) for x in option.reinforcement_layers)
        summaries.append({
            "option_id": option.option_id,
            "slab_system": option.slab_system,
            "construction_method": option.construction_method,
            "plan_area_m2": option.span_x_m * option.span_y_m,
            "overall_depth_mm": option.overall_depth_mm,
            "printed_formwork": option.printed_formwork,
            "reinforcement_schedules": schedules,
            "approximate_reinforcement_mass_kg": sum(x.approximate_mass_kg for x in schedules),
            "design_status": option.design_status,
            "structural_capacity_status": "not_calculated",
        })
    return tuple(summaries)


"""Slab system catalogue loader and project-option construction helpers."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_SLAB_CATALOGUE = Path(__file__).resolve().parents[2] / "data" / "catalogues" / "slab_systems.json"


@dataclass(frozen=True)
class SlabSystemDefinition:
    system_id: str
    name: str
    discipline: str
    family: str
    construction_method: str
    description: str
    evidence_requirements: tuple[str, ...]
    engineering_status: str

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "SlabSystemDefinition":
        return cls(
            system_id=str(raw["id"]),
            name=str(raw["name"]),
            discipline=str(raw["discipline"]),
            family=str(raw["family"]),
            construction_method=str(raw["construction_method"]),
            description=str(raw["description"]),
            evidence_requirements=tuple(raw.get("evidence_requirements", [])),
            engineering_status=str(raw.get("engineering_status", "concept_catalogue_only")),
        )


def load_slab_system_catalogue(
    path: str | Path = DEFAULT_SLAB_CATALOGUE,
) -> dict[str, SlabSystemDefinition]:
    source = Path(path)
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot load slab system catalogue: {exc}") from exc
    if raw.get("notice") is None or not isinstance(raw.get("systems"), list):
        raise ValueError("Slab catalogue requires a notice and systems array")
    result: dict[str, SlabSystemDefinition] = {}
    for item in raw["systems"]:
        system = SlabSystemDefinition.from_dict(item)
        if system.discipline != "slab":
            raise ValueError(f"Non-slab option in slab catalogue: {system.system_id}")
        if system.system_id in result:
            raise ValueError(f"Duplicate slab system ID: {system.system_id}")
        result[system.system_id] = system
    return result


def instantiate_slab_option(
    system_id: str,
    *,
    span_x_m: float,
    span_y_m: float,
    overall_depth_mm: float,
    reinforcement_layers: tuple[ReinforcementLayer, ...] = (),
    structural_design_reference: str | None = None,
    design_status: str = "concept_only",
    catalogue: dict[str, SlabSystemDefinition] | None = None,
) -> SlabOption:
    systems = catalogue if catalogue is not None else load_slab_system_catalogue()
    if system_id not in systems:
        raise ValueError(f"Unknown slab system: {system_id}")
    system = systems[system_id]
    printed = system.family == "printed_formwork_hybrid" or system.family == "direct_print_research"
    return SlabOption(
        option_id=system.system_id,
        slab_system=system.name,
        construction_method=system.construction_method,
        span_x_m=span_x_m,
        span_y_m=span_y_m,
        overall_depth_mm=overall_depth_mm,
        printed_formwork=printed,
        reinforcement_layers=reinforcement_layers,
        structural_design_reference=structural_design_reference,
        design_status=design_status,
    )
