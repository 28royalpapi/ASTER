"""Deterministic quantity take-off and material BOQ calculations.

This module consumes explicit dimensions, model-derived quantities or an
engineer-issued bar layout. It does not design structural members or infer
reinforcement. Rates/prices are intentionally excluded: the report is a
quantity and material schedule, not a priced estimate.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import ceil
from typing import Any

from .schedule_4d import Project4DSchedule
from .slabs import ReinforcementLayer, schedule_reinforcement


VALID_EVIDENCE = {
    "measured",
    "verified_official",
    "independently_tested",
    "calculated",
    "estimated",
    "unknown",
}


@dataclass(frozen=True)
class ActivityQuantityAllocation:
    activity_id: str
    fraction: float


@dataclass(frozen=True)
class AllocatedQuantity:
    item_id: str
    quantity: float
    unit: str
    fraction: float
    basis: str


@dataclass(frozen=True)
class AllocatedMaterialQuantity:
    material_id: str
    description: str
    quantity: float
    unit: str
    procurement_quantity: float
    procurement_unit: str
    basis: str


@dataclass(frozen=True)
class BOQLine:
    item_id: str
    work_section: str
    description: str
    quantity: float
    unit: str
    measurement_basis: str
    evidence_status: str
    source_element_ids: tuple[str, ...]
    notes: tuple[str, ...] = ()
    activity_ids: tuple[str, ...] = ()
    activity_allocations: tuple[ActivityQuantityAllocation, ...] = ()


@dataclass(frozen=True)
class ActivityMaterialLink:
    activity_id: str
    element_id: str
    phase: str
    schedule_status: str
    start_offset_hours: float | None
    end_offset_hours: float | None
    boq_item_ids: tuple[str, ...]
    material_ids: tuple[str, ...]
    link_basis: str
    quantity_scope: str
    allocated_boq_quantities: tuple[AllocatedQuantity, ...] = ()
    allocated_material_quantities: tuple[AllocatedMaterialQuantity, ...] = ()


@dataclass(frozen=True)
class MaterialRequirement:
    material_id: str
    description: str
    quantity: float
    unit: str
    procurement_quantity: float
    procurement_unit: str
    basis: str
    evidence_status: str
    source_item_ids: tuple[str, ...]
    source_quantities: dict[str, float] | None = None
    source_procurement_quantities: dict[str, float] | None = None


@dataclass(frozen=True)
class QuantityTakeoffReport:
    status: str
    lines: tuple[BOQLine, ...]
    materials: tuple[MaterialRequirement, ...]
    currency: None
    prices_included: bool
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class MixSpecification:
    """A volume-proportion mix with explicit volume conversion assumptions."""

    cement_parts: float
    fine_aggregate_parts: float
    coarse_aggregate_parts: float
    dry_volume_factor: float
    cement_bulk_density_kg_m3: float
    cement_bag_mass_kg: float
    water_cement_ratio: float | None
    wastage_percent: float

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "MixSpecification":
        ratio = raw.get("ratio")
        if not isinstance(ratio, dict):
            raise ValueError("Mix requires a ratio object with cement, fine_aggregate and coarse_aggregate parts")
        required = {"dry_volume_factor", "cement_bulk_density_kg_m3", "cement_bag_mass_kg"}
        missing = required - set(raw)
        if missing:
            raise ValueError(f"Mix specification is missing required inputs: {', '.join(sorted(missing))}")
        result = cls(
            cement_parts=float(ratio.get("cement", 0)),
            fine_aggregate_parts=float(ratio.get("fine_aggregate", 0)),
            coarse_aggregate_parts=float(ratio.get("coarse_aggregate", 0)),
            dry_volume_factor=float(raw["dry_volume_factor"]),
            cement_bulk_density_kg_m3=float(raw["cement_bulk_density_kg_m3"]),
            cement_bag_mass_kg=float(raw["cement_bag_mass_kg"]),
            water_cement_ratio=(
                float(raw["water_cement_ratio"])
                if raw.get("water_cement_ratio") is not None else None
            ),
            wastage_percent=float(raw.get("wastage_percent", 0)),
        )
        result.validate()
        return result

    def validate(self) -> None:
        parts = (
            self.cement_parts,
            self.fine_aggregate_parts,
            self.coarse_aggregate_parts,
        )
        if self.cement_parts <= 0 or any(x < 0 for x in parts):
            raise ValueError("Mix parts must be non-negative and cement must be positive")
        if sum(parts) <= 0 or self.fine_aggregate_parts <= 0:
            raise ValueError("Mix must include cement and fine aggregate")
        if self.dry_volume_factor <= 0:
            raise ValueError("dry_volume_factor must be positive and explicit")
        if self.cement_bulk_density_kg_m3 <= 0 or self.cement_bag_mass_kg <= 0:
            raise ValueError("Cement bulk density and bag mass must be positive and explicit")
        if self.water_cement_ratio is not None and self.water_cement_ratio <= 0:
            raise ValueError("water_cement_ratio must be positive when supplied")
        if not 0 <= self.wastage_percent < 100:
            raise ValueError("wastage_percent must be between 0 and 100")

    @property
    def total_parts(self) -> float:
        return self.cement_parts + self.fine_aggregate_parts + self.coarse_aggregate_parts


class _Materials:
    def __init__(self) -> None:
        self._values: dict[str, dict[str, Any]] = {}

    def add(
        self,
        material_id: str,
        description: str,
        quantity: float,
        unit: str,
        procurement_quantity: float,
        procurement_unit: str,
        basis: str,
        evidence_status: str,
        source_item_id: str,
    ) -> None:
        if quantity < 0 or procurement_quantity < 0:
            raise ValueError("Material quantities cannot be negative")
        item = self._values.setdefault(material_id, {
            "description": description,
            "quantity": 0.0,
            "unit": unit,
            "procurement_quantity": 0.0,
            "procurement_unit": procurement_unit,
            "bases": set(),
            "evidence_statuses": set(),
            "source_item_ids": set(),
            "source_quantities": {},
            "source_procurement_quantities": {},
        })
        if item["unit"] != unit or item["procurement_unit"] != procurement_unit:
            raise ValueError(f"Inconsistent units for material {material_id}")
        item["quantity"] += quantity
        item["procurement_quantity"] += procurement_quantity
        item["bases"].add(basis)
        item["evidence_statuses"].add(evidence_status)
        item["source_item_ids"].add(source_item_id)
        item["source_quantities"][source_item_id] = (
            item["source_quantities"].get(source_item_id, 0.0) + quantity
        )
        item["source_procurement_quantities"][source_item_id] = (
            item["source_procurement_quantities"].get(source_item_id, 0.0)
            + procurement_quantity
        )

    def report(self) -> tuple[MaterialRequirement, ...]:
        result = []
        for material_id, item in sorted(self._values.items()):
            statuses = item["evidence_statuses"]
            status = next(iter(statuses)) if len(statuses) == 1 else "estimated"
            result.append(MaterialRequirement(
                material_id=material_id,
                description=item["description"],
                quantity=item["quantity"],
                unit=item["unit"],
                procurement_quantity=(
                    float(ceil(item["procurement_quantity"] - 1e-12))
                    if item["procurement_unit"] in {"bags", "pcs"}
                    else item["procurement_quantity"]
                ),
                procurement_unit=item["procurement_unit"],
                basis="Aggregated from: " + " | ".join(sorted(item["bases"])),
                evidence_status=status,
                source_item_ids=tuple(sorted(item["source_item_ids"])),
                source_quantities=dict(sorted(item["source_quantities"].items())),
                source_procurement_quantities=dict(sorted(item["source_procurement_quantities"].items())),
            ))
        return tuple(result)


def _evidence(raw: dict[str, Any]) -> str:
    value = str(raw.get("evidence_status", "estimated"))
    if value not in VALID_EVIDENCE:
        raise ValueError(f"Unsupported quantity evidence status: {value}")
    return value


def _source_ids(raw: dict[str, Any], default: str) -> tuple[str, ...]:
    values = raw.get("source_element_ids", [raw.get("element_id", default)])
    if not isinstance(values, list) or not all(isinstance(x, str) and x.strip() for x in values):
        raise ValueError("source_element_ids must be a list of non-empty strings")
    return tuple(dict.fromkeys(values))


def _activity_allocations(raw: dict[str, Any]) -> tuple[ActivityQuantityAllocation, ...]:
    values = raw.get("activity_allocations", [])
    if not isinstance(values, list):
        raise ValueError("activity_allocations must be an array")
    allocations: list[ActivityQuantityAllocation] = []
    seen: set[str] = set()
    for item in values:
        if not isinstance(item, dict):
            raise ValueError("Each activity allocation must be an object")
        activity_id = str(item.get("activity_id", "")).strip()
        fraction = float(item.get("fraction", 0))
        if not activity_id or not 0 < fraction <= 1:
            raise ValueError("Activity allocations need a non-empty activity_id and 0 < fraction <= 1")
        if activity_id in seen:
            raise ValueError(f"Duplicate activity allocation: {activity_id}")
        seen.add(activity_id)
        allocations.append(ActivityQuantityAllocation(activity_id, fraction))
    if sum(item.fraction for item in allocations) > 1 + 1e-9:
        raise ValueError("Activity allocation fractions cannot exceed 1.0 for a BOQ item")
    return tuple(allocations)


def _activity_ids(raw: dict[str, Any]) -> tuple[str, ...]:
    values = raw.get("activity_ids", [])
    if not isinstance(values, list) or not all(isinstance(x, str) and x.strip() for x in values):
        raise ValueError("activity_ids must be a list of non-empty construction activity IDs")
    allocated = [item.activity_id for item in _activity_allocations(raw)]
    return tuple(dict.fromkeys([*values, *allocated]))


def _apply_wastage(quantity: float, percent: float) -> float:
    if percent < 0 or percent >= 100:
        raise ValueError("Wastage percentage must be between 0 and 100")
    return quantity * (1 + percent / 100)


def _add_mix_materials(
    materials: _Materials,
    *,
    item_id: str,
    wet_volume_m3: float,
    mix: MixSpecification,
    evidence_status: str,
    material_prefix: str,
    description_prefix: str,
) -> None:
    """Add material requirements using a stated volumetric ratio and dry factor."""
    if wet_volume_m3 < 0:
        raise ValueError("Mix volume cannot be negative")
    gross_wet_volume = _apply_wastage(wet_volume_m3, mix.wastage_percent)
    dry_total_m3 = gross_wet_volume * mix.dry_volume_factor
    cement_volume_m3 = dry_total_m3 * mix.cement_parts / mix.total_parts
    cement_mass_kg = cement_volume_m3 * mix.cement_bulk_density_kg_m3
    exact_bags = cement_mass_kg / mix.cement_bag_mass_kg
    procurement_bags = exact_bags
    materials.add(
        f"cement:{mix.cement_bag_mass_kg:g}kg",
        f"Cement ({mix.cement_bag_mass_kg:g} kg bags)",
        cement_mass_kg, "kg", procurement_bags, "bags",
        (
            f"Volume ratio; dry volume factor {mix.dry_volume_factor:g}; "
            f"cement bulk density {mix.cement_bulk_density_kg_m3:g} kg/m³; "
            f"bag mass {mix.cement_bag_mass_kg:g} kg; {mix.wastage_percent:g}% mix wastage"
        ),
        "estimated" if evidence_status in {"calculated", "measured", "verified_official"} else evidence_status,
        item_id,
    )
    sand_m3 = dry_total_m3 * mix.fine_aggregate_parts / mix.total_parts
    materials.add(
        "aggregate:fine",
        "Fine aggregate / sand",
        sand_m3, "m³", sand_m3, "m³",
        f"Volume ratio; dry volume factor {mix.dry_volume_factor:g}; {mix.wastage_percent:g}% mix wastage",
        "estimated", item_id,
    )
    if mix.coarse_aggregate_parts > 0:
        coarse_m3 = dry_total_m3 * mix.coarse_aggregate_parts / mix.total_parts
        materials.add(
            "aggregate:coarse",
            "Coarse aggregate",
            coarse_m3, "m³", coarse_m3, "m³",
            f"Volume ratio; dry volume factor {mix.dry_volume_factor:g}; {mix.wastage_percent:g}% mix wastage",
            "estimated", item_id,
        )
    if mix.water_cement_ratio is not None:
        water_l = cement_mass_kg * mix.water_cement_ratio
        materials.add(
            "water:mixing",
            "Mixing water (approx. 1 kg/L conversion)",
            water_l, "L", water_l, "L",
            f"Water/cement mass ratio {mix.water_cement_ratio:g}; water density approximated as 1 kg/L",
            "estimated", item_id,
        )


def _measure_concrete_volume(item: dict[str, Any], item_id: str) -> tuple[float, str]:
    """Resolve a supplied volume or derive it from an explicit primitive shape."""
    if "volume_m3" in item and "shape" in item:
        raise ValueError(f"{item_id}: supply volume_m3 or shape dimensions, not both")
    if "volume_m3" in item:
        volume = float(item["volume_m3"])
        basis = str(item.get("measurement_basis", "Explicit model/drawing volume supplied to ASTER"))
    else:
        shape = str(item.get("shape", ""))
        count_value = item.get("count", 1)
        count = int(count_value)
        if count <= 0 or count != float(count_value):
            raise ValueError(f"{item_id}: concrete member count must be a positive integer")
        if shape == "rectangular_prism":
            length, width, depth = (
                float(item["length_m"]), float(item["width_m"]), float(item["depth_m"])
            )
            if min(length, width, depth) <= 0:
                raise ValueError(f"{item_id}: prism dimensions must be positive")
            unit_volume = length * width * depth
            basis = f"{count} rectangular prisms: {length:g} × {width:g} × {depth:g} m"
        elif shape == "slab":
            area, thickness = float(item["plan_area_m2"]), float(item["thickness_m"])
            if area <= 0 or thickness <= 0:
                raise ValueError(f"{item_id}: slab plan area and thickness must be positive")
            unit_volume = area * thickness
            basis = f"{count} slab panels: {area:g} m² × {thickness:g} m"
        elif shape == "circular_cylinder":
            diameter, height = float(item["diameter_m"]), float(item["height_m"])
            if diameter <= 0 or height <= 0:
                raise ValueError(f"{item_id}: cylinder diameter and height must be positive")
            unit_volume = 3.141592653589793 * diameter ** 2 / 4 * height
            basis = f"{count} circular cylinders: diameter {diameter:g} m × height {height:g} m"
        elif shape == "wall_prism":
            length, height, thickness = (
                float(item["length_m"]), float(item["height_m"]), float(item["thickness_m"])
            )
            if min(length, height, thickness) <= 0:
                raise ValueError(f"{item_id}: wall dimensions must be positive")
            unit_volume = length * height * thickness
            basis = f"{count} wall prisms: {length:g} × {height:g} × {thickness:g} m"
        else:
            raise ValueError(
                f"{item_id}: supply volume_m3 or a supported shape "
                "(rectangular_prism, slab, circular_cylinder, wall_prism)"
            )
        deductions = float(item.get("deductions_m3", 0))
        if deductions < 0:
            raise ValueError(f"{item_id}: deductions_m3 cannot be negative")
        volume = unit_volume * count - deductions
        basis += f"; total explicit deductions {deductions:g} m³"
    if volume <= 0:
        raise ValueError(f"{item_id}: net concrete volume must be positive")
    return volume, basis


def build_quantity_takeoff(
    raw: dict[str, Any] | None,
    *,
    print_plan_material_m3: float | None = None,
) -> QuantityTakeoffReport:
    """Build an unpriced BOQ and material schedule from explicit take-off inputs.

    Supported input groups: concrete, reinforcement, blockwork, excavations,
    and placed_fill. Dimensions/volumes must come from an imported model,
    drawing measurement or explicit user input. This function does not derive
    structural design or foundation suitability from architectural geometry.
    """
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("quantity_takeoff must be a JSON object")
    array_groups = {"concrete", "reinforcement", "bar_groups", "blockwork", "excavations", "placed_fill", "formwork"}
    allowed = array_groups | {"printed_material"}
    unknown = set(raw) - allowed
    if unknown:
        raise ValueError(f"Unsupported quantity_takeoff groups: {sorted(unknown)}")

    lines: list[BOQLine] = []
    materials = _Materials()
    for group in array_groups:
        value = raw.get(group, [])
        if not isinstance(value, list):
            raise ValueError(f"quantity_takeoff.{group} must be an array")

    for index, item in enumerate(raw.get("concrete", [])):
        item_id = str(item.get("item_id", f"concrete-{index + 1}"))
        volume, geometry_basis = _measure_concrete_volume(item, item_id)
        evidence = _evidence(item)
        mix_raw = item.get("mix")
        if not isinstance(mix_raw, dict):
            raise ValueError(f"{item_id}: a concrete mix specification is required")
        mix = MixSpecification.from_dict(mix_raw)
        if mix.coarse_aggregate_parts <= 0:
            raise ValueError(f"{item_id}: concrete mix requires coarse aggregate parts")
        lines.append(BOQLine(
            item_id=item_id,
            work_section=str(item.get("work_section", "Concrete works")),
            description=str(item.get("description", "In-situ concrete")),
            quantity=volume,
            unit="m³",
            measurement_basis=str(item.get("measurement_basis", geometry_basis)),
            evidence_status=evidence,
            source_element_ids=_source_ids(item, item_id),
            activity_ids=_activity_ids(item),
            activity_allocations=_activity_allocations(item),
            notes=("Concrete quantity is the stated net geometric volume; mix wastage is applied only to constituent material quantities.",),
        ))
        _add_mix_materials(
            materials, item_id=item_id, wet_volume_m3=volume, mix=mix,
            evidence_status=evidence, material_prefix="concrete",
            description_prefix="Concrete",
        )

    printed = raw.get("printed_material")
    if printed is not None:
        if not isinstance(printed, dict):
            raise ValueError("quantity_takeoff.printed_material must be an object")
        item_id = str(printed.get("item_id", "printed-material"))
        use_plan = bool(printed.get("use_print_plan_volume", False))
        if use_plan:
            if print_plan_material_m3 is None or print_plan_material_m3 <= 0:
                raise ValueError(f"{item_id}: no positive print-plan material volume is available")
            volume = float(print_plan_material_m3)
            volume_basis = "ASTER print-plan geometric deposition estimate; rectangular bead approximation"
        else:
            volume = float(printed["volume_m3"])
            volume_basis = str(printed.get("measurement_basis", "Explicit printed volume supplied to ASTER"))
        if volume <= 0:
            raise ValueError(f"{item_id}: printed material volume must be positive")
        evidence = _evidence(printed)
        wastage = float(printed.get("wastage_percent", 0))
        gross_volume = _apply_wastage(volume, wastage)
        lines.append(BOQLine(
            item_id=item_id,
            work_section="Additive construction",
            description=str(printed.get("description", "3D-printed concrete/material deposition")),
            quantity=volume,
            unit="m³",
            measurement_basis=volume_basis,
            evidence_status=evidence,
            source_element_ids=_source_ids(printed, item_id),
            activity_ids=_activity_ids(printed),
            activity_allocations=_activity_allocations(printed),
            notes=("The deposition volume is a geometric estimate, not proof of pumpability, printability, interlayer performance or structural adequacy.",),
        ))
        constituents = printed.get("constituents_per_m3", [])
        if constituents:
            qualification = str(printed.get("qualification_reference", "")).strip()
            printer_id = str(printed.get("printer_profile_id", "")).strip()
            if not qualification or not printer_id:
                raise ValueError(f"{item_id}: material constituents require a qualification_reference and printer_profile_id")
            if not isinstance(constituents, list):
                raise ValueError(f"{item_id}: constituents_per_m3 must be an array")
            for constituent in constituents:
                material_id = str(constituent["material_id"]).strip()
                description = str(constituent.get("description", material_id))
                rate = float(constituent["quantity_per_m3"])
                unit = str(constituent["unit"])
                if not material_id or rate < 0 or unit not in {"kg", "L"}:
                    raise ValueError(f"{item_id}: constituents require a material ID, non-negative rate and kg or L unit")
                required = rate * gross_volume
                materials.add(
                    f"printed:{material_id}",
                    description,
                    required,
                    unit,
                    required,
                    unit,
                    (
                        f"{rate:g} {unit}/m³ from qualification {qualification}; "
                        f"printer profile {printer_id}; {wastage:g}% material allowance"
                    ),
                    evidence,
                    item_id,
                )

    for index, item in enumerate(raw.get("reinforcement", [])):
        item_id = str(item.get("item_id", f"reinforcement-{index + 1}"))
        layer = ReinforcementLayer.from_dict(item)
        schedule = schedule_reinforcement(layer)
        wastage = float(item.get("procurement_wastage_percent", 0))
        if not 0 <= wastage < 100:
            raise ValueError(f"{item_id}: procurement_wastage_percent must be between 0 and 100")
        gross_mass = _apply_wastage(schedule.approximate_mass_kg, wastage)
        evidence = _evidence(item)
        lines.append(BOQLine(
            item_id=item_id,
            work_section=str(item.get("work_section", "Reinforcement")),
            description=f"{layer.bar_designation} reinforcement bars — {layer.direction}",
            quantity=schedule.approximate_mass_kg,
            unit="kg",
            measurement_basis=(
                f"{schedule.bar_count} bars × {schedule.bar_length_m:g} m; "
                "nominal theoretical mass d²/162 kg/m"
            ),
            evidence_status=evidence,
            source_element_ids=_source_ids(item, item_id),
            activity_ids=_activity_ids(item),
            activity_allocations=_activity_allocations(item),
            notes=(
                schedule.mass_basis,
                "No lap, anchorage, hook, coupler, chair, spacer or bar-bending-shape allowance is inferred.",
            ),
        ))
        materials.add(
            f"reinforcement:{layer.bar_designation}",
            f"Reinforcement steel {layer.bar_designation}",
            schedule.approximate_mass_kg, "kg", gross_mass, "kg",
            f"Bar count and length from explicit layout; {wastage:g}% procurement allowance",
            evidence, item_id,
        )

    for index, item in enumerate(raw.get("bar_groups", [])):
        item_id = str(item.get("item_id", f"bar-group-{index + 1}"))
        designation = str(item["bar_designation"])
        diameter = float(item["bar_diameter_mm"])
        count = int(item["bar_count"])
        cut_length = float(item["cut_length_m"])
        if diameter <= 0 or count <= 0 or cut_length <= 0:
            raise ValueError(f"{item_id}: bar diameter, bar count and cut length must be positive")
        if count != float(item["bar_count"]):
            raise ValueError(f"{item_id}: bar_count must be an integer")
        mass_per_m = float(item.get("mass_per_m_kg", diameter ** 2 / 162))
        if mass_per_m <= 0:
            raise ValueError(f"{item_id}: mass_per_m_kg must be positive")
        total_length = count * cut_length
        mass = total_length * mass_per_m
        wastage = float(item.get("procurement_wastage_percent", 0))
        gross_mass = _apply_wastage(mass, wastage)
        evidence = _evidence(item)
        sources = _source_ids(item, item_id)
        shape = str(item.get("shape_or_function", "bar group"))
        lines.append(BOQLine(
            item_id=item_id,
            work_section=str(item.get("work_section", "Reinforcement")),
            description=f"{designation} {shape} — {item.get('member_type', 'structural member')}",
            quantity=mass,
            unit="kg",
            measurement_basis=(
                f"{count} bars × {cut_length:g} m cut length; "
                f"{mass_per_m:g} kg/m nominal mass basis; total length {total_length:g} m"
            ),
            evidence_status=evidence,
            source_element_ids=sources,
            activity_ids=_activity_ids(item),
            activity_allocations=_activity_allocations(item),
            notes=(
                "Cut length must come from the structural detailing/bar-bending schedule. "
                "ASTER does not infer bends, hooks, laps, anchorage, couplers or cutting optimisation.",
            ),
        ))
        materials.add(
            f"reinforcement:{designation}",
            f"Reinforcement steel {designation}",
            mass, "kg", gross_mass, "kg",
            f"Explicit bar count × detailed cut length; {wastage:g}% procurement allowance",
            evidence, item_id,
        )

    for index, item in enumerate(raw.get("formwork", [])):
        item_id = str(item.get("item_id", f"formwork-{index + 1}"))
        area = float(item["area_m2"])
        if area <= 0:
            raise ValueError(f"{item_id}: formwork area must be positive")
        evidence = _evidence(item)
        lines.append(BOQLine(
            item_id=item_id,
            work_section=str(item.get("work_section", "Formwork and temporary works")),
            description=str(item.get("description", "Formwork contact area")),
            quantity=area,
            unit="m²",
            measurement_basis=str(item.get("measurement_basis", "Explicit model/drawing contact surface area")),
            evidence_status=evidence,
            source_element_ids=_source_ids(item, item_id),
            activity_ids=_activity_ids(item),
            activity_allocations=_activity_allocations(item),
            notes=("Quantity is contact area, not a purchase quantity for reusable formwork panels or timber.",),
        ))

    for index, item in enumerate(raw.get("blockwork", [])):
        item_id = str(item.get("item_id", f"blockwork-{index + 1}"))
        length = float(item["wall_length_m"])
        height = float(item["wall_height_m"])
        thickness = float(item["wall_thickness_m"])
        opening_area = float(item.get("opening_area_m2", 0))
        block_length = float(item["block_length_m"])
        block_height = float(item["block_height_m"])
        block_thickness = float(item["block_thickness_m"])
        joint_h = float(item.get("horizontal_joint_m", 0.01))
        joint_v = float(item.get("vertical_joint_m", 0.01))
        wastage = float(item.get("block_wastage_percent", 5))
        mortar_wastage = float(item.get("mortar_wastage_percent", 5))
        if min(length, height, thickness, block_length, block_height, block_thickness) <= 0:
            raise ValueError(f"{item_id}: wall and block dimensions must be positive")
        if block_thickness > thickness:
            raise ValueError(f"{item_id}: block thickness cannot exceed wall thickness")
        net_area = length * height - opening_area
        if net_area <= 0 or opening_area < 0:
            raise ValueError(f"{item_id}: opening area must be non-negative and smaller than gross wall area")
        if joint_h < 0 or joint_v < 0:
            raise ValueError(f"{item_id}: joint thickness cannot be negative")
        module_area = (block_length + joint_v) * (block_height + joint_h)
        physical_area = block_length * block_height
        net_count = ceil(net_area / module_area)
        purchase_count = int(ceil(_apply_wastage(net_count, wastage) - 1e-12))
        gross_wall_volume = net_area * thickness
        block_envelope_volume = min(net_count * physical_area * block_thickness, gross_wall_volume)
        mortar_volume = max(0.0, gross_wall_volume - block_envelope_volume)
        mortar_with_waste = _apply_wastage(mortar_volume, mortar_wastage)
        evidence = _evidence(item)
        sources = _source_ids(item, item_id)
        lines.append(BOQLine(
            item_id=f"{item_id}:area",
            work_section=str(item.get("work_section", "Masonry")),
            description=str(item.get("description", "Block wall construction")),
            quantity=net_area,
            unit="m²",
            measurement_basis=f"Gross wall length × height less {opening_area:g} m² stated openings",
            evidence_status=evidence,
            source_element_ids=sources,
            activity_ids=_activity_ids(item),
            activity_allocations=_activity_allocations(item),
        ))
        lines.append(BOQLine(
            item_id=f"{item_id}:mortar",
            work_section="Masonry",
            description="Estimated mortar volume in joints",
            quantity=mortar_volume,
            unit="m³",
            measurement_basis="Net wall volume less external block envelope volume; joint dimensions and block thickness are explicit",
            evidence_status="estimated",
            source_element_ids=sources,
            activity_ids=_activity_ids(item),
            activity_allocations=_activity_allocations(item),
            notes=("Hollow cores are not assumed to be filled; special filled/block-reinforced cores require separate measurement.",),
        ))
        materials.add(
            f"masonry:block:{block_length:g}x{block_height:g}x{block_thickness:g}m",
            str(item.get("block_description", f"Masonry blocks {block_length:g}×{block_height:g}×{block_thickness:g} m")),
            float(net_count), "pcs", float(purchase_count), "pcs",
            f"Net area / block face module; {wastage:g}% procurement allowance",
            evidence, f"{item_id}:area",
        )
        mortar_mix_raw = item.get("mortar_mix")
        if mortar_mix_raw is not None:
            mortar_mix = MixSpecification.from_dict(mortar_mix_raw)
            if mortar_mix.coarse_aggregate_parts != 0:
                raise ValueError(f"{item_id}: mortar mix coarse_aggregate ratio must be zero")
            _add_mix_materials(
                materials, item_id=f"{item_id}:mortar", wet_volume_m3=mortar_volume,
                mix=mortar_mix, evidence_status=evidence,
                material_prefix="mortar", description_prefix="Masonry mortar",
            )
        else:
            lines[-1] = BOQLine(
                item_id=f"{item_id}:mortar",
                work_section="Masonry",
                description="Estimated mortar volume in joints — constituent mix not specified",
                quantity=mortar_volume,
                unit="m³",
                measurement_basis="Net wall volume less external block envelope volume",
                evidence_status="estimated",
                source_element_ids=sources,
                activity_ids=_activity_ids(item),
                activity_allocations=_activity_allocations(item),
                notes=("Specify a project-approved mortar mix before cement and sand procurement quantities can be calculated.",),
            )

    for index, item in enumerate(raw.get("excavations", [])):
        item_id = str(item.get("item_id", f"excavation-{index + 1}"))
        length, width, depth = (
            float(item["length_m"]), float(item["width_m"]), float(item["depth_m"])
        )
        overbreak = float(item.get("overbreak_percent", 0))
        if min(length, width, depth) <= 0:
            raise ValueError(f"{item_id}: excavation dimensions must be positive")
        volume = length * width * depth
        gross_volume = _apply_wastage(volume, overbreak)
        evidence = _evidence(item)
        lines.append(BOQLine(
            item_id=item_id,
            work_section=str(item.get("work_section", "Earthworks")),
            description=str(item.get("description", "Excavate to stated dimensions")),
            quantity=volume,
            unit="m³",
            measurement_basis=f"Rectangular prism {length:g} × {width:g} × {depth:g} m",
            evidence_status=evidence,
            source_element_ids=_source_ids(item, item_id),
            activity_ids=_activity_ids(item),
            activity_allocations=_activity_allocations(item),
            notes=(f"Overbreak allowance {overbreak:g}% is reported separately in gross excavation volume.",),
        ))
        materials.add(
            "earthworks:excavated_material",
            "Excavated material (bank volume)",
            volume, "m³", gross_volume, "m³",
            f"Bank excavation volume; {overbreak:g}% optional overbreak/disposal allowance",
            evidence, item_id,
        )

    for index, item in enumerate(raw.get("placed_fill", [])):
        item_id = str(item.get("item_id", f"fill-{index + 1}"))
        volume = float(item["placed_volume_m3"])
        if volume <= 0:
            raise ValueError(f"{item_id}: placed fill volume must be positive")
        evidence = _evidence(item)
        lines.append(BOQLine(
            item_id=item_id,
            work_section=str(item.get("work_section", "Earthworks")),
            description=str(item.get("description", "Place and compact specified fill")),
            quantity=volume,
            unit="m³",
            measurement_basis="Explicit placed/compacted volume supplied to ASTER",
            evidence_status=evidence,
            source_element_ids=_source_ids(item, item_id),
            activity_ids=_activity_ids(item),
            activity_allocations=_activity_allocations(item),
            notes=("Loose delivery volume, bulking, shrinkage and compaction conversion require project-specific material/test inputs and are not inferred.",),
        ))
        materials.add(
            "earthworks:placed_fill",
            str(item.get("material_description", "Specified fill material")),
            volume, "m³", volume, "m³",
            "Explicit placed/compacted volume; loose-volume conversion not supplied",
            evidence, item_id,
        )

    limitations = (
        "The BOQ is unpriced. No labour rates, material rates, equipment rates, taxes or currency are inserted.",
    "3D-printing constituent quantities are only calculated when an identified printer profile and project-qualified mix composition per cubic metre are supplied; no printable recipe is inferred.",
        "Quantities are only as reliable as their source geometry, dimensions, units and evidence status.",
        "Concrete mix material quantities are arithmetic estimates from user-supplied volumetric ratios, dry-volume factor, cement bulk density, bag mass and optional water/cement ratio. They are not concrete mix designs or proof of strength, workability or durability.",
        "Aggregate moisture/bulking corrections, batching tolerances, transport loss and site-specific mix qualification are not inferred.",
        "Reinforcement quantities use explicit bar spacing and effective lengths with nominal d²/162 kg/m mass. Laps, hooks, anchorage, bends, couplers, chairs and cutting optimisation require a detailed bar schedule.",
        "Blockwork mortar is a geometric joint-volume estimate. Hollow block cores are not assumed to be filled; reinforced/grouted cores require separate items.",
        "Excavation is a rectangular-prism bank volume. Batter slopes, working space, shoring, groundwater, swell and haul conversion require explicit project data.",
        "Placed fill is a compacted/placed volume. Loose delivery conversion and compaction acceptance require project-specific material and test inputs.",
        "This module measures quantities; it does not design foundations, members, reinforcement, mix proportions or select a structural system.",
    )
    return QuantityTakeoffReport(
        status="available" if lines else "empty",
        lines=tuple(lines),
        materials=materials.report(),
        currency=None,
        prices_included=False,
        limitations=limitations,
    )


def link_takeoff_to_schedule(
    takeoff: QuantityTakeoffReport,
    schedule: Project4DSchedule,
) -> tuple[ActivityMaterialLink, ...]:
    """Link BOQ and materials to Gantt activities, applying only explicit fractions.

    `activity_ids` links an item for inspection. `activity_allocations` may
    assign an explicit fraction of that BOQ item to one or more activity IDs.
    Allocations across all activities for an item may not exceed 100 percent.
    If only an element-ID match exists, the link is a project-total reference;
    no per-stage quantity is fabricated.
    """
    links: list[ActivityMaterialLink] = []
    for event in schedule.events:
        explicit = tuple(
            line for line in takeoff.lines
            if event.event_id in line.activity_ids
        )
        fallback = tuple(
            line for line in takeoff.lines
            if event.element_id in line.source_element_ids and line not in explicit
        )
        matched = explicit or fallback
        if not matched:
            continue

        allocated_boq: list[AllocatedQuantity] = []
        allocated_materials: list[AllocatedMaterialQuantity] = []
        allocated_line_ids: set[str] = set()
        linked_material_ids: set[str] = set()

        for line in matched:
            fraction = next(
                (item.fraction for item in line.activity_allocations if item.activity_id == event.event_id),
                None,
            )
            if fraction is None:
                continue
            allocated_line_ids.add(line.item_id)
            allocated_boq.append(AllocatedQuantity(
                item_id=line.item_id,
                quantity=line.quantity * fraction,
                unit=line.unit,
                fraction=fraction,
                basis=f"{fraction:.6g} of the BOQ item explicitly allocated to {event.event_id}",
            ))

            for material in takeoff.materials:
                source_quantity = (material.source_quantities or {}).get(line.item_id)
                if source_quantity is None:
                    continue
                source_procurement = (material.source_procurement_quantities or {}).get(line.item_id, 0.0)
                allocated_materials.append(AllocatedMaterialQuantity(
                    material_id=material.material_id,
                    description=material.description,
                    quantity=source_quantity * fraction,
                    unit=material.unit,
                    procurement_quantity=source_procurement * fraction,
                    procurement_unit=material.procurement_unit,
                    basis=f"{fraction:.6g} of source-item material quantity explicitly allocated to {event.event_id}",
                ))
                linked_material_ids.add(material.material_id)

        # Project-total references remain available even when no allocation was
        # supplied. Allocated quantities are shown only for items with explicit
        # fractions; totals are never repeated and presented as consumed twice.
        reference_materials = tuple(
            material for material in takeoff.materials
            if any(line.item_id in (material.source_item_ids or ()) for line in matched)
        )
        material_ids = tuple(sorted({item.material_id for item in reference_materials} | linked_material_ids))
        all_allocated = len(allocated_line_ids) == len(matched)
        scope = (
            "explicit_stage_allocations"
            if all_allocated
            else "partial_stage_allocations"
            if allocated_line_ids
            else "project_total_reference_only"
        )
        links.append(ActivityMaterialLink(
            activity_id=event.event_id,
            element_id=event.element_id,
            phase=event.phase,
            schedule_status=event.schedule_status,
            start_offset_hours=event.start_offset_hours,
            end_offset_hours=event.end_offset_hours,
            boq_item_ids=tuple(line.item_id for line in matched),
            material_ids=material_ids,
            link_basis="explicit_activity_id" if explicit else "element_id_exact_match",
            quantity_scope=scope,
            allocated_boq_quantities=tuple(allocated_boq),
            allocated_material_quantities=tuple(allocated_materials),
        ))
    return tuple(links)
