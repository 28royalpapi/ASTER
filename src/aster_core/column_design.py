"""Preliminary reinforced-concrete column design checks for BS 8110-1:1997.

This is an explicitly bounded member-design engine, not a whole-frame analysis
solver or a construction approval system. It accepts design actions (N, Mx, My)
from a separately verified structural analysis/load-take-down process.

Implemented in this first increment:
- BS 8110 short braced axial-column equations 38/39;
- effective-length and short/slender classification in both axes;
- nominal minimum eccentricity;
- the braced-slender additional-moment approximation with K supplied/conservatively
  fixed at 1.0;
- uniaxial rectangular-section strain compatibility using the BS 8110 design
  stress-block assumptions;
- longitudinal bar selection and column-link containment/detailing checks.

Not implemented in this increment:
- global frame analysis and load combinations;
- unbraced/sway slender-column second-order analysis;
- biaxial section interaction;
- column shear design, joint shear, seismic confinement, fire, robustness,
  lap-zone local confinement, circular/polygonal sections, or anchorage/lap
  calculations. Those cases are explicitly flagged rather than passed.

Engineering reference basis: BS 8110-1:1997 clauses 3.8.1, 3.8.2, 3.8.3,
3.8.4 and 3.12.5–3.12.7. Code text is not reproduced here; equations are
implemented as calculation logic with source/edition provenance.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import ceil, floor, pi
from typing import Any, Literal


BS8110_STANDARD = "BS 8110-1:1997"
BS8110_REFERENCE = {
    "standard": BS8110_STANDARD,
    "clauses": {
        "braced_unbraced": "3.8.1.5",
        "effective_height": "3.8.1.6",
        "short_slender_classification": "3.8.1.3",
        "minimum_eccentricity": "3.8.2.4",
        "braced_slender_additional_moment": "3.8.3.1",
        "short_column_axial_equations": "3.8.4.3 and 3.8.4.4",
        "section_resistance": "3.8.4.1 and 3.4.4",
        "minimum_reinforcement": "3.12.5",
        "maximum_column_reinforcement": "3.12.6.2",
        "link_diameter_and_pitch": "3.12.7.1",
        "link_arrangement": "3.12.7.2",
    },
}


@dataclass(frozen=True)
class ColumnDesignRequest:
    """Design actions and verified project inputs for a rectangular RC column.

    Moments are supplied as design envelopes from an upstream frame analysis.
    Effective-length factors are not guessed: they must be supplied from the
    selected code route and verified end-restraint/bracing model.
    """

    column_mark: str
    width_x_mm: float
    depth_y_mm: float
    clear_height_x_mm: float
    clear_height_y_mm: float
    effective_length_factor_x: float
    effective_length_factor_y: float
    braced_x: bool
    braced_y: bool
    design_axial_load_kN: float
    design_moment_x_kNm: float
    design_moment_y_kNm: float
    concrete_cube_strength_mpa: float
    longitudinal_steel_yield_mpa: float
    longitudinal_steel_product_standard: str
    longitudinal_steel_grade_label: str
    link_steel_yield_mpa: float
    link_steel_product_standard: str
    link_steel_grade_label: str
    clear_cover_to_links_mm: float
    maximum_aggregate_size_mm: float
    analysis_combination_id: str
    analysis_action_source: str
    design_basis: Literal[
        "nominal_eccentricity_only",
        "approximately_symmetric_beam_arrangement",
        "analysis_moment_envelope",
    ]
    beam_span_imbalance_ratio: float | None = None
    approximately_symmetrical_beams: bool = False
    uniformly_distributed_imposed_loads: bool = False
    # For a slender braced column, provide signed end moments in each slender
    # bending plane. M1 is signed (negative for double curvature); M2 is the
    # larger positive magnitude, with |M1| <= M2.
    end_moment_1_x_kNm: float | None = None
    end_moment_2_x_kNm: float | None = None
    end_moment_1_y_kNm: float | None = None
    end_moment_2_y_kNm: float | None = None
    vertically_cast: bool = True
    link_available_diameters_mm: tuple[float, ...] = (8.0, 10.0, 12.0)
    longitudinal_bar_prefix: str = "Y"
    link_bar_prefix: str = "Y"
    longitudinal_available_diameters_mm: tuple[float, ...] = (
        12.0, 16.0, 20.0, 25.0, 32.0
    )
    allowed_longitudinal_bar_counts: tuple[int, ...] = (4, 8)
    link_spacing_increment_mm: float = 25.0
    project_link_spacing_cap_mm: float | None = None
    slenderness_k_factor_x: float = 1.0
    slenderness_k_factor_y: float = 1.0

    def __post_init__(self) -> None:
        positive = {
            "width_x_mm": self.width_x_mm,
            "depth_y_mm": self.depth_y_mm,
            "clear_height_x_mm": self.clear_height_x_mm,
            "clear_height_y_mm": self.clear_height_y_mm,
            "effective_length_factor_x": self.effective_length_factor_x,
            "effective_length_factor_y": self.effective_length_factor_y,
            "design_axial_load_kN": self.design_axial_load_kN,
            "concrete_cube_strength_mpa": self.concrete_cube_strength_mpa,
            "longitudinal_steel_yield_mpa": self.longitudinal_steel_yield_mpa,
            "link_steel_yield_mpa": self.link_steel_yield_mpa,
            "clear_cover_to_links_mm": self.clear_cover_to_links_mm,
            "maximum_aggregate_size_mm": self.maximum_aggregate_size_mm,
            "link_spacing_increment_mm": self.link_spacing_increment_mm,
            "slenderness_k_factor_x": self.slenderness_k_factor_x,
            "slenderness_k_factor_y": self.slenderness_k_factor_y,
        }
        for name, value in positive.items():
            if value <= 0:
                raise ValueError(f"{name} must be greater than zero")
        if self.design_axial_load_kN <= 0:
            raise ValueError("This first column engine is limited to axial compression")
        if self.design_moment_x_kNm < 0 or self.design_moment_y_kNm < 0:
            raise ValueError(
                "Supply non-negative absolute design moment envelopes; retain sign "
                "and reversal information in the upstream analysis record."
            )
        if self.slenderness_k_factor_x > 1 or self.slenderness_k_factor_y > 1:
            raise ValueError("The BS 8110 braced-column K factor must not exceed 1.0")
        if not self.column_mark.strip():
            raise ValueError("column_mark is required")
        if not self.analysis_combination_id.strip():
            raise ValueError("analysis_combination_id is required")
        if not self.analysis_action_source.strip():
            raise ValueError("analysis_action_source is required")
        if max(self.width_x_mm, self.depth_y_mm) / min(self.width_x_mm, self.depth_y_mm) > 4.0:
            raise ValueError(
                "This BS 8110 column implementation is limited to sections with the longer dimension no more than four times the shorter dimension"
            )
        if self.design_basis == "approximately_symmetric_beam_arrangement":
            if not self.approximately_symmetrical_beams:
                raise ValueError(
                    "Equation 39 requires the approximately symmetrical beam-arrangement condition"
                )
            if not self.uniformly_distributed_imposed_loads:
                raise ValueError(
                    "Equation 39 requires beams designed for uniformly distributed imposed loads"
                )
            if self.beam_span_imbalance_ratio is None:
                raise ValueError("beam_span_imbalance_ratio is required for Equation 39")
            if self.beam_span_imbalance_ratio < 0 or self.beam_span_imbalance_ratio > 0.15:
                raise ValueError(
                    "Equation 39 is not selected: beam spans must differ by no more than 15% of the longer span"
                )
        if self.design_basis == "nominal_eccentricity_only":
            if self.design_moment_x_kNm > 1e-9 or self.design_moment_y_kNm > 1e-9:
                raise ValueError(
                    "Nominal-eccentricity-only design cannot be used with applied moment envelopes"
                )
        if self.design_basis == "analysis_moment_envelope":
            if self.design_moment_x_kNm <= 1e-9 and self.design_moment_y_kNm <= 1e-9:
                raise ValueError(
                    "Analysis-moment design requires a non-zero moment envelope"
                )
        for axis, m1, m2 in (
            ("x", self.end_moment_1_x_kNm, self.end_moment_2_x_kNm),
            ("y", self.end_moment_1_y_kNm, self.end_moment_2_y_kNm),
        ):
            # The actual slender classification is calculated from effective
            # length below. Here we validate any supplied end-moment pair.
            if (m1 is None) != (m2 is None):
                raise ValueError(f"End moments M1 and M2 must both be supplied for axis {axis}")
            if m1 is not None and m2 is not None:
                if m2 < 0 or abs(m1) > m2:
                    raise ValueError(
                        f"Axis {axis} end moments require M2 positive and |M1| <= M2"
                    )
        if self.design_basis == "approximately_symmetric_beam_arrangement" and (
            self.design_moment_x_kNm > 1e-9 or self.design_moment_y_kNm > 1e-9
        ):
            raise ValueError(
                "Equation 39 is a simplified short braced axial-load route; use the analysis_moment_envelope route when significant applied moments exist"
            )
        if not self.longitudinal_bar_prefix.strip() or not self.link_bar_prefix.strip():
            raise ValueError("Longitudinal and link bar notation prefixes must be non-empty")
        if not self.longitudinal_available_diameters_mm:
            raise ValueError("At least one longitudinal bar diameter must be available")
        if not self.link_available_diameters_mm:
            raise ValueError("At least one link diameter must be available")
        if any(d < 12 for d in self.longitudinal_available_diameters_mm):
            raise ValueError("BS 8110 rectangular column longitudinal bars are not below 12 mm")
        if any(n not in {4, 8} for n in self.allowed_longitudinal_bar_counts):
            raise ValueError("This increment supports 4-bar and 8-bar perimeter layouts only")


@dataclass(frozen=True)
class ColumnBar:
    x_mm: float
    y_mm: float
    diameter_mm: float
    area_mm2: float
    mark: str


@dataclass(frozen=True)
class ColumnLinkDesign:
    designation: str
    diameter_mm: float
    spacing_mm: float
    code_minimum_diameter_mm: float
    code_maximum_spacing_mm: float
    project_spacing_cap_mm: float | None
    arrangement: str
    purpose: tuple[str, ...]
    notes: tuple[str, ...]


@dataclass(frozen=True)
class ColumnDesignResult:
    column_mark: str
    status: str
    design_standard: str
    method: str
    gross_area_mm2: float
    effective_length_x_mm: float
    effective_length_y_mm: float
    slenderness_x: float
    slenderness_y: float
    classification_x: str
    classification_y: str
    design_axial_load_kN: float
    applied_moment_x_kNm: float
    applied_moment_y_kNm: float
    minimum_moment_x_kNm: float
    minimum_moment_y_kNm: float
    additional_moment_x_kNm: float
    additional_moment_y_kNm: float
    design_moment_axis: str | None
    design_moment_kNm: float
    required_steel_area_mm2: float | None
    minimum_steel_area_mm2: float
    maximum_steel_area_mm2: float
    provided_steel_area_mm2: float | None
    reinforcement_ratio_percent: float | None
    longitudinal_bar_count: int | None
    longitudinal_bar_diameter_mm: float | None
    longitudinal_bar_designation: str | None
    bars: tuple[ColumnBar, ...]
    column_links: ColumnLinkDesign | None
    axial_capacity_kN: float | None
    moment_capacity_kNm: float | None
    utilisation_ratio: float | None
    shear_design_status: str
    unsupported_reasons: tuple[str, ...]
    calculation_steps: tuple[str, ...]
    engineering_warnings: tuple[str, ...]
    professional_review_required: bool = True
    issue_for_construction: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _bar_area(diameter_mm: float) -> float:
    return pi * diameter_mm**2 / 4.0


def _bar_positions(
    *,
    width_mm: float,
    depth_mm: float,
    edge_offset_mm: float,
    count: int,
) -> tuple[tuple[float, float], ...]:
    """Symmetric rectangular perimeter layouts, measured from section faces."""
    x0 = edge_offset_mm
    x1 = width_mm - edge_offset_mm
    y0 = edge_offset_mm
    y1 = depth_mm - edge_offset_mm
    corners = ((x0, y0), (x1, y0), (x0, y1), (x1, y1))
    if count == 4:
        return corners
    if count == 8:
        return corners + (
            (width_mm / 2.0, y0),
            (width_mm / 2.0, y1),
            (x0, depth_mm / 2.0),
            (x1, depth_mm / 2.0),
        )
    raise ValueError(f"Unsupported bar layout count: {count}")


def _layout_spacing_ok(
    positions: tuple[tuple[float, float], ...],
    *,
    diameter_mm: float,
    maximum_aggregate_size_mm: float,
) -> bool:
    minimum_clear = maximum_aggregate_size_mm + 5.0
    for i, (x1, y1) in enumerate(positions):
        for x2, y2 in positions[i + 1 :]:
            centre_distance = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
            if centre_distance - diameter_mm < minimum_clear - 1e-9:
                return False
    return True


def _link_design(
    request: ColumnDesignRequest,
    *,
    longitudinal_diameter_mm: float,
    longitudinal_bar_count: int = 4,
) -> ColumnLinkDesign | None:
    minimum_diameter = max(6.0, longitudinal_diameter_mm / 4.0)
    valid_links = sorted(
        d for d in request.link_available_diameters_mm if d >= minimum_diameter
    )
    if not valid_links:
        return None
    link_diameter = valid_links[0]
    code_spacing_limit = 12.0 * longitudinal_diameter_mm
    spacing_limit = code_spacing_limit
    notes: list[str] = [
        "BS 8110 Clause 3.12.7.1 containment pitch limit is 12 times the smallest longitudinal compression-bar diameter.",
        "The link-diameter minimum is the greater of 6 mm and one-quarter of the largest compression-bar diameter.",
        "This is the compression-bar containment/detailing check; column shear design is not included in this engine increment.",
    ]
    if request.project_link_spacing_cap_mm is not None:
        spacing_limit = min(spacing_limit, request.project_link_spacing_cap_mm)
        notes.append(
            "A separate project/detailing spacing cap was also applied; it is not labelled as a BS 8110 Clause 3.12.7.1 requirement."
        )
    spacing = floor(spacing_limit / request.link_spacing_increment_mm) * request.link_spacing_increment_mm
    if spacing <= 0:
        return None
    arrangement = (
        "closed rectangular perimeter link restraining all four corner bars"
        if longitudinal_bar_count == 4
        else "closed rectangular perimeter link plus designed crossties restraining intermediate face bars; verify the 135-degree hook and 150 mm restraint rules on the cage drawing"
    )
    return ColumnLinkDesign(
        designation=f"{request.link_bar_prefix}{link_diameter:g}",
        diameter_mm=link_diameter,
        spacing_mm=spacing,
        code_minimum_diameter_mm=minimum_diameter,
        code_maximum_spacing_mm=code_spacing_limit,
        project_spacing_cap_mm=request.project_link_spacing_cap_mm,
        arrangement=arrangement,
        purpose=(
            "laterally restrain longitudinal compression bars against buckling",
            "confine the concrete core",
            "maintain the designed longitudinal-bar cage geometry during concreting",
        ),
        notes=tuple(notes),
    )


def _axial_capacity(
    *,
    gross_area_mm2: float,
    steel_area_mm2: float,
    fcu_mpa: float,
    fy_mpa: float,
    equation: Literal["38", "39"],
) -> float:
    """Return BS 8110 simplified axial resistance in N."""
    if equation == "38":
        concrete_factor, steel_factor = 0.40, 0.80
    else:
        concrete_factor, steel_factor = 0.35, 0.70
    net_concrete_area = gross_area_mm2 - steel_area_mm2
    return (
        concrete_factor * fcu_mpa * net_concrete_area
        + steel_factor * fy_mpa * steel_area_mm2
    )


def _section_response(
    neutral_axis_depth_mm: float,
    *,
    width_mm: float,
    depth_mm: float,
    fcu_mpa: float,
    fy_mpa: float,
    bars: tuple[ColumnBar, ...],
    bending_axis: Literal["x", "y"],
) -> tuple[float, float]:
    """Return internal axial compression (N) and moment (Nmm).

    Plane-section strain compatibility is used with an extreme concrete
    compression strain of 0.0035, a 0.45*fcu rectangular block of depth 0.9*x,
    and an elastic-perfectly-plastic reinforcing-steel design law capped at
    0.87*fy. The steel force is corrected for concrete displaced inside the
    compression block.
    """
    if neutral_axis_depth_mm <= 0:
        raise ValueError("Neutral-axis depth must be positive")
    if bending_axis == "x":
        breadth = width_mm
        depth = depth_mm
        coordinates = [bar.y_mm for bar in bars]
        centroid = depth / 2.0
    else:
        breadth = depth_mm
        depth = width_mm
        coordinates = [bar.x_mm for bar in bars]
        centroid = depth / 2.0

    block_depth = min(0.9 * neutral_axis_depth_mm, depth)
    concrete_force = 0.45 * fcu_mpa * breadth * block_depth
    axial_force = concrete_force
    moment = concrete_force * (centroid - block_depth / 2.0)
    steel_design_yield = 0.87 * fy_mpa
    steel_modulus = 200_000.0

    for bar, coordinate in zip(bars, coordinates):
        strain = 0.0035 * (
            neutral_axis_depth_mm - coordinate
        ) / neutral_axis_depth_mm
        steel_stress = max(
            -steel_design_yield,
            min(steel_design_yield, steel_modulus * strain),
        )
        net_steel_stress = steel_stress
        if coordinate <= block_depth:
            net_steel_stress -= 0.45 * fcu_mpa
        force = net_steel_stress * bar.area_mm2
        axial_force += force
        moment += force * (centroid - coordinate)
    return axial_force, abs(moment)


def _moment_capacity_at_axial_load(
    *,
    design_axial_load_n: float,
    width_mm: float,
    depth_mm: float,
    fcu_mpa: float,
    fy_mpa: float,
    bars: tuple[ColumnBar, ...],
    bending_axis: Literal["x", "y"],
) -> float | None:
    """Solve the neutral-axis depth for a specified axial load by bisection."""
    low, high = 0.001, 1_000_000.0
    n_low, _ = _section_response(
        low, width_mm=width_mm, depth_mm=depth_mm, fcu_mpa=fcu_mpa,
        fy_mpa=fy_mpa, bars=bars, bending_axis=bending_axis
    )
    n_high, _ = _section_response(
        high, width_mm=width_mm, depth_mm=depth_mm, fcu_mpa=fcu_mpa,
        fy_mpa=fy_mpa, bars=bars, bending_axis=bending_axis
    )
    if design_axial_load_n < n_low or design_axial_load_n > n_high:
        return None
    for _ in range(120):
        middle = (low + high) / 2.0
        n_middle, _ = _section_response(
            middle, width_mm=width_mm, depth_mm=depth_mm, fcu_mpa=fcu_mpa,
            fy_mpa=fy_mpa, bars=bars, bending_axis=bending_axis
        )
        if n_middle < design_axial_load_n:
            low = middle
        else:
            high = middle
    _, moment_nmm = _section_response(
        (low + high) / 2.0,
        width_mm=width_mm,
        depth_mm=depth_mm,
        fcu_mpa=fcu_mpa,
        fy_mpa=fy_mpa,
        bars=bars,
        bending_axis=bending_axis,
    )
    return moment_nmm


def _build_bar_candidates(request: ColumnDesignRequest) -> list[tuple[float, int, float, tuple[ColumnBar, ...]]]:
    candidates: list[tuple[float, int, float, tuple[ColumnBar, ...]]] = []
    for diameter in sorted(request.longitudinal_available_diameters_mm):
        link = _link_design(request, longitudinal_diameter_mm=diameter)
        if link is None:
            continue
        edge_offset = (
            request.clear_cover_to_links_mm
            + link.diameter_mm
            + diameter / 2.0
        )
        if edge_offset * 2 >= min(request.width_x_mm, request.depth_y_mm):
            continue
        for count in sorted(request.allowed_longitudinal_bar_counts):
            positions = _bar_positions(
                width_mm=request.width_x_mm,
                depth_mm=request.depth_y_mm,
                edge_offset_mm=edge_offset,
                count=count,
            )
            if not _layout_spacing_ok(
                positions,
                diameter_mm=diameter,
                maximum_aggregate_size_mm=request.maximum_aggregate_size_mm,
            ):
                continue
            area = _bar_area(diameter)
            bars = tuple(
                ColumnBar(
                    x_mm=x,
                    y_mm=y,
                    diameter_mm=diameter,
                    area_mm2=area,
                    mark=f"{request.column_mark}-L{i + 1}",
                )
                for i, (x, y) in enumerate(positions)
            )
            total_area = len(bars) * area
            candidates.append((total_area, len(bars), diameter, bars))
    return sorted(candidates, key=lambda item: (item[0], item[1], item[2]))


def design_rectangular_rc_column(request: ColumnDesignRequest) -> ColumnDesignResult:
    """Design/check a rectangular RC column within the stated BS 8110 scope."""
    width = request.width_x_mm
    depth = request.depth_y_mm
    gross_area = width * depth
    le_x = request.effective_length_factor_x * request.clear_height_x_mm
    le_y = request.effective_length_factor_y * request.clear_height_y_mm
    slenderness_x = le_x / depth
    slenderness_y = le_y / width
    limit_x = 15.0 if request.braced_x else 10.0
    limit_y = 15.0 if request.braced_y else 10.0
    class_x = "short" if slenderness_x < limit_x else "slender"
    class_y = "short" if slenderness_y < limit_y else "slender"
    minimum_steel = 0.004 * gross_area
    maximum_steel = (0.06 if request.vertically_cast else 0.08) * gross_area
    steps: list[str] = [
        f"Design basis: {BS8110_STANDARD}; analysis combination {request.analysis_combination_id}.",
        f"Design actions are supplied by: {request.analysis_action_source}. This module does not generate global frame actions.",
        f"Gross section area Ag = {width:.1f} × {depth:.1f} = {gross_area:.1f} mm².",
        f"Effective lengths: le,x = {le_x:.1f} mm; le,y = {le_y:.1f} mm.",
        f"Slenderness: le,x/depth = {slenderness_x:.3f} ({class_x}); le,y/width = {slenderness_y:.3f} ({class_y}).",
        f"Longitudinal steel limits: As,min = 0.004Ag = {minimum_steel:.1f} mm²; As,max = {maximum_steel:.1f} mm².",
    ]
    warnings = [
        "BS 8110-1:1997 is treated as an explicitly selected legacy design route, not as an automatic code for every Nigerian project.",
        "Material grade is taken from the project-specified reinforcement product and its certificate; the product standard is separate from the concrete member design standard.",
        "The result is a preliminary member calculation. Professional review, full code checks and coordinated structural drawings remain mandatory.",
    ]
    unsupported: list[str] = []
    if class_x == "slender" and not request.braced_x:
        unsupported.append(
            "Unbraced/slender direction x requires a validated global sway/P-Delta and BS 8110 unbraced-column design route."
        )
    if class_y == "slender" and not request.braced_y:
        unsupported.append(
            "Unbraced/slender direction y requires a validated global sway/P-Delta and BS 8110 unbraced-column design route."
        )

    if (class_x == "slender" or class_y == "slender") and request.design_basis in {
        "nominal_eccentricity_only",
        "approximately_symmetric_beam_arrangement",
    }:
        unsupported.append(
            "BS 8110 equations 38 and 39 are short-column routes. A slender column requires the analysis-moment design route and signed end moments."
        )
        return _unsupported_result(
            request, gross_area, le_x, le_y, slenderness_x, slenderness_y,
            class_x, class_y, minimum_steel, maximum_steel,
            request.design_moment_x_kNm, request.design_moment_y_kNm,
            0.0, 0.0, 0.0, 0.0, 0.0, 0.0, steps, warnings, unsupported
        )

    # Start from supplied analysis moment envelopes and impose nominal eccentricity.
    applied_mx = request.design_moment_x_kNm
    applied_my = request.design_moment_y_kNm
    minimum_mx = 0.0
    minimum_my = 0.0
    additional_mx = 0.0
    additional_my = 0.0

    # The simplified axial-column equations (38/39) already include their
    # nominal-eccentricity allowance. Apply the explicit minimum-moment check
    # for moment-designed or slender columns, but do not double-count it.
    simplified_axial_case = (
        class_x == "short"
        and class_y == "short"
        and applied_mx <= 1e-9
        and applied_my <= 1e-9
        and request.design_basis in {
            "nominal_eccentricity_only",
            "approximately_symmetric_beam_arrangement",
        }
    )
    active_axis: str | None
    if simplified_axial_case:
        active_axis = None
    else:
        active_axis = "x" if applied_mx >= applied_my else "y"
        if applied_mx <= 1e-9 and applied_my <= 1e-9 and (class_x == "slender" or class_y == "slender"):
            active_axis = "x" if class_x == "slender" else "y"
    if active_axis == "x":
        emin_x = min(0.05 * depth, 20.0)
        minimum_mx = request.design_axial_load_kN * emin_x / 1000.0
    elif active_axis == "y":
        emin_y = min(0.05 * width, 20.0)
        minimum_my = request.design_axial_load_kN * emin_y / 1000.0

    design_mx = max(applied_mx, minimum_mx)
    design_my = max(applied_my, minimum_my)

    # Braced slender member additional moment, with K=1.0 as the conservative
    # permitted simplification when no iterative axial correction is supplied.
    if class_x == "slender" and request.braced_x:
        m1 = request.end_moment_1_x_kNm
        m2 = request.end_moment_2_x_kNm
        if m1 is None or m2 is None:
            unsupported.append(
                "Braced-slender x design requires signed end moments M1 and M2 to apply BS 8110 Clause 3.8.3.2."
            )
        else:
            beta_a = (le_x / min(width, depth)) ** 2 / 2000.0
            au = beta_a * request.slenderness_k_factor_x * depth
            additional_mx = request.design_axial_load_kN * au / 1000.0
            mi = max(0.4 * m1 + 0.6 * m2, 0.4 * m2)
            n_e_min = request.design_axial_load_kN * min(0.05 * depth, 20.0) / 1000.0
            candidates = {
                "M2": m2,
                "Mi + Madd": mi + additional_mx,
                "M1 + Madd/2": m1 + additional_mx / 2.0,
                "Nemin": n_e_min,
            }
            design_mx = max(candidates.values())
            applied_mx = m2
            minimum_mx = n_e_min
            steps.append(
                f"Braced-slender x (BS 8110 3.8.3.1–3.8.3.2): "
                f"beta_a=(le/b')²/2000={beta_a:.5f}; au=beta_a·K·h={au:.2f} mm; "
                f"Madd=N·au={additional_mx:.2f} kN·m; "
                f"Mi=max(0.4M1+0.6M2,0.4M2)={mi:.2f} kN·m; "
                f"candidate moments={candidates}; governing MEd={design_mx:.2f} kN·m."
            )
    if class_y == "slender" and request.braced_y:
        m1 = request.end_moment_1_y_kNm
        m2 = request.end_moment_2_y_kNm
        if m1 is None or m2 is None:
            unsupported.append(
                "Braced-slender y design requires signed end moments M1 and M2 to apply BS 8110 Clause 3.8.3.2."
            )
        else:
            beta_a = (le_y / min(width, depth)) ** 2 / 2000.0
            au = beta_a * request.slenderness_k_factor_y * width
            additional_my = request.design_axial_load_kN * au / 1000.0
            mi = max(0.4 * m1 + 0.6 * m2, 0.4 * m2)
            n_e_min = request.design_axial_load_kN * min(0.05 * width, 20.0) / 1000.0
            candidates = {
                "M2": m2,
                "Mi + Madd": mi + additional_my,
                "M1 + Madd/2": m1 + additional_my / 2.0,
                "Nemin": n_e_min,
            }
            design_my = max(candidates.values())
            applied_my = m2
            minimum_my = n_e_min
            steps.append(
                f"Braced-slender y (BS 8110 3.8.3.1–3.8.3.2): "
                f"beta_a=(le/b')²/2000={beta_a:.5f}; au=beta_a·K·h={au:.2f} mm; "
                f"Madd=N·au={additional_my:.2f} kN·m; "
                f"Mi=max(0.4M1+0.6M2,0.4M2)={mi:.2f} kN·m; "
                f"candidate moments={candidates}; governing MEd={design_my:.2f} kN·m."
            )

    steps.append(
        f"Minimum eccentricity moments: Mmin,x={minimum_mx:.3f} kN·m; "
        f"Mmin,y={minimum_my:.3f} kN·m."
    )
    steps.append(
        f"Design moment envelopes after minimum eccentricity/second-order allowance: "
        f"Mx={design_mx:.3f} kN·m; My={design_my:.3f} kN·m."
    )

    if unsupported:
        return _unsupported_result(
            request, gross_area, le_x, le_y, slenderness_x, slenderness_y,
            class_x, class_y, minimum_steel, maximum_steel, applied_mx,
            applied_my, minimum_mx, minimum_my, additional_mx, additional_my,
            design_mx, design_my, steps, warnings, unsupported
        )

    candidates = _build_bar_candidates(request)
    if not candidates:
        unsupported.append(
            "No longitudinal bar layout satisfies the available diameters, cover, link size and aggregate-clearance inputs."
        )
        return _unsupported_result(
            request, gross_area, le_x, le_y, slenderness_x, slenderness_y,
            class_x, class_y, minimum_steel, maximum_steel, applied_mx,
            applied_my, minimum_mx, minimum_my, additional_mx, additional_my,
            design_mx, design_my, steps, warnings, unsupported
        )

    moment_axes = [axis for axis, value in (("x", design_mx), ("y", design_my)) if value > 1e-8]
    if len(moment_axes) > 1:
        unsupported.append(
            "Biaxial column interaction is not implemented in this increment. The column is not marked as passing."
        )
        return _unsupported_result(
            request, gross_area, le_x, le_y, slenderness_x, slenderness_y,
            class_x, class_y, minimum_steel, maximum_steel, applied_mx,
            applied_my, minimum_mx, minimum_my, additional_mx, additional_my,
            design_mx, design_my, steps, warnings, unsupported
        )

    selected: tuple[float, int, float, tuple[ColumnBar, ...]] | None = None
    required_area: float | None = None
    axial_capacity_n: float | None = None
    moment_capacity_kNm: float | None = None
    method = ""
    design_moment_axis: str | None = moment_axes[0] if moment_axes else None

    if not moment_axes and class_x == "short" and class_y == "short":
        if request.design_basis == "nominal_eccentricity_only":
            equation = "38"
            concrete_factor, steel_factor = 0.40, 0.80
            method = "BS8110_eq38_short_axial_nominal_eccentricity"
        elif request.design_basis == "approximately_symmetric_beam_arrangement":
            equation = "39"
            concrete_factor, steel_factor = 0.35, 0.70
            method = "BS8110_eq39_short_braced_symmetric_beam_arrangement"
        else:
            unsupported.append(
                "Short axial-only column requires an explicit valid BS 8110 simplified-load-case declaration or a non-zero analysis moment envelope."
            )
            return _unsupported_result(
                request, gross_area, le_x, le_y, slenderness_x, slenderness_y,
                class_x, class_y, minimum_steel, maximum_steel, applied_mx,
                applied_my, minimum_mx, minimum_my, additional_mx, additional_my,
                design_mx, design_my, steps, warnings, unsupported
            )
        fcu = request.concrete_cube_strength_mpa
        fy = request.longitudinal_steel_yield_mpa
        denom = steel_factor * fy - concrete_factor * fcu
        if denom <= 0:
            unsupported.append("Selected material strengths make the simplified axial equation denominator non-positive.")
            return _unsupported_result(
                request, gross_area, le_x, le_y, slenderness_x, maximum_steel,
                class_x, class_y, minimum_steel, maximum_steel, applied_mx,
                applied_my, minimum_mx, minimum_my, additional_mx, additional_my,
                design_mx, design_my, steps, warnings, unsupported
            )
        required_area = max(
            minimum_steel,
            (request.design_axial_load_kN * 1000.0 - concrete_factor * fcu * gross_area) / denom,
        )
        steps.append(
            f"BS 8110 equation {equation} (steel coefficient {steel_factor:.2f}): As,req=max(As,min, "
            f"(NEd-{concrete_factor:.2f}fcuAg)/({steel_factor:.2f}fy-{concrete_factor:.2f}fcu)) "
            f"= {required_area:.1f} mm²."
        )
        for candidate in candidates:
            area, count, diameter, bars = candidate
            designation = f"{count}{request.longitudinal_bar_prefix}{diameter:g}"
            if area < required_area:
                steps.append(
                    f"Trial {designation}: As,prov={area:.1f} mm² < As,req={required_area:.1f} mm²; reject."
                )
                continue
            if area > maximum_steel:
                steps.append(
                    f"Trial {designation}: As,prov={area:.1f} mm² > As,max={maximum_steel:.1f} mm²; reject."
                )
                continue
            capacity_n = _axial_capacity(
                gross_area_mm2=gross_area,
                steel_area_mm2=area,
                fcu_mpa=fcu,
                fy_mpa=fy,
                equation=equation,
            )
            if capacity_n >= request.design_axial_load_kN * 1000.0:
                steps.append(
                    f"Trial {designation}: N_Rd={capacity_n/1000.0:.2f} kN >= "
                    f"N_Ed={request.design_axial_load_kN:.2f} kN; selected."
                )
                selected = candidate
                axial_capacity_n = capacity_n
                break
            steps.append(
                f"Trial {designation}: N_Rd={capacity_n/1000.0:.2f} kN < "
                f"N_Ed={request.design_axial_load_kN:.2f} kN; reject."
            )
    else:
        method = "BS8110_uniaxial_rectangular_strain_compatibility"
        required_area = None
        if design_moment_axis is None:
            unsupported.append("A design moment axis could not be established.")
            return _unsupported_result(
                request, gross_area, le_x, le_y, slenderness_x, slenderness_y,
                class_x, class_y, minimum_steel, maximum_steel, applied_mx,
                applied_my, minimum_mx, minimum_my, additional_mx, additional_my,
                design_mx, design_my, steps, warnings, unsupported
            )
        depth_axis = design_moment_axis
        for candidate in candidates:
            area, count, diameter, bars = candidate
            if area < minimum_steel or area > maximum_steel:
                continue
            moment_nmm = _moment_capacity_at_axial_load(
                design_axial_load_n=request.design_axial_load_kN * 1000.0,
                width_mm=width,
                depth_mm=depth,
                fcu_mpa=request.concrete_cube_strength_mpa,
                fy_mpa=request.longitudinal_steel_yield_mpa,
                bars=bars,
                bending_axis=depth_axis,  # x bending uses y-depth; y bending uses x-depth
            )
            if moment_nmm is None:
                continue
            capacity_kNm = moment_nmm / 1e6
            demand = design_mx if depth_axis == "x" else design_my
            if capacity_kNm >= demand:
                steps.append(
                    f"Trial {count}{request.longitudinal_bar_prefix}{diameter:g}: section analysis at N_Ed gives "
                    f"M_Rd={capacity_kNm:.2f} kN·m >= M_Ed={demand:.2f} kN·m; selected."
                )
                selected = candidate
                moment_capacity_kNm = capacity_kNm
                break
            steps.append(
                f"Trial {count}T{diameter:g}: section analysis at N_Ed gives "
                f"M_Rd={capacity_kNm:.2f} kN·m < M_Ed={demand:.2f} kN·m; reject."
            )

    if selected is None:
        unsupported.append(
            "No available bar arrangement within the 6% vertically-cast column limit satisfies the current axial/moment demand. Revise section, load path or validated design method."
        )
        return _unsupported_result(
            request, gross_area, le_x, le_y, slenderness_x, slenderness_y,
            class_x, class_y, minimum_steel, maximum_steel, applied_mx,
            applied_my, minimum_mx, minimum_my, additional_mx, additional_my,
            design_mx, design_my, steps, warnings, unsupported
        )

    provided_area, bar_count, bar_diameter, bars = selected
    link_design = _link_design(
        request,
        longitudinal_diameter_mm=bar_diameter,
        longitudinal_bar_count=bar_count,
    )
    if link_design is None:
        unsupported.append("No available link product meets the BS 8110 minimum link diameter.")
        return _unsupported_result(
            request, gross_area, le_x, le_y, slenderness_x, slenderness_y,
            class_x, class_y, minimum_steel, maximum_steel, applied_mx,
            applied_my, minimum_mx, minimum_my, additional_mx, additional_my,
            design_mx, design_my, steps, warnings, unsupported
        )

    ratio = 100.0 * provided_area / gross_area
    if not minimum_steel <= provided_area <= maximum_steel:
        unsupported.append("Provided longitudinal steel is outside the BS 8110 column percentage limits.")
    steps.extend([
        f"Selected longitudinal reinforcement: {bar_count}{request.longitudinal_bar_prefix}{bar_diameter:g}; "
        f"As,prov={provided_area:.1f} mm² ({ratio:.3f}% Ag).",
        f"Link minimum diameter=max(6, 0.25×{bar_diameter:g})="
        f"{link_design.code_minimum_diameter_mm:.1f} mm; selected {link_design.designation}.",
        f"Link spacing limit=min(12×{bar_diameter:g}, project cap if supplied)="
        f"{min(link_design.code_maximum_spacing_mm, request.project_link_spacing_cap_mm) if request.project_link_spacing_cap_mm else link_design.code_maximum_spacing_mm:.1f} mm; "
        f"selected {link_design.spacing_mm:.1f} mm c/c.",
    ])

    if method.startswith("BS8110_eq"):
        utilisation = request.design_axial_load_kN / (axial_capacity_n / 1000.0)
        steps.append(
            f"Axial resistance check: N_Rd={axial_capacity_n/1000.0:.2f} kN "
            f"≥ N_Ed={request.design_axial_load_kN:.2f} kN; utilisation={utilisation:.3f}."
        )
    else:
        demand = design_mx if design_moment_axis == "x" else design_my
        utilisation = demand / moment_capacity_kNm if moment_capacity_kNm else None
        steps.append(
            f"Uniaxial section resistance: M_Rd={moment_capacity_kNm:.2f} kN·m "
            f"≥ M_Ed={demand:.2f} kN·m at N_Ed={request.design_axial_load_kN:.2f} kN; "
            f"utilisation={utilisation:.3f}. Discrete bar layouts were searched; "
            f"a continuous interpolated As,req is not reported by this solver version."
        )

    warnings.extend([
        "Column shear resistance and shear-link design have not been calculated. The links shown are for longitudinal compression-bar containment and core confinement only.",
        "The 150 mm restrained-bar distance and 135° link-hook arrangement must be checked against the actual cage geometry and crosstie shop drawing; this first increment supplies a conceptual arrangement, not a fabrication-ready link drawing.",
        "Lap/splice zones, anchorage, beam-column joint shear, seismic confinement and robustness ties require separate validated checks.",
        "If the project specifies NIS 117:2024 Grade 420 reinforcement with a BS 8110 design basis, the combination of material product standard and legacy design route must be confirmed by the responsible engineer; the engine uses the supplied fy and does not infer equivalence.",
    ])
    status = (
        "preliminary_member_check_pass_engineering_review_required"
        if not unsupported
        else "unsupported_or_failed_check"
    )
    return ColumnDesignResult(
        column_mark=request.column_mark,
        status=status,
        design_standard=BS8110_STANDARD,
        method=method,
        gross_area_mm2=gross_area,
        effective_length_x_mm=le_x,
        effective_length_y_mm=le_y,
        slenderness_x=slenderness_x,
        slenderness_y=slenderness_y,
        classification_x=class_x,
        classification_y=class_y,
        design_axial_load_kN=request.design_axial_load_kN,
        applied_moment_x_kNm=applied_mx,
        applied_moment_y_kNm=applied_my,
        minimum_moment_x_kNm=minimum_mx,
        minimum_moment_y_kNm=minimum_my,
        additional_moment_x_kNm=additional_mx,
        additional_moment_y_kNm=additional_my,
        design_moment_axis=design_moment_axis,
        design_moment_kNm=design_mx if design_moment_axis == "x" else design_my if design_moment_axis == "y" else 0.0,
        required_steel_area_mm2=required_area,
        minimum_steel_area_mm2=minimum_steel,
        maximum_steel_area_mm2=maximum_steel,
        provided_steel_area_mm2=provided_area,
        reinforcement_ratio_percent=ratio,
        longitudinal_bar_count=bar_count,
        longitudinal_bar_diameter_mm=bar_diameter,
        longitudinal_bar_designation=f"{bar_count}{request.longitudinal_bar_prefix}{bar_diameter:g}",
        bars=bars,
        column_links=link_design,
        axial_capacity_kN=(axial_capacity_n / 1000.0) if axial_capacity_n is not None else None,
        moment_capacity_kNm=moment_capacity_kNm,
        utilisation_ratio=utilisation,
        shear_design_status="not_evaluated",
        unsupported_reasons=tuple(unsupported),
        calculation_steps=tuple(steps),
        engineering_warnings=tuple(warnings),
    )


def _unsupported_result(
    request: ColumnDesignRequest,
    gross_area: float,
    le_x: float,
    le_y: float,
    slenderness_x: float,
    slenderness_y: float,
    class_x: str,
    class_y: str,
    minimum_steel: float,
    maximum_steel: float,
    applied_mx: float,
    applied_my: float,
    minimum_mx: float,
    minimum_my: float,
    additional_mx: float,
    additional_my: float,
    design_mx: float,
    design_my: float,
    steps: list[str],
    warnings: list[str],
    unsupported: list[str],
) -> ColumnDesignResult:
    return ColumnDesignResult(
        column_mark=request.column_mark,
        status="not_supported_requires_additional_engineering",
        design_standard=BS8110_STANDARD,
        method="not_completed",
        gross_area_mm2=gross_area,
        effective_length_x_mm=le_x,
        effective_length_y_mm=le_y,
        slenderness_x=slenderness_x,
        slenderness_y=slenderness_y,
        classification_x=class_x,
        classification_y=class_y,
        design_axial_load_kN=request.design_axial_load_kN,
        applied_moment_x_kNm=applied_mx,
        applied_moment_y_kNm=applied_my,
        minimum_moment_x_kNm=minimum_mx,
        minimum_moment_y_kNm=minimum_my,
        additional_moment_x_kNm=additional_mx,
        additional_moment_y_kNm=additional_my,
        design_moment_axis=None,
        design_moment_kNm=max(design_mx, design_my),
        required_steel_area_mm2=None,
        minimum_steel_area_mm2=minimum_steel,
        maximum_steel_area_mm2=maximum_steel,
        provided_steel_area_mm2=None,
        reinforcement_ratio_percent=None,
        longitudinal_bar_count=None,
        longitudinal_bar_diameter_mm=None,
        longitudinal_bar_designation=None,
        bars=(),
        column_links=None,
        axial_capacity_kN=None,
        moment_capacity_kNm=None,
        utilisation_ratio=None,
        shear_design_status="not_evaluated",
        unsupported_reasons=tuple(unsupported),
        calculation_steps=tuple(steps),
        engineering_warnings=tuple(warnings),
    )
