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
