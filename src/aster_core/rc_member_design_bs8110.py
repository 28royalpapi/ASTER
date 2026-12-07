"""Transparent BS 8110-1:1997 reinforced-concrete member calculations.

This is a deliberately bounded educational calculation module. It does not
replace a complete building analysis model, an independently checked design, or
a registered engineer's approval. It refuses column cases outside the short,
braced, low-applied-moment axial route and beam cases outside the implemented
rectangular singly-reinforced route.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import ceil, pi, sqrt
from typing import Any, Mapping


CODE_ID = "BS 8110-1:1997 (including amendments listed in the 2007 reissue)"
LOAD_COMBINATION = "1.4 Gk + 1.6 Qk"
FLEXURE_K_LIMIT = 0.156
COLUMN_MIN_COMPRESSION_RATIO = 0.004
COLUMN_MAX_LONGITUDINAL_RATIO = 0.06
BEAM_MAX_LONGITUDINAL_RATIO = 0.04


def _positive(name: str, value: Any) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if result <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return result


def _nonnegative(name: str, value: Any) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if result < 0:
        raise ValueError(f"{name} cannot be negative")
    return result


def _minimum_flexural_ratio(fy_N_mm2: float) -> float:
    """Table 3.25 values; this bounded implementation accepts its tabulated grades only."""
    fy = _positive("fy_N_mm2", fy_N_mm2)
    if abs(fy - 250.0) < 1e-9:
        return 0.0024
    if abs(fy - 500.0) < 1e-9:
        return 0.0013
    raise ValueError(
        "Table 3.25 minimum flexural steel is implemented only for its tabulated "
        "fy=250 and fy=500 grades. A different grade requires a controlled project "
        "interpretation; ASTER will not silently interpolate."
    )


def required_rectangular_tension_steel(
    *,
    moment_kNm: float,
    breadth_mm: float,
    overall_depth_mm: float,
    effective_depth_mm: float,
    fcu_N_mm2: float,
    fy_N_mm2: float,
    redistribution_ratio: float = 1.0,
) -> dict[str, float]:
    """Return the BS 8110 3.4.4.4 singly-reinforced tension-steel requirement."""
    moment = _positive("moment_kNm", moment_kNm)
    b = _positive("breadth_mm", breadth_mm)
    h = _positive("overall_depth_mm", overall_depth_mm)
    d = _positive("effective_depth_mm", effective_depth_mm)
    fcu = _positive("fcu_N_mm2", fcu_N_mm2)
    fy = _positive("fy_N_mm2", fy_N_mm2)
    beta_b = _positive("redistribution_ratio", redistribution_ratio)
    if d >= h:
        raise ValueError("effective depth must be less than overall depth")
    if beta_b < 0.9 or beta_b > 1.1:
        raise ValueError("This route accepts only 0–10% redistribution")
    if fy > 500:
        raise ValueError("Reinforcement strength above 500 N/mm² is outside this code route")
    K = moment * 1_000_000.0 / (b * d**2 * fcu)
    if K > FLEXURE_K_LIMIT:
        raise NotImplementedError("K exceeds 0.156; doubly reinforced design is not implemented")
    z = min(d * (0.5 + sqrt(0.25 - K / 0.9)), 0.95 * d)
    As_req = moment * 1_000_000.0 / (0.87 * fy * z)
    As_min = _minimum_flexural_ratio(fy) * b * h
    As_max = BEAM_MAX_LONGITUDINAL_RATIO * b * h
    return {
        "K": K,
        "lever_arm_mm": z,
        "required_tension_steel_mm2": As_req,
        "minimum_tension_steel_mm2": As_min,
        "required_after_minimum_mm2": max(As_req, As_min),
        "maximum_tension_steel_mm2": As_max,
    }


def bar_area_mm2(diameter_mm: float, count: int = 1) -> float:
    diameter = _positive("bar diameter", diameter_mm)
    if not isinstance(count, int) or count < 1:
        raise ValueError("bar count must be a positive integer")
    return count * pi * diameter**2 / 4.0


def calculate_column_tributary_area_from_grid(
    *,
    left_bay_width_m: float | None,
    right_bay_width_m: float | None,
    front_bay_width_m: float | None,
    rear_bay_width_m: float | None,
) -> dict[str, float | str]:
    """Calculate simple rectangular column tributary area from adjacent grid spacings.

    Missing adjacent bay widths represent an exterior edge. This method is for
    regular orthogonal grid tributary areas only; transfer structures, irregular
    grids, cantilevers, openings and non-uniform load paths need a structural
    analysis model.
    """
    def half_width(name: str, value: float | None) -> float:
        return 0.0 if value is None else 0.5 * _positive(name, value)

    x_width = (
        half_width("left_bay_width_m", left_bay_width_m)
        + half_width("right_bay_width_m", right_bay_width_m)
    )
    y_width = (
        half_width("front_bay_width_m", front_bay_width_m)
        + half_width("rear_bay_width_m", rear_bay_width_m)
    )
    if x_width <= 0 or y_width <= 0:
        raise ValueError("At least one bay width is required in each orthogonal grid direction")
    return {
        "tributary_width_x_m": x_width,
        "tributary_width_y_m": y_width,
        "tributary_area_m2": x_width * y_width,
        "method": "half of each adjacent bay width assigned to the column in each orthogonal direction",
        "scope_warning": "Use only for a regular orthogonal gravity load path. Irregular geometry, cantilevers, transfer beams, offset supports, openings and frame redistribution require structural analysis.",
    }


def calculate_column_axial_load_takedown(
    *,
    mark: str,
    tributary_area_m2: float,
    supported_floor_count: int,
    characteristic_floor_dead_load_kN_m2: float,
    characteristic_floor_imposed_load_kN_m2: float,
    additional_permanent_actions_kN: Mapping[str, float],
    section_breadth_mm: float,
    section_depth_mm: float,
    column_segment_height_m: float,
    supported_column_segments_above: int,
    concrete_unit_weight_kN_m3: float = 24.0,
) -> dict[str, Any]:
    """Calculate a transparent gravity-only tributary-area axial load take-down."""
    if not mark.strip():
        raise ValueError("column mark must not be empty")
    area = _positive("tributary_area_m2", tributary_area_m2)
    if not isinstance(supported_floor_count, int) or supported_floor_count < 1:
        raise ValueError("supported_floor_count must be a positive integer")
    if not isinstance(supported_column_segments_above, int) or supported_column_segments_above < 0:
        raise ValueError("supported_column_segments_above must be a non-negative integer")
    g_floor = _nonnegative(
        "characteristic_floor_dead_load_kN_m2",
        characteristic_floor_dead_load_kN_m2,
    )
    q_floor = _nonnegative(
        "characteristic_floor_imposed_load_kN_m2",
        characteristic_floor_imposed_load_kN_m2,
    )
    b = _positive("section_breadth_mm", section_breadth_mm)
    h = _positive("section_depth_mm", section_depth_mm)
    segment_height = _positive("column_segment_height_m", column_segment_height_m)
    concrete_weight = _positive("concrete_unit_weight_kN_m3", concrete_unit_weight_kN_m3)
    if not isinstance(additional_permanent_actions_kN, Mapping):
        raise TypeError("additional_permanent_actions_kN must be a mapping of named Gk actions")
    additional = {
        str(name): _nonnegative(f"additional permanent action {name}", value)
        for name, value in additional_permanent_actions_kN.items()
    }
    g_floor_total = g_floor * area * supported_floor_count
    q_floor_total = q_floor * area * supported_floor_count
    g_other_total = sum(additional.values())
    column_segment_weight = (
        b / 1000.0 * h / 1000.0 * segment_height
        * concrete_weight * supported_column_segments_above
    )
    Gk = g_floor_total + g_other_total + column_segment_weight
    Qk = q_floor_total
    NEd = 1.4 * Gk + 1.6 * Qk
    return {
        "column_mark": mark,
        "analysis_scope": "gravity_only_tributary_area_takedown",
        "tributary_area_m2": area,
        "supported_floor_count": supported_floor_count,
        "characteristic_floor_dead_load_kN_m2": g_floor,
        "characteristic_floor_imposed_load_kN_m2": q_floor,
        "floor_dead_load_total_kN": g_floor_total,
        "floor_imposed_load_total_kN": q_floor_total,
        "additional_permanent_actions_kN": additional,
        "additional_permanent_actions_total_kN": g_other_total,
        "column_self_weight": {
            "section_breadth_mm": b,
            "section_depth_mm": h,
            "segment_height_m": segment_height,
            "segments_above_section": supported_column_segments_above,
            "concrete_unit_weight_kN_m3": concrete_weight,
            "total_kN": column_segment_weight,
        },
        "Gk_total_kN": Gk,
        "Qk_total_kN": Qk,
        "ultimate_axial_load_kN": NEd,
        "load_combination": LOAD_COMBINATION,
        "not_included": [
            "column end moments and frame action",
            "wind/seismic actions and load combinations",
            "pattern loading and redistribution",
            "foundation settlement and second-order effects",
            "construction loads and accidental actions",
        ],
    }


def select_column_longitudinal_bars_eq38(
    *,
    axial_load_kN: float,
    breadth_mm: float,
    depth_mm: float,
    fcu_N_mm2: float,
    fy_N_mm2: float,
    candidate_diameters_mm: tuple[float, ...] = (12, 16, 20, 25, 28, 32),
) -> dict[str, Any]:
    """Select a simple uniform-bar column cage for the bounded Eq. 38 axial route."""
    N = _positive("axial_load_kN", axial_load_kN)
    b = _positive("breadth_mm", breadth_mm)
    h = _positive("depth_mm", depth_mm)
    fcu = _positive("fcu_N_mm2", fcu_N_mm2)
    fy = _positive("fy_N_mm2", fy_N_mm2)
    Ag = b * h
    As_min = COLUMN_MIN_COMPRESSION_RATIO * Ag / (1.0 + COLUMN_MIN_COMPRESSION_RATIO)
    As_max = COLUMN_MAX_LONGITUDINAL_RATIO * Ag
    candidates: list[dict[str, Any]] = []
    for count in (4, 6, 8, 10, 12):
        for diameter in candidate_diameters_mm:
            if diameter < 12:
                continue
            As = bar_area_mm2(diameter, count)
            Ac = Ag - As
            if Ac <= 0 or As < As_min or As > As_max:
                continue
            capacity = (0.4 * fcu * Ac + 0.75 * As * fy) / 1000.0
            if capacity >= N:
                candidates.append({
                    "bar_count": count,
                    "bar_diameter_mm": diameter,
                    "steel_area_mm2": As,
                    "gross_section_area_mm2": Ag,
                    "steel_ratio_percent": 100.0 * As / Ag,
                    "axial_capacity_by_Eq38_kN": capacity,
                    "utilisation": N / capacity,
                })
    if not candidates:
        raise ValueError(
            "No uniform column cage in the candidate list passes Eq. 38 and the "
            "0.4–6% reinforcement limits. Increase the trial section or use a "
            "different validated design route."
        )
    candidates.sort(key=lambda item: (item["steel_area_mm2"], item["bar_count"], item["bar_diameter_mm"]))
    selected = candidates[0]
    return {
        "selection_basis": "smallest steel area among the listed uniform bar-count/diameter candidates passing BS 8110 Eq. 38 and 0.4–6% steel limits",
        "selected": selected,
        "next_candidates": candidates[1:6],
        "bar_layout_geometry_check": "required_separately_from_section_detail; do not assume that area/capacity alone proves a cage can be physically detailed",
    }


def select_single_layer_tension_bars(
    *,
    required_area_mm2: float,
    breadth_mm: float,
    overall_depth_mm: float,
    cover_mm: float,
    link_diameter_mm: float,
    aggregate_size_mm: float,
    fy_N_mm2: float,
    redistribution_ratio: float = 1.0,
    candidate_diameters_mm: tuple[float, ...] = (10, 12, 16, 20, 22, 25, 28, 32),
    minimum_count: int = 2,
    maximum_count: int = 8,
) -> dict[str, Any]:
    """Choose the least-area one-layer bar group passing area, spacing and max-steel rules."""
    required = _positive("required_area_mm2", required_area_mm2)
    b = _positive("breadth_mm", breadth_mm)
    h = _positive("overall_depth_mm", overall_depth_mm)
    cover = _nonnegative("cover_mm", cover_mm)
    link = _nonnegative("link_diameter_mm", link_diameter_mm)
    agg = _positive("aggregate_size_mm", aggregate_size_mm)
    fy = _positive("fy_N_mm2", fy_N_mm2)
    beta = _positive("redistribution_ratio", redistribution_ratio)
    if minimum_count < 1 or maximum_count < minimum_count:
        raise ValueError("bar count range is invalid")
    min_clear = agg + 5.0
    max_clear = min(70_000.0 * beta / fy, 300.0)
    max_area = BEAM_MAX_LONGITUDINAL_RATIO * b * h
    available_width = b - 2.0 * (cover + link)
    if available_width <= 0:
        raise ValueError("cover and links leave no positive reinforcement width")
    candidates: list[dict[str, Any]] = []
    for count in range(minimum_count, maximum_count + 1):
        for diameter in candidate_diameters_mm:
            As = bar_area_mm2(diameter, count)
            clear = (available_width - count * diameter) / (count - 1) if count > 1 else None
            if As < required or As > max_area:
                continue
            if clear is not None and not (min_clear <= clear <= max_clear):
                continue
            candidates.append({
                "bar_count": count,
                "bar_diameter_mm": diameter,
                "designation": f"{count}Y{diameter:g}",
                "provided_area_mm2": As,
                "clear_spacing_mm": clear,
                "required_area_mm2": required,
                "area_surplus_mm2": As - required,
                "steel_area_ratio_percent": 100.0 * As / (b * h),
            })
    if not candidates:
        raise ValueError(
            "No single-layer bar arrangement within the candidate set meets area, "
            "maximum steel and clear-spacing checks. Increase the section, use more "
            "layers with a separate detailing check, or expand the candidate set."
        )
    candidates.sort(key=lambda item: (item["area_surplus_mm2"], item["bar_count"], item["bar_diameter_mm"]))
    return {
        "selection_method": "minimum provided steel area among candidate single-layer layouts satisfying design area and spacing rules",
        "selected": candidates[0],
        "next_candidates": candidates[1:6],
    }


def _round_dict(values: Mapping[str, Any], digits: int = 3) -> dict[str, Any]:
    """Round floats for presentation while retaining strings, integers and lists."""
    result: dict[str, Any] = {}
    for key, value in values.items():
        if isinstance(value, float):
            result[key] = round(value, digits)
        elif isinstance(value, dict):
            result[key] = _round_dict(value, digits)
        elif isinstance(value, list):
            result[key] = [
                _round_dict(item, digits) if isinstance(item, dict)
                else round(item, digits) if isinstance(item, float)
                else item
                for item in value
            ]
        else:
            result[key] = value
    return result


@dataclass(frozen=True)
class FlexuralResult:
    moment_kNm: float
    breadth_mm: float
    overall_depth_mm: float
    effective_depth_mm: float
    concrete_cube_strength_N_mm2: float
    reinforcement_yield_strength_N_mm2: float
    K: float
    K_limit: float
    lever_arm_mm: float
    required_tension_steel_mm2: float
    minimum_tension_steel_mm2: float
    provided_bar_count: int
    provided_bar_diameter_mm: float
    provided_tension_steel_mm2: float
    steel_utilisation_ratio: float
    maximum_tension_steel_mm2: float
    clear_bar_spacing_mm: float | None
    minimum_clear_spacing_mm: float
    maximum_clear_spacing_mm: float
    flexural_check: str
    detailing_check: str


def design_short_braced_column_from_architectural_loads(
    *,
    mark: str,
    tributary_area_m2: float,
    supported_floor_count: int,
    characteristic_floor_dead_load_kN_m2: float,
    characteristic_floor_imposed_load_kN_m2: float,
    additional_permanent_actions_kN: Mapping[str, float],
    breadth_mm: float,
    depth_mm: float,
    column_segment_height_m: float,
    supported_column_segments_above: int,
    effective_height_in_depth_plane_mm: float,
    effective_height_in_breadth_plane_mm: float,
    fcu_N_mm2: float,
    fy_N_mm2: float,
    cover_mm: float,
    aggregate_size_mm: float,
    braced_system_confirmed: bool,
    no_significant_applied_moment_confirmed: bool,
    maximum_unrestrained_bar_distance_mm: float = 0.0,
    link_included_angle_degrees: float = 135.0,
) -> dict[str, Any]:
    """Connect an architectural tributary load take-down to an Eq.38 column cage."""
    load = calculate_column_axial_load_takedown(
        mark=mark,
        tributary_area_m2=tributary_area_m2,
        supported_floor_count=supported_floor_count,
        characteristic_floor_dead_load_kN_m2=characteristic_floor_dead_load_kN_m2,
        characteristic_floor_imposed_load_kN_m2=characteristic_floor_imposed_load_kN_m2,
        additional_permanent_actions_kN=additional_permanent_actions_kN,
        section_breadth_mm=breadth_mm,
        section_depth_mm=depth_mm,
        column_segment_height_m=column_segment_height_m,
        supported_column_segments_above=supported_column_segments_above,
    )
    selection = select_column_longitudinal_bars_eq38(
        axial_load_kN=load["ultimate_axial_load_kN"],
        breadth_mm=breadth_mm,
        depth_mm=depth_mm,
        fcu_N_mm2=fcu_N_mm2,
        fy_N_mm2=fy_N_mm2,
    )
    bars = selection["selected"]
    main_dia = float(bars["bar_diameter_mm"])
    min_link_diameter = max(6.0, main_dia / 4.0)
    link_diameter = next(
        candidate for candidate in (6.0, 8.0, 10.0, 12.0)
        if candidate >= min_link_diameter
    )
    maximum_link_spacing = 12.0 * main_dia
    link_spacing = select_standard_link_pitch(maximum_link_spacing)
    link_zone_length = _positive("column_segment_height_m", column_segment_height_m) * 1000.0
    if int(bars["bar_count"]) != 4 and maximum_unrestrained_bar_distance_mm == 0.0:
        raise ValueError(
            "A cage with more than four longitudinal bars needs an explicit cross-tie/link "
            "layout and measured maximum_unrestrained_bar_distance_mm"
        )
    design = design_short_braced_column_low_moment(
        mark=mark,
        breadth_mm=breadth_mm,
        depth_mm=depth_mm,
        axial_load_kN=load["ultimate_axial_load_kN"],
        fcu_N_mm2=fcu_N_mm2,
        fy_N_mm2=fy_N_mm2,
        longitudinal_bar_count=int(bars["bar_count"]),
        longitudinal_bar_diameter_mm=main_dia,
        link_diameter_mm=link_diameter,
        link_spacing_mm=link_spacing,
        cover_mm=cover_mm,
        aggregate_size_mm=aggregate_size_mm,
        link_zone_length_mm=link_zone_length,
        effective_height_in_depth_plane_mm=effective_height_in_depth_plane_mm,
        effective_height_in_breadth_plane_mm=effective_height_in_breadth_plane_mm,
        braced_system_confirmed=braced_system_confirmed,
        no_significant_applied_moment_confirmed=no_significant_applied_moment_confirmed,
        maximum_unrestrained_bar_distance_mm=maximum_unrestrained_bar_distance_mm,
        link_included_angle_degrees=link_included_angle_degrees,
        bar_layout="four-corner longitudinal cage with closed rectangular links" if int(bars["bar_count"]) == 4 else "cross-tied cage; check supplied link geometry",
    )
    return {
        "member_type": "reinforced_concrete_column",
        "member_mark": mark,
        "code_route": CODE_ID,
        "load_takedown": load,
        "reinforcement_selection": selection,
        "design": design,
        "selection_note": "The cage selection optimises axial Eq.38 area among the candidate bar diameters/counts. It is valid only for the short, braced, low-applied-moment route; it is not a general frame column design.",
    }


def _required_transverse_link_legs(
    *,
    breadth_mm: float,
    cover_mm: float,
    link_diameter_mm: float,
    effective_depth_mm: float,
) -> dict[str, float | int | str]:
    """Minimum evenly spaced vertical legs for horizontal spacing <= effective depth."""
    b = _positive("breadth_mm", breadth_mm)
    cover = _nonnegative("cover_mm", cover_mm)
    link = _positive("link_diameter_mm", link_diameter_mm)
    d = _positive("effective_depth_mm", effective_depth_mm)
    available = b - 2.0 * cover - link
    if available <= 0:
        raise ValueError("section width/cover leaves no room for shear-link legs")
    legs = max(2, int(ceil(available / d)) + 1)
    spacing = available / (legs - 1)
    return {
        "required_vertical_link_legs": legs,
        "horizontal_leg_spacing_mm": spacing,
        "maximum_permitted_horizontal_leg_spacing_mm": d,
        "check": "pass" if spacing <= d else "fail",
        "note": "Geometric leg count only. Confirm link shape, bar crossings, anchorage, fit and fabrication from the section drawing.",
    }


def _two_leg_bar_distance_estimate_mm(
    *,
    breadth_mm: float,
    cover_mm: float,
    link_diameter_mm: float,
    longitudinal_bar_diameter_mm: float,
) -> float:
    """Conservative section-layout screen for a symmetric two-legged link.

    This estimates the farthest inner-layer bar's distance to a side link leg
    from the section width and assumed single-layer symmetric bar cage. It is
    not a substitute for inspecting the actual cross-section and link shape.
    """
    b = _positive("breadth_mm", breadth_mm)
    cover = _nonnegative("cover_mm", cover_mm)
    link = _positive("link_diameter_mm", link_diameter_mm)
    bar = _positive("longitudinal_bar_diameter_mm", longitudinal_bar_diameter_mm)
    return max(0.0, b / 2.0 - cover - link - bar / 2.0)


def select_standard_link_pitch(maximum_pitch_mm: float) -> float:
    """Choose the largest common 25 mm increment not exceeding the code maximum."""
    limit = _positive("maximum_pitch_mm", maximum_pitch_mm)
    for pitch in (300.0, 275.0, 250.0, 225.0, 200.0, 175.0, 150.0, 125.0, 100.0, 75.0, 50.0):
        if pitch <= limit:
            return pitch
    raise ValueError("Maximum permitted link spacing is below 50 mm; specialist detailing is required")


def design_rectangular_flexure(
    *,
    moment_kNm: float,
    breadth_mm: float,
    overall_depth_mm: float,
    effective_depth_mm: float,
    fcu_N_mm2: float,
    fy_N_mm2: float,
    provided_bar_count: int,
    provided_bar_diameter_mm: float,
    cover_mm: float,
    link_diameter_mm: float = 0.0,
    aggregate_size_mm: float = 20.0,
    redistribution_ratio: float = 1.0,
) -> FlexuralResult:
    """Design a rectangular singly reinforced section under BS 8110 3.4.4.4.

    The code route is limited to redistribution not exceeding 10%, K <= 0.156,
    and a single layer of provided tension bars. Compression reinforcement,
    flanged beams with the neutral axis below the flange, axial force and
    biaxial/flexure interaction are outside this function.
    """
    moment = _positive("moment_kNm", moment_kNm)
    b = _positive("breadth_mm", breadth_mm)
    h = _positive("overall_depth_mm", overall_depth_mm)
    d = _positive("effective_depth_mm", effective_depth_mm)
    fcu = _positive("fcu_N_mm2", fcu_N_mm2)
    fy = _positive("fy_N_mm2", fy_N_mm2)
    cover = _nonnegative("cover_mm", cover_mm)
    link = _nonnegative("link_diameter_mm", link_diameter_mm)
    agg = _positive("aggregate_size_mm", aggregate_size_mm)
    beta_b = _positive("redistribution_ratio", redistribution_ratio)

    if d >= h or d <= 0:
        raise ValueError("effective depth must be positive and less than overall depth")
    if beta_b < 0.9 or beta_b > 1.1:
        raise ValueError("This implementation accepts only 0–10% redistribution (beta_b 0.9–1.1)")
    if fy > 500:
        raise ValueError("Reinforcement strength above 500 N/mm² is outside this code route")

    K = moment * 1_000_000.0 / (b * d**2 * fcu)
    if K > FLEXURE_K_LIMIT:
        raise NotImplementedError(
            "K exceeds 0.156: doubly reinforced/alternative section design is not yet implemented"
        )
    lever = d * (0.5 + sqrt(0.25 - K / 0.9))
    lever = min(lever, 0.95 * d)
    as_required = moment * 1_000_000.0 / (0.87 * fy * lever)
    minimum_ratio = _minimum_flexural_ratio(fy)
    as_min = minimum_ratio * b * h / (1.0 + minimum_ratio)
    as_max = BEAM_MAX_LONGITUDINAL_RATIO * b * h

    as_provided = bar_area_mm2(provided_bar_diameter_mm, provided_bar_count)
    if as_provided <= 0:
        raise ValueError("provided tension reinforcement must be positive")
    steel_utilisation = max(as_required, as_min) / as_provided

    clear_spacing: float | None
    if provided_bar_count > 1:
        clear_width = b - 2.0 * (cover + link)
        clear_spacing = (clear_width - provided_bar_count * provided_bar_diameter_mm) / (
            provided_bar_count - 1
        )
    else:
        clear_spacing = None

    min_clear = agg + 5.0
    max_clear = min(70_000.0 * beta_b / fy, 300.0)
    if clear_spacing is None:
        spacing_status = "single_bar_layer_spacing_not_applicable"
    elif clear_spacing < min_clear:
        spacing_status = "fail_minimum_clear_spacing"
    elif clear_spacing > max_clear:
        spacing_status = "fail_maximum_tension_bar_spacing"
    else:
        spacing_status = "pass"

    flexure_status = (
        "pass"
        if as_provided >= max(as_required, as_min) and as_provided <= as_max
        else "fail"
    )
    return FlexuralResult(
        moment_kNm=moment,
        breadth_mm=b,
        overall_depth_mm=h,
        effective_depth_mm=d,
        concrete_cube_strength_N_mm2=fcu,
        reinforcement_yield_strength_N_mm2=fy,
        K=K,
        K_limit=FLEXURE_K_LIMIT,
        lever_arm_mm=lever,
        required_tension_steel_mm2=as_required,
        minimum_tension_steel_mm2=as_min,
        provided_bar_count=provided_bar_count,
        provided_bar_diameter_mm=provided_bar_diameter_mm,
        provided_tension_steel_mm2=as_provided,
        steel_utilisation_ratio=steel_utilisation,
        maximum_tension_steel_mm2=as_max,
        clear_bar_spacing_mm=clear_spacing,
        minimum_clear_spacing_mm=min_clear,
        maximum_clear_spacing_mm=max_clear,
        flexural_check=flexure_status,
        detailing_check=spacing_status,
    )


def design_short_braced_column_low_moment(
    *,
    mark: str,
    breadth_mm: float,
    depth_mm: float,
    axial_load_kN: float,
    fcu_N_mm2: float,
    fy_N_mm2: float,
    longitudinal_bar_count: int,
    longitudinal_bar_diameter_mm: float,
    link_diameter_mm: float,
    link_spacing_mm: float,
    cover_mm: float,
    aggregate_size_mm: float,
    link_zone_length_mm: float,
    effective_height_in_depth_plane_mm: float,
    effective_height_in_breadth_plane_mm: float,
    braced_system_confirmed: bool,
    no_significant_applied_moment_confirmed: bool,
    maximum_unrestrained_bar_distance_mm: float,
    link_included_angle_degrees: float,
    bar_layout: str,
) -> dict[str, Any]:
    """Use BS 8110-1 Eq. 38 only for a verified short, braced, low-moment case."""
    if not braced_system_confirmed:
        raise ValueError(
            "This Eq. 38 route requires a braced column. Bracing must be provided "
            "by designed walls, bracing or buttressing."
        )
    if not no_significant_applied_moment_confirmed:
        raise ValueError(
            "Eq. 38 is not available where significant applied moments are possible; "
            "use a full axial-force/moment interaction design."
        )
    if not mark.strip():
        raise ValueError("column mark must not be empty")

    b = _positive("breadth_mm", breadth_mm)
    h = _positive("depth_mm", depth_mm)
    N = _positive("axial_load_kN", axial_load_kN)
    fcu = _positive("fcu_N_mm2", fcu_N_mm2)
    fy = _positive("fy_N_mm2", fy_N_mm2)
    dia = _positive("longitudinal_bar_diameter_mm", longitudinal_bar_diameter_mm)
    link_dia = _positive("link_diameter_mm", link_diameter_mm)
    link_pitch = _positive("link_spacing_mm", link_spacing_mm)
    cover = _nonnegative("cover_mm", cover_mm)
    aggregate = _positive("aggregate_size_mm", aggregate_size_mm)
    link_zone_length = _positive("link_zone_length_mm", link_zone_length_mm)
    le_depth = _positive("effective_height_in_depth_plane_mm", effective_height_in_depth_plane_mm)
    le_breadth = _positive("effective_height_in_breadth_plane_mm", effective_height_in_breadth_plane_mm)
    max_unrestrained = _nonnegative("maximum_unrestrained_bar_distance_mm", maximum_unrestrained_bar_distance_mm)
    included_angle = _positive("link_included_angle_degrees", link_included_angle_degrees)
    slenderness_depth = le_depth / h
    slenderness_breadth = le_breadth / b
    if slenderness_depth >= 15.0 or slenderness_breadth >= 15.0:
        raise NotImplementedError(
            "Column is not short in both braced planes (le/h and le/b must each be <15); "
            "the slender-column moment-amplification design route is not implemented."
        )
    if not isinstance(longitudinal_bar_count, int) or longitudinal_bar_count < 1:
        raise ValueError("longitudinal_bar_count must be a positive integer")
    if dia < 12:
        raise ValueError("BS 8110 column longitudinal bars must be at least 12 mm")
    if longitudinal_bar_count < 4:
        raise ValueError("Rectangular columns require at least four longitudinal bars")
    if max(b, h) / min(b, h) >= 3:
        raise NotImplementedError("Sections with aspect ratio >= 3 need the applicable biaxial design route")

    Ag = b * h
    As = bar_area_mm2(dia, longitudinal_bar_count)
    Ac = Ag - As
    if Ac <= 0:
        raise ValueError("reinforcement area leaves no positive concrete area")

    # BS 8110-1:1997, 3.8.4.3, Equation 38.
    N_capacity_kN = (0.4 * fcu * Ac + 0.75 * As * fy) / 1000.0
    denominator = 0.75 * fy - 0.4 * fcu
    as_required = max(0.0, (N * 1000.0 - 0.4 * fcu * Ag) / denominator)
    as_min = COLUMN_MIN_COMPRESSION_RATIO * Ag / (1.0 + COLUMN_MIN_COMPRESSION_RATIO)
    as_max = COLUMN_MAX_LONGITUDINAL_RATIO * Ag
    ratio_pct = 100.0 * As / Ag

    min_link_dia = max(6.0, dia / 4.0)
    max_link_pitch = 12.0 * dia
    link_dia_status = "pass" if link_dia >= min_link_dia else "fail"
    link_pitch_status = "pass" if link_pitch <= max_link_pitch else "fail"
    clear_breadth_spacing = b - 2.0 * (cover + link_dia + dia)
    clear_depth_spacing = h - 2.0 * (cover + link_dia + dia)
    minimum_clear_bar_spacing = max(aggregate + 5.0, dia)
    bar_fit_status = (
        "pass"
        if longitudinal_bar_count == 4
        and clear_breadth_spacing >= minimum_clear_bar_spacing
        and clear_depth_spacing >= minimum_clear_bar_spacing
        else "fail_or_manual_bar_layout_check_required"
    )
    link_spaces = ceil(link_zone_length / link_pitch)
    actual_link_spacing = link_zone_length / link_spaces
    link_count = link_spaces + 1
    longitudinal_status = (
        "pass"
        if As >= max(as_required, as_min) and As <= as_max and N_capacity_kN >= N
        else "fail"
    )

    e_b = min(0.05 * b, 20.0)
    e_h = min(0.05 * h, 20.0)
    return {
        "member_type": "reinforced_concrete_column",
        "member_mark": mark,
        "code_route": CODE_ID,
        "code_clauses": ["3.8.2.3", "3.8.2.4", "3.8.4.3 Eq. 38", "3.12.5.3", "3.12.6.2", "3.12.7.1", "3.12.7.2"],
        "analysis_scope": "short_braced_column_without_significant_applied_moment",
        "shortness_and_bracing": {
            "braced_system_confirmed_by_engineer": braced_system_confirmed,
            "effective_height_in_depth_plane_mm": le_depth,
            "effective_height_in_breadth_plane_mm": le_breadth,
            "le_over_depth": slenderness_depth,
            "le_over_breadth": slenderness_breadth,
            "short_column_limit_both_planes": 15.0,
            "shortness_check": "pass",
            "no_significant_applied_moment_confirmed_by_engineer": no_significant_applied_moment_confirmed,
        },
        "section_mm": {"breadth": b, "depth": h},
        "design_axial_load_kN": N,
        "materials": {"fcu_N_mm2": fcu, "fy_N_mm2": fy},
        "longitudinal_reinforcement": {
            "bar_count": longitudinal_bar_count,
            "bar_diameter_mm": dia,
            "bar_area_mm2": As,
            "gross_concrete_area_mm2": Ag,
            "net_concrete_area_mm2": Ac,
            "required_area_from_Eq38_mm2": as_required,
            "minimum_area_mm2": as_min,
            "maximum_area_mm2": as_max,
            "provided_ratio_percent": ratio_pct,
            "bar_layout": bar_layout,
            "cover_mm": cover,
            "aggregate_size_mm": aggregate,
            "clear_bar_spacing_breadth_direction_mm": clear_breadth_spacing,
            "clear_bar_spacing_depth_direction_mm": clear_depth_spacing,
            "minimum_clear_bar_spacing_mm": minimum_clear_bar_spacing,
            "bar_fit_check": bar_fit_status,
            "capacity_by_Eq38_kN": N_capacity_kN,
            "utilisation": N / N_capacity_kN,
            "status": longitudinal_status,
        },
        "minimum_eccentricity": {
            "about_breadth_axis_mm": e_b,
            "about_depth_axis_mm": e_h,
            "nominal_moment_about_breadth_axis_kNm": N * e_b / 1000.0,
            "nominal_moment_about_depth_axis_kNm": N * e_h / 1000.0,
            "note": "Minimum eccentricity is required by 3.8.2.4. Eq. 38 is only the low-applied-moment route; this output is not a biaxial moment-interaction check.",
        },
        "transverse_reinforcement": {
            "link_bar_diameter_mm": link_dia,
            "minimum_link_diameter_mm": min_link_dia,
            "provided_link_spacing_mm": link_pitch,
            "maximum_link_spacing_mm": max_link_pitch,
            "diameter_check": link_dia_status,
            "spacing_check": link_pitch_status,
            "maximum_unrestrained_bar_distance_mm": max_unrestrained,
            "maximum_allowed_bar_distance_mm": 150.0,
            "link_included_angle_degrees": included_angle,
            "maximum_allowed_included_angle_degrees": 135.0,
            "bar_containment_check": "pass" if max_unrestrained <= 150.0 and included_angle <= 135.0 else "fail",
            "detailing_requirement": "Every corner and alternate bar in the outer reinforcement layer must be supported by a link/crosstie with included angle no greater than 135 degrees; no compression bar may be more than 150 mm from a restrained bar.",
            "cross_tie_or_closed_link_layout": bar_layout,
            "link_zone_length_mm": link_zone_length,
            "link_spaces": link_spaces,
            "link_count_in_zone": link_count,
            "actual_equal_link_spacing_mm": actual_link_spacing,
            "link_count_note": "Uniform calculated count only. Joint/end confinement zones, splice zones and seismic link spacing require their own code checks and are not covered by this low-moment column route.",
        },
        "overall_calculation_status": (
            "calculation_checks_pass_detailing_and_global_column_checks_required"
            if longitudinal_status == "pass" and link_dia_status == "pass" and link_pitch_status == "pass" and max_unrestrained <= 150.0 and included_angle <= 135.0 and bar_fit_status == "pass"
            else "fail"
        ),
        "not_checked": [
            "frame analysis and applied end moments",
            "slenderness/effective-height verification",
            "second-order and deflection-induced moments",
            "biaxial interaction",
            "column shear where required",
            "seismic ductility and joint detailing",
            "fire resistance, exposure, durability and cover",
            "starter-bar anchorage, couplers and lap-zone design",
            "foundation/pile-cap moment and shear capacity",
            "construction-stage column stability",
        ],
    }


def _vc_bs8110(
    *,
    As_mm2: float,
    breadth_mm: float,
    effective_depth_mm: float,
    fcu_N_mm2: float,
    links_provide_minimum_resistance: bool,
) -> tuple[float, float]:
    b = _positive("breadth_mm", breadth_mm)
    d = _positive("effective_depth_mm", effective_depth_mm)
    fcu = _positive("fcu_N_mm2", fcu_N_mm2)
    rho = min(100.0 * _positive("As_mm2", As_mm2) / (b * d), 3.0)
    depth_factor = (400.0 / d) ** 0.25
    lower_bound = 1.0 if links_provide_minimum_resistance else 0.67
    depth_factor = max(depth_factor, lower_bound)
    concrete_strength_factor = (min(fcu, 40.0) / 25.0) ** (1.0 / 3.0) if fcu > 25 else 1.0
    vc = 0.79 * rho ** (1.0 / 3.0) * depth_factor * concrete_strength_factor / 1.25
    return vc, rho


def design_beam_shear_links(
    *,
    shear_kN: float,
    breadth_mm: float,
    effective_depth_mm: float,
    fcu_N_mm2: float,
    fyv_N_mm2: float,
    tension_steel_mm2: float,
    link_diameter_mm: float,
    link_legs: int,
    provided_spacing_mm: float,
    maximum_tension_bar_distance_from_link_leg_mm: float | None = None,
    horizontal_spacing_between_link_legs_mm: float | None = None,
    structural_importance: bool = True,
) -> dict[str, Any]:
    """Design vertical links using BS 8110-1 Table 3.7 and clauses 3.4.5.2–3.4.5.5."""

    V = _nonnegative("shear_kN", shear_kN)
    b = _positive("breadth_mm", breadth_mm)
    d = _positive("effective_depth_mm", effective_depth_mm)
    fcu = _positive("fcu_N_mm2", fcu_N_mm2)
    fyv = min(_positive("fyv_N_mm2", fyv_N_mm2), 500.0)
    link_dia = _positive("link_diameter_mm", link_diameter_mm)
    pitch = _positive("provided_spacing_mm", provided_spacing_mm)
    if not isinstance(link_legs, int) or link_legs < 2:
        raise ValueError("link_legs must be an integer of at least two")

    Asv = bar_area_mm2(link_dia, link_legs)
    min_link_pitch_max = Asv * 0.87 * fyv / (0.4 * b)
    min_links = Asv / pitch >= 0.4 * b / (0.87 * fyv)
    vc, rho = _vc_bs8110(
        As_mm2=tension_steel_mm2,
        breadth_mm=b,
        effective_depth_mm=d,
        fcu_N_mm2=fcu,
        links_provide_minimum_resistance=min_links,
    )
    v = V * 1000.0 / (b * d)
    vmax = min(0.8 * sqrt(fcu), 5.0)
    max_pitch = 0.75 * d
    if v > vmax:
        required_pitch = 0.0
        regime = "fail_maximum_shear_stress"
    elif v > vc + 0.4:
        required_pitch = Asv * 0.87 * fyv / (b * (v - vc))
        regime = "designed_shear_links"
    elif v >= 0.5 * vc or structural_importance:
        required_pitch = min(max_pitch, min_link_pitch_max)
        regime = "minimum_links"
    else:
        required_pitch = None
        regime = "links_may_be_omitted_for_minor_member_only"

    if required_pitch is None:
        spacing_status = "not_required_under_selected_minor_member_case"
    elif regime == "fail_maximum_shear_stress":
        spacing_status = "fail"
    else:
        spacing_status = (
            "pass"
            if pitch <= required_pitch and pitch <= max_pitch and min_links
            else "fail"
        )

    horizontal_distance = (
        None if maximum_tension_bar_distance_from_link_leg_mm is None
        else _nonnegative(
            "maximum_tension_bar_distance_from_link_leg_mm",
            maximum_tension_bar_distance_from_link_leg_mm,
        )
    )
    horizontal_leg_spacing = (
        None if horizontal_spacing_between_link_legs_mm is None
        else _nonnegative(
            "horizontal_spacing_between_link_legs_mm",
            horizontal_spacing_between_link_legs_mm,
        )
    )
    horizontal_leg_check = (
        "not_checked_member_bar_layout_required"
        if horizontal_distance is None or horizontal_leg_spacing is None
        else "pass"
        if horizontal_distance <= 150.0 and horizontal_leg_spacing <= d
        else "fail"
    )
    return {
        "design_shear_kN": V,
        "design_shear_stress_N_mm2": v,
        "concrete_shear_stress_vc_N_mm2": vc,
        "reinforcement_percentage_100As_over_bvd": rho,
        "maximum_permitted_shear_stress_N_mm2": vmax,
        "shear_regime": regime,
        "link": {
            "diameter_mm": link_dia,
            "legs": link_legs,
            "area_per_link_mm2": Asv,
            "provided_spacing_mm": pitch,
            "required_or_maximum_spacing_mm": required_pitch,
            "maximum_spacing_0_75d_mm": max_pitch,
            "maximum_pitch_for_minimum_links_mm": min_link_pitch_max,
            "minimum_link_resistance_check": "pass" if min_links else "fail",
            "spacing_check": spacing_status,
            "maximum_tension_bar_distance_from_link_leg_mm": horizontal_distance,
            "maximum_allowed_distance_from_link_leg_mm": 150.0,
            "horizontal_spacing_between_link_legs_mm": horizontal_leg_spacing,
            "maximum_horizontal_leg_spacing_mm": d,
            "horizontal_leg_spacing_check": horizontal_leg_check,
        },
    }


def _effective_span_ratio_check(
    *,
    effective_span_mm: float,
    effective_depth_mm: float,
    basic_ratio: float,
    moment_kNm: float,
    breadth_mm: float,
    fy_N_mm2: float,
    as_required_mm2: float,
    as_provided_mm2: float,
    redistribution_ratio: float,
) -> dict[str, float | str]:
    fs = (
        2.0 * fy_N_mm2 * as_required_mm2
        / (3.0 * as_provided_mm2 * redistribution_ratio)
    )
    m_over_bd2 = moment_kNm * 1_000_000.0 / (
        breadth_mm * effective_depth_mm**2
    )
    modifier_raw = 0.55 + (477.0 - fs) / (120.0 * (0.9 + m_over_bd2))
    modifier = min(2.0, modifier_raw)
    allowed = basic_ratio * modifier
    actual = effective_span_mm / effective_depth_mm
    return {
        "actual_L_over_d": actual,
        "basic_L_over_d": basic_ratio,
        "tension_steel_service_stress_N_mm2": fs,
        "tension_steel_modification_factor": modifier,
        "modified_permissible_L_over_d": allowed,
        "check": "pass" if actual <= allowed else "fail",
    }


def design_simply_supported_beam_from_architecture(
    *,
    mark: str,
    effective_span_m: float,
    section_breadth_mm: float,
    section_depth_mm: float,
    effective_depth_mm: float,
    tributary_width_m: float,
    slab_self_weight_kN_m2: float,
    finishes_kN_m2: float,
    ceiling_services_kN_m2: float,
    imposed_load_kN_m2: float,
    wall_thickness_m: float,
    supported_wall_height_m: float,
    verified_wall_unit_weight_kN_m3: float,
    beam_concrete_unit_weight_kN_m3: float,
    fcu_N_mm2: float,
    fy_N_mm2: float,
    cover_mm: float,
    aggregate_size_mm: float,
    bottom_bar_count: int | None = None,
    bottom_bar_diameter_mm: float | None = None,
    link_diameter_mm: float,
    support_link_spacing_mm: float | None = None,
    span_link_spacing_mm: float | None = None,
    beta_b: float = 1.0,
) -> dict[str, Any]:
    """Design a simply-supported rectangular beam from explicit architecture/load inputs."""
    if not mark.strip():
        raise ValueError("beam mark must not be empty")
    L = _positive("effective_span_m", effective_span_m)
    b = _positive("section_breadth_mm", section_breadth_mm)
    h = _positive("section_depth_mm", section_depth_mm)
    d = _positive("effective_depth_mm", effective_depth_mm)
    tw = _positive("tributary_width_m", tributary_width_m)
    g_slab = _nonnegative("slab_self_weight_kN_m2", slab_self_weight_kN_m2)
    g_finish = _nonnegative("finishes_kN_m2", finishes_kN_m2)
    g_services = _nonnegative("ceiling_services_kN_m2", ceiling_services_kN_m2)
    q_area = _nonnegative("imposed_load_kN_m2", imposed_load_kN_m2)
    wall_t = _nonnegative("wall_thickness_m", wall_thickness_m)
    wall_h = _nonnegative("supported_wall_height_m", supported_wall_height_m)
    wall_density = _positive("verified_wall_unit_weight_kN_m3", verified_wall_unit_weight_kN_m3)
    concrete_density = _positive("beam_concrete_unit_weight_kN_m3", beam_concrete_unit_weight_kN_m3)
    cover = _nonnegative("cover_mm", cover_mm)
    agg = _positive("aggregate_size_mm", aggregate_size_mm)

    slab_dead_line = (g_slab + g_finish + g_services) * tw
    wall_dead_line = wall_t * wall_h * wall_density
    beam_dead_line = (b / 1000.0) * (h / 1000.0) * concrete_density
    Gk = slab_dead_line + wall_dead_line + beam_dead_line
    Qk = q_area * tw
    wu = 1.4 * Gk + 1.6 * Qk

    M = wu * L**2 / 8.0
    V = wu * L / 2.0
    reinforcement_selection = None
    if bottom_bar_count is None and bottom_bar_diameter_mm is None:
        required = required_rectangular_tension_steel(
            moment_kNm=M,
            breadth_mm=b,
            overall_depth_mm=h,
            effective_depth_mm=d,
            fcu_N_mm2=fcu_N_mm2,
            fy_N_mm2=fy_N_mm2,
            redistribution_ratio=beta_b,
        )
        reinforcement_selection = select_single_layer_tension_bars(
            required_area_mm2=required["required_after_minimum_mm2"],
            breadth_mm=b,
            overall_depth_mm=h,
            cover_mm=cover,
            link_diameter_mm=link_diameter_mm,
            aggregate_size_mm=agg,
            fy_N_mm2=fy_N_mm2,
            redistribution_ratio=beta_b,
        )
        bottom_bar_count = int(reinforcement_selection["selected"]["bar_count"])
        bottom_bar_diameter_mm = float(reinforcement_selection["selected"]["bar_diameter_mm"])
    elif bottom_bar_count is None or bottom_bar_diameter_mm is None:
        raise ValueError("Provide both bottom_bar_count and bottom_bar_diameter_mm, or omit both for automatic selection")

    flexure = design_rectangular_flexure(
        moment_kNm=M,
        breadth_mm=b,
        overall_depth_mm=h,
        effective_depth_mm=d,
        fcu_N_mm2=fcu_N_mm2,
        fy_N_mm2=fy_N_mm2,
        provided_bar_count=bottom_bar_count,
        provided_bar_diameter_mm=bottom_bar_diameter_mm,
        cover_mm=cover,
        link_diameter_mm=link_diameter_mm,
        aggregate_size_mm=agg,
        redistribution_ratio=beta_b,
    )
    maximum_bar_distance = _two_leg_bar_distance_estimate_mm(
        breadth_mm=b,
        cover_mm=cover,
        link_diameter_mm=link_diameter_mm,
        longitudinal_bar_diameter_mm=bottom_bar_diameter_mm,
    )
    link_geometry = _required_transverse_link_legs(
        breadth_mm=b,
        cover_mm=cover,
        link_diameter_mm=link_diameter_mm,
        effective_depth_mm=d,
    )
    link_legs = int(link_geometry["required_vertical_link_legs"])
    horizontal_link_spacing = float(link_geometry["horizontal_leg_spacing_mm"])

    support_probe = design_beam_shear_links(
        shear_kN=V,
        breadth_mm=b,
        effective_depth_mm=d,
        fcu_N_mm2=fcu_N_mm2,
        fyv_N_mm2=fy_N_mm2,
        tension_steel_mm2=flexure.provided_tension_steel_mm2,
        link_diameter_mm=link_diameter_mm,
        link_legs=link_legs,
        provided_spacing_mm=select_standard_link_pitch(0.75 * d),
        maximum_tension_bar_distance_from_link_leg_mm=maximum_bar_distance,
        horizontal_spacing_between_link_legs_mm=horizontal_link_spacing,
    )
    support_limit = min(
        support_probe["link"]["required_or_maximum_spacing_mm"] or 0.0,
        0.75 * d,
    )
    selected_support_pitch = (
        _positive("support_link_spacing_mm", support_link_spacing_mm)
        if support_link_spacing_mm is not None
        else select_standard_link_pitch(0.9 * support_limit)
    )
    high_zone = design_beam_shear_links(
        shear_kN=V,
        breadth_mm=b,
        effective_depth_mm=d,
        fcu_N_mm2=fcu_N_mm2,
        fyv_N_mm2=fy_N_mm2,
        tension_steel_mm2=flexure.provided_tension_steel_mm2,
        link_diameter_mm=link_diameter_mm,
        link_legs=link_legs,
        provided_spacing_mm=selected_support_pitch,
        maximum_tension_bar_distance_from_link_leg_mm=maximum_bar_distance,
        horizontal_spacing_between_link_legs_mm=horizontal_link_spacing,
    )
    vc = high_zone["concrete_shear_stress_vc_N_mm2"]
    threshold_shear_kN = (vc + 0.4) * b * d / 1000.0
    transition_m = max(0.0, (V - threshold_shear_kN) / wu)
    support_zone_m = ceil(transition_m / 0.05) * 0.05 if transition_m else 0.0
    centre_shear_kN = max(0.0, V - wu * support_zone_m)
    centre_probe = design_beam_shear_links(
        shear_kN=centre_shear_kN,
        breadth_mm=b,
        effective_depth_mm=d,
        fcu_N_mm2=fcu_N_mm2,
        fyv_N_mm2=fy_N_mm2,
        tension_steel_mm2=flexure.provided_tension_steel_mm2,
        link_diameter_mm=link_diameter_mm,
        link_legs=link_legs,
        provided_spacing_mm=select_standard_link_pitch(0.75 * d),
        maximum_tension_bar_distance_from_link_leg_mm=maximum_bar_distance,
        horizontal_spacing_between_link_legs_mm=horizontal_link_spacing,
    )
    centre_limit = min(
        centre_probe["link"]["required_or_maximum_spacing_mm"] or 0.0,
        0.75 * d,
    )
    selected_span_pitch = (
        _positive("span_link_spacing_mm", span_link_spacing_mm)
        if span_link_spacing_mm is not None
        else select_standard_link_pitch(0.9 * centre_limit)
    )
    centre_zone = design_beam_shear_links(
        shear_kN=centre_shear_kN,
        breadth_mm=b,
        effective_depth_mm=d,
        fcu_N_mm2=fcu_N_mm2,
        fyv_N_mm2=fy_N_mm2,
        tension_steel_mm2=flexure.provided_tension_steel_mm2,
        link_diameter_mm=link_diameter_mm,
        link_legs=link_legs,
        provided_spacing_mm=selected_span_pitch,
        maximum_tension_bar_distance_from_link_leg_mm=maximum_bar_distance,
        horizontal_spacing_between_link_legs_mm=horizontal_link_spacing,
    )
    deflection = _effective_span_ratio_check(
        effective_span_mm=L * 1000.0,
        effective_depth_mm=d,
        basic_ratio=20.0,
        moment_kNm=M,
        breadth_mm=b,
        fy_N_mm2=fy_N_mm2,
        as_required_mm2=flexure.required_tension_steel_mm2,
        as_provided_mm2=flexure.provided_tension_steel_mm2,
        redistribution_ratio=beta_b,
    )
    return {
        "member_type": "reinforced_concrete_beam",
        "member_mark": mark,
        "code_route": CODE_ID,
        "code_clauses": ["2.4.3.1 Table 2.1", "3.4.4.4", "3.4.5.2–3.4.5.5", "3.4.6", "3.12.5.3", "3.12.11.1–3.12.11.2"],
        "analysis_scope": "simply_supported_rectangular_beam_under_uniformly_distributed_load",
        "geometry": {
            "effective_span_m": L,
            "breadth_mm": b,
            "overall_depth_mm": h,
            "effective_depth_mm": d,
            "cover_mm": cover,
            "link_diameter_mm": link_diameter_mm,
        },
        "load_takedown": {
            "slab_dead_line_load_kN_m": slab_dead_line,
            "masonry_wall_line_load_kN_m": wall_dead_line,
            "beam_self_weight_kN_m": beam_dead_line,
            "Gk_total_kN_m": Gk,
            "Qk_total_kN_m": Qk,
            "ultimate_udl_kN_m": wu,
            "wall_unit_weight_is_project_evidence_not_a_default": True,
        },
        "analysis": {
            "support_reaction_kN_each": V,
            "maximum_sagging_moment_kNm": M,
            "maximum_shear_kN_at_support_face": V,
            "moment_model": "wL^2/8",
            "shear_model": "wL/2",
        },
        "reinforcement_selection": reinforcement_selection,
        "flexure": asdict(flexure),
        "shear_detailing": {
            "longitudinal_tension_bar_distance_to_nearest_link_leg_mm": maximum_bar_distance,
            "link_leg_geometry": link_geometry,
            "support_zone": {
                "length_from_each_support_m": support_zone_m,
                "selected_link_spacing_mm": selected_support_pitch,
                "link_design": high_zone,
            },
            "central_zone": {
                "length_m": max(0.0, L - 2.0 * support_zone_m),
                "selected_link_spacing_mm": selected_span_pitch,
                "link_design": centre_zone,
            },
            "zone_logic": "Uniform-load shear decreases linearly away from the support. The support zone is extended to the first 50 mm increment where v <= vc + 0.4; the central zone still retains minimum links because this is a structural beam.",
        },
        "deflection_screen": deflection,
        "tension_face_explanation": {
            "midspan": "Positive sagging moment places the bottom fibre in tension, so the main calculated bars are at the bottom.",
            "supports": "This model assumes simple supports and has no calculated negative support moment. Continuous-frame top bars must be designed from the support hogging-moment envelope, not copied from this simple-span detail.",
        },
        "overall_calculation_status": (
            "member_checks_pass_but_connection_global_and_durability_checks_remain"
            if flexure.flexural_check == "pass"
            and flexure.detailing_check == "pass"
            and high_zone["link"]["spacing_check"] == "pass"
            and high_zone["link"]["horizontal_leg_spacing_check"] == "pass"
            and centre_zone["link"]["spacing_check"] == "pass"
            and centre_zone["link"]["horizontal_leg_spacing_check"] == "pass"
            and deflection["check"] == "pass"
            else "fail_or_incomplete"
        ),
        "not_checked": [
            "continuous-frame moments and beam-column joint actions",
            "torsion and eccentric support effects",
            "lateral stability of compression flange",
            "anchorage, laps, bar curtailment and support bearing",
            "crack-width check under unusual exposure or spacing conditions",
            "fire resistance and durability cover selection",
            "vibration and floor-system interaction",
            "construction-stage formwork and falsework",
        ],
    }


def design_continuous_beam_table35_bs8110(
    *,
    mark: str,
    span_m: float,
    span_count: int,
    Gk_kN_m: float,
    Qk_kN_m: float,
    breadth_mm: float,
    overall_depth_mm: float,
    effective_depth_mm: float,
    fcu_N_mm2: float,
    fy_N_mm2: float,
    cover_mm: float,
    aggregate_size_mm: float,
    link_diameter_mm: float,
    provided_bars_by_station: Mapping[str, tuple[int, float]] | None = None,
    span_variation_percent: float,
    udl_only_confirmed: bool,
    same_characteristic_loading_each_span_confirmed: bool,
    support_link_spacing_mm: float | None = None,
) -> dict[str, Any]:
    """Use BS 8110 Table 3.5 for >=3 near-equal spans with substantially UDL loading."""
    if not mark.strip():
        raise ValueError("beam mark must not be empty")
    L = _positive("span_m", span_m)
    if not isinstance(span_count, int) or span_count < 3:
        raise ValueError("Table 3.5 requires three or more spans")
    variation = _nonnegative("span_variation_percent", span_variation_percent)
    if variation > 15.0:
        raise ValueError("Table 3.5 requires span-length variation not to exceed 15% of the longest span")
    if not udl_only_confirmed:
        raise ValueError("Table 3.5 route requires loads substantially uniformly distributed over the spans")
    if not same_characteristic_loading_each_span_confirmed:
        raise ValueError("Table 3.5 simplified route requires confirmation of the same characteristic loading on each span")
    Gk = _positive("Gk_kN_m", Gk_kN_m)
    Qk = _nonnegative("Qk_kN_m", Qk_kN_m)
    if Qk > Gk:
        raise ValueError("Table 3.5 route requires characteristic imposed load not to exceed dead load")
    b = _positive("breadth_mm", breadth_mm)
    h = _positive("overall_depth_mm", overall_depth_mm)
    d = _positive("effective_depth_mm", effective_depth_mm)
    fcu = _positive("fcu_N_mm2", fcu_N_mm2)
    fy = _positive("fy_N_mm2", fy_N_mm2)
    cover = _nonnegative("cover_mm", cover_mm)
    agg = _positive("aggregate_size_mm", aggregate_size_mm)
    link_dia = _positive("link_diameter_mm", link_diameter_mm)

    wu = 1.4 * Gk + 1.6 * Qk
    F = wu * L
    stations = {
        "end_span_sagging": {"coefficient": 0.09, "face": "bottom", "bar_key": "end_span_sagging"},
        "first_interior_support_hogging": {"coefficient": 0.11, "face": "top", "bar_key": "first_interior_support_hogging"},
        "middle_span_sagging": {"coefficient": 0.07, "face": "bottom", "bar_key": "middle_span_sagging"},
        "interior_support_hogging": {"coefficient": 0.08, "face": "top", "bar_key": "interior_support_hogging"},
    }
    design_stations: dict[str, Any] = {}
    selected_bar_map: dict[str, tuple[int, float]] = {}
    maximum_bar_distance = 0.0
    for name, station in stations.items():
        M = station["coefficient"] * F * L
        required = required_rectangular_tension_steel(
            moment_kNm=M,
            breadth_mm=b,
            overall_depth_mm=h,
            effective_depth_mm=d,
            fcu_N_mm2=fcu,
            fy_N_mm2=fy,
            redistribution_ratio=1.0,
        )
        selection = None
        if provided_bars_by_station is None:
            selection = select_single_layer_tension_bars(
                required_area_mm2=required["required_after_minimum_mm2"],
                breadth_mm=b,
                overall_depth_mm=h,
                cover_mm=cover,
                link_diameter_mm=link_dia,
                aggregate_size_mm=agg,
                fy_N_mm2=fy,
                redistribution_ratio=1.0,
            )
            count = int(selection["selected"]["bar_count"])
            dia = float(selection["selected"]["bar_diameter_mm"])
        else:
            if station["bar_key"] not in provided_bars_by_station:
                raise ValueError(f"Missing reinforcement selection for station {name}")
            count, dia = provided_bars_by_station[station["bar_key"]]
        selected_bar_map[station["bar_key"]] = (count, dia)
        maximum_bar_distance = max(
            maximum_bar_distance,
            _two_leg_bar_distance_estimate_mm(
                breadth_mm=b,
                cover_mm=cover,
                link_diameter_mm=link_dia,
                longitudinal_bar_diameter_mm=dia,
            ),
        )
        flexure = design_rectangular_flexure(
            moment_kNm=M,
            breadth_mm=b,
            overall_depth_mm=h,
            effective_depth_mm=d,
            fcu_N_mm2=fcu,
            fy_N_mm2=fy,
            provided_bar_count=count,
            provided_bar_diameter_mm=dia,
            cover_mm=cover,
            link_diameter_mm=link_dia,
            aggregate_size_mm=agg,
            redistribution_ratio=1.0,
        )
        design_stations[name] = {
            "moment_coefficient": station["coefficient"],
            "moment_kNm": M,
            "reinforcement_face": station["face"],
            "bar_selection": selection,
            "flexure": asdict(flexure),
        }

    # The first interior support governs shear for the three-span pattern.
    Vmax = 0.60 * F
    support_As = design_stations["first_interior_support_hogging"]["flexure"]["provided_tension_steel_mm2"]
    link_geometry = _required_transverse_link_legs(
        breadth_mm=b,
        cover_mm=cover,
        link_diameter_mm=link_dia,
        effective_depth_mm=d,
    )
    link_legs = int(link_geometry["required_vertical_link_legs"])
    horizontal_link_spacing = float(link_geometry["horizontal_leg_spacing_mm"])
    link_pitch_probe = select_standard_link_pitch(0.75 * d)
    shear_probe = design_beam_shear_links(
        shear_kN=Vmax,
        breadth_mm=b,
        effective_depth_mm=d,
        fcu_N_mm2=fcu,
        fyv_N_mm2=fy,
        tension_steel_mm2=support_As,
        link_diameter_mm=link_dia,
        link_legs=link_legs,
        provided_spacing_mm=link_pitch_probe,
        maximum_tension_bar_distance_from_link_leg_mm=maximum_bar_distance,
        horizontal_spacing_between_link_legs_mm=horizontal_link_spacing,
    )
    allowed_pitch = shear_probe["link"]["required_or_maximum_spacing_mm"]
    if allowed_pitch is None or allowed_pitch <= 0:
        raise ValueError("Table 3.5 governing support shear is outside the implemented link-design route")
    selected_pitch = (
        _positive("support_link_spacing_mm", support_link_spacing_mm)
        if support_link_spacing_mm is not None
        else select_standard_link_pitch(0.9 * min(allowed_pitch, 0.75 * d))
    )
    shear = design_beam_shear_links(
        shear_kN=Vmax,
        breadth_mm=b,
        effective_depth_mm=d,
        fcu_N_mm2=fcu,
        fyv_N_mm2=fy,
        tension_steel_mm2=support_As,
        link_diameter_mm=link_dia,
        link_legs=link_legs,
        provided_spacing_mm=selected_pitch,
        maximum_tension_bar_distance_from_link_leg_mm=maximum_bar_distance,
        horizontal_spacing_between_link_legs_mm=horizontal_link_spacing,
    )
    end_span_flexure = design_stations["end_span_sagging"]["flexure"]
    deflection = _effective_span_ratio_check(
        effective_span_mm=L * 1000.0,
        effective_depth_mm=d,
        basic_ratio=26.0,
        moment_kNm=design_stations["end_span_sagging"]["moment_kNm"],
        breadth_mm=b,
        fy_N_mm2=fy,
        as_required_mm2=end_span_flexure["required_tension_steel_mm2"],
        as_provided_mm2=end_span_flexure["provided_tension_steel_mm2"],
        redistribution_ratio=1.0,
    )
    return {
        "member_type": "reinforced_concrete_continuous_beam",
        "member_mark": mark,
        "code_route": CODE_ID,
        "code_clauses": ["3.4.3 Table 3.5", "3.4.4.4", "3.4.5.2–3.4.5.5"],
        "analysis_scope": "three_or_more_approximately_equal_spans_substantially_uniformly_loaded",
        "eligibility": {
            "span_count": span_count,
            "span_variation_percent": variation,
            "span_variation_limit_percent": 15.0,
            "Qk_not_greater_than_Gk": Qk <= Gk,
            "UDL_only_confirmed": udl_only_confirmed,
            "same_characteristic_loading_each_span_confirmed": same_characteristic_loading_each_span_confirmed,
            "table_3_5_redistribution": "No further redistribution is allowed after using Table 3.5.",
        },
        "load": {"Gk_kN_m": Gk, "Qk_kN_m": Qk, "wu_kN_m": wu, "F_total_per_span_kN": F},
        "geometry": {"span_m": L, "breadth_mm": b, "overall_depth_mm": h, "effective_depth_mm": d},
        "moment_design_stations": design_stations,
        "selected_reinforcement_by_station": selected_bar_map,
        "shear": {
            "maximum_table_3_5_support_shear_kN": Vmax,
            "link_leg_geometry": link_geometry,
            "governing_link_design": shear,
            "selected_detail": f"{link_legs}-legged Y{link_dia:g} links at {selected_pitch:g} mm throughout, governed by the first interior support; this uniform schedule remains subject to support anchorage, link shape and full shear-envelope review.",
            "maximum_tension_bar_distance_from_link_leg_mm": maximum_bar_distance,
        },
        "deflection_screen": deflection,
        "placement_explanation": {
            "bottom_bars": "Sagging (positive) span moments put the bottom face in tension.",
            "top_bars": "Hogging (negative) support moments put the top face in tension.",
            "why_diameters_differ": "Each station has a different design moment. Required As is calculated at each station; the selected bar count/diameter is the smallest provided arrangement chosen for that station that passes the checks, subject to practical bar layout.",
        },
        "overall_calculation_status": (
            "table_3_5_flexure_and_governing_shear_checks_pass"
            if all(item["flexure"]["flexural_check"] == "pass" and item["flexure"]["detailing_check"] == "pass" for item in design_stations.values())
            and shear["link"]["spacing_check"] == "pass"
            and shear["link"]["horizontal_leg_spacing_check"] == "pass"
            and deflection["check"] == "pass"
            else "fail_or_incomplete"
        ),
        "not_checked": [
            "non-uniform or patterned loading",
            "unequal spans above 15%",
            "Qk greater than Gk",
            "torsion and support eccentricity",
            "beam-column joint and anchorage detailing",
            "deflection, crack width, vibration and fire resistance",
            "lateral stability and construction-stage temporary works",
        ],
    }


def design_continuous_one_way_slab_table312_bs8110(
    *,
    mark: str,
    span_m: float,
    bay_width_m: float,
    slab_thickness_mm: float,
    cover_mm: float,
    aggregate_size_mm: float,
    slab_self_weight_kN_m2: float,
    finishes_kN_m2: float,
    ceiling_services_kN_m2: float,
    imposed_load_kN_m2: float,
    fcu_N_mm2: float,
    fy_N_mm2: float,
    main_bar_diameter_mm: float,
    main_bar_spacing_mm: float,
    distribution_bar_diameter_mm: float,
    distribution_bar_spacing_mm: float,
    span_count: int,
    approximately_equal_spans_confirmed: bool,
    uniformly_distributed_loading_confirmed: bool,
    all_spans_at_maximum_ultimate_load_confirmed: bool,
    end_support_condition: str,
    top_bar_diameter_mm: float | None = None,
    top_bar_spacing_mm: float | None = None,
) -> dict[str, Any]:
    """Design a one-way continuous slab strip using BS 8110-1 Table 3.12.

    The Table 3.12 load simplification is only available when each bay area is
    >30 m², Qk/Gk <=1.25 and Qk <=5 kN/m², with approximately equal spans and
    predominantly uniformly distributed loading. This function does not design
    two-way, flat, ribbed, punching-shear or opening/discontinuity cases.
    """
    if not mark.strip():
        raise ValueError("slab mark must not be empty")
    if end_support_condition not in {"simple", "continuous"}:
        raise ValueError("end_support_condition must be simple or continuous")
    if not isinstance(span_count, int) or span_count < 2:
        raise ValueError("Table 3.12 route requires a continuous one-way slab with at least two spans")
    if not approximately_equal_spans_confirmed:
        raise ValueError("Table 3.12 route requires confirmation that spans are approximately equal")
    if not uniformly_distributed_loading_confirmed:
        raise ValueError("Table 3.12 route requires substantially uniformly distributed loading")
    if not all_spans_at_maximum_ultimate_load_confirmed:
        raise ValueError("Table 3.12 single-load simplification requires all spans loaded with the maximum design ultimate load")
    L = _positive("span_m", span_m)
    width = _positive("bay_width_m", bay_width_m)
    h = _positive("slab_thickness_mm", slab_thickness_mm)
    cover = _nonnegative("cover_mm", cover_mm)
    agg = _positive("aggregate_size_mm", aggregate_size_mm)
    Gk = (
        _positive("slab_self_weight_kN_m2", slab_self_weight_kN_m2)
        + _nonnegative("finishes_kN_m2", finishes_kN_m2)
        + _nonnegative("ceiling_services_kN_m2", ceiling_services_kN_m2)
    )
    Qk = _nonnegative("imposed_load_kN_m2", imposed_load_kN_m2)
    fcu = _positive("fcu_N_mm2", fcu_N_mm2)
    fy = _positive("fy_N_mm2", fy_N_mm2)
    main_dia = _positive("main_bar_diameter_mm", main_bar_diameter_mm)
    main_s = _positive("main_bar_spacing_mm", main_bar_spacing_mm)
    top_dia = _positive(
        "top_bar_diameter_mm",
        top_bar_diameter_mm if top_bar_diameter_mm is not None else main_dia,
    )
    top_s = _positive(
        "top_bar_spacing_mm",
        top_bar_spacing_mm if top_bar_spacing_mm is not None else main_s,
    )
    dist_dia = _positive("distribution_bar_diameter_mm", distribution_bar_diameter_mm)
    dist_s = _positive("distribution_bar_spacing_mm", distribution_bar_spacing_mm)
    min_ratio = _minimum_flexural_ratio(fy)

    bay_area = L * width
    if bay_area <= 30.0:
        raise ValueError("Table 3.12 simplification requires each one-way bay area to exceed 30 m²")
    if Qk / Gk > 1.25 or Qk > 5.0:
        raise ValueError("Table 3.12 load simplification conditions are not satisfied")

    d = h - cover - main_dia / 2.0
    if d <= 0:
        raise ValueError("effective slab depth must be positive")
    wu = 1.4 * Gk + 1.6 * Qk
    F_per_span_strip = wu * L  # kN on a one-metre-wide strip; Table 3.12 uses F*l
    end_support_coefficient = -0.04 if end_support_condition == "continuous" else 0.0
    end_span_coefficient = 0.075 if end_support_condition == "continuous" else 0.086
    coeffs = {
        "end_support": end_support_coefficient,
        "end_span_sagging": end_span_coefficient,
        "first_interior_support_hogging": -0.086,
        "middle_span_sagging": 0.063,
        "interior_support_hogging": -0.063,
    }

    main_As = bar_area_mm2(main_dia) * 1000.0 / main_s
    top_As = bar_area_mm2(top_dia) * 1000.0 / top_s
    dist_As = bar_area_mm2(dist_dia) * 1000.0 / dist_s
    As_min = min_ratio * 1000.0 * h / (1.0 + min_ratio)
    stations: dict[str, Any] = {}
    max_bottom_required = 0.0
    max_bottom_flexural_required = 0.0
    max_top_required = 0.0
    for name, coefficient in coeffs.items():
        M = abs(coefficient * F_per_span_strip * L)
        if M == 0.0:
            K = 0.0
            z = 0.95 * d
            as_req = 0.0
        else:
            K = M * 1_000_000.0 / (1000.0 * d**2 * fcu)
            if K > FLEXURE_K_LIMIT:
                raise NotImplementedError(
                    f"Slab station {name} exceeds the singly-reinforced K limit."
                )
            z = min(d * (0.5 + sqrt(0.25 - K / 0.9)), 0.95 * d)
            as_req = M * 1_000_000.0 / (0.87 * fy * z)
        required_with_min = max(as_req, As_min)
        face = "top" if coefficient < 0 else "bottom"
        if face == "top":
            max_top_required = max(max_top_required, required_with_min)
            supplied_at_face = top_As
        else:
            max_bottom_required = max(max_bottom_required, required_with_min)
            max_bottom_flexural_required = max(max_bottom_flexural_required, as_req)
            supplied_at_face = main_As
        stations[name] = {
            "moment_coefficient": coefficient,
            "moment_kNm_per_m": M,
            "tension_face": face,
            "K": K,
            "lever_arm_mm": z,
            "required_steel_from_flexure_mm2_per_m": as_req,
            "minimum_steel_mm2_per_m": As_min,
            "required_after_minimum_mm2_per_m": required_with_min,
            "provided_steel_at_tension_face_mm2_per_m": supplied_at_face,
            "station_check": "pass" if supplied_at_face >= required_with_min else "fail",
        }

    main_spacing_clear = main_s - main_dia
    top_spacing_clear = top_s - top_dia
    dist_spacing_clear = dist_s - dist_dia
    max_clear = min(3.0 * d, 750.0)
    min_clear = agg + 5.0
    main_check = (
        "pass"
        if main_As >= max_bottom_required and min_clear <= main_spacing_clear <= max_clear
        else "fail"
    )
    top_check = (
        "pass"
        if top_As >= max_top_required and min_clear <= top_spacing_clear <= max_clear
        else "fail"
    )
    dist_check = (
        "pass"
        if dist_As >= As_min and min_clear <= dist_spacing_clear <= max_clear
        else "fail"
    )

    simple_end_support_detail = None
    if end_support_condition == "simple":
        end_support_required = max(0.5 * max_bottom_required, As_min)
        simple_end_support_detail = {
            "required_top_steel_mm2_per_m": end_support_required,
            "provided_top_steel_mm2_per_m": top_As,
            "extension_into_span_mm": max(0.15 * L * 1000.0, 45.0 * top_dia),
            "full_effective_tensile_anchorage_into_support_required": True,
            "code_scope": "BS 8110-1:1997 clause 3.12.10.3.2 applies where simple support was assumed in moment assessment; it is not a universal interior-support rule.",
            "check": "pass" if top_As >= end_support_required else "fail",
        }

    F_total_per_metre_strip = F_per_span_strip
    outer_shear_coefficient = 0.4 if end_support_condition == "simple" else 0.46
    shear_cases = {
        "outer_support": outer_shear_coefficient * F_total_per_metre_strip,
        "first_interior_support": 0.6 * F_total_per_metre_strip,
        "interior_support": 0.5 * F_total_per_metre_strip,
    }
    shear_strength, shear_rho = _vc_bs8110(
        As_mm2=main_As,
        breadth_mm=1000.0,
        effective_depth_mm=d,
        fcu_N_mm2=fcu,
        links_provide_minimum_resistance=False,
    )
    shear_results = {
        name: {
            "design_shear_kN_per_m_strip": shear_kN,
            "design_shear_stress_N_mm2": shear_kN * 1000.0 / (1000.0 * d),
            "concrete_shear_stress_vc_N_mm2": shear_strength,
            "steel_ratio_for_shear_100As_over_bvd": shear_rho,
            "check": (
                "pass_no_shear_reinforcement_required"
                if shear_kN * 1000.0 / (1000.0 * d) <= shear_strength
                else "fail_shear_reinforcement_design_not_implemented"
            ),
        }
        for name, shear_kN in shear_cases.items()
    }
    shear_screen_status = (
        "pass"
        if all(item["check"] == "pass_no_shear_reinforcement_required" for item in shear_results.values())
        else "fail_or_escalate"
    )

    fs = 2.0 * fy * max_bottom_flexural_required / (3.0 * main_As)
    m_over_bd2 = (
        stations["end_span_sagging"]["moment_kNm_per_m"] * 1_000_000.0
        / (1000.0 * d**2)
    )
    modifier = min(2.0, 0.55 + (477.0 - fs) / (120.0 * (0.9 + m_over_bd2)))
    permissible_ratio = 26.0 * modifier
    actual_ratio = L * 1000.0 / d
    return {
        "member_type": "reinforced_concrete_one_way_continuous_slab",
        "member_mark": mark,
        "code_route": CODE_ID,
        "code_clauses": ["3.5.2.3", "3.5.2.4 Table 3.12", "3.5.7", "3.12.5.3", "3.12.9", "3.12.10.3", "3.12.11.1", "3.12.11.2.7"],
        "analysis_scope": "three_equal_or_approximately_equal_one_way_spans_under_uniform_load",
        "eligibility": {
            "bay_area_m2": bay_area,
            "bay_area_exceeds_30m2": bay_area > 30.0,
            "Qk_over_Gk": Qk / Gk,
            "Qk_not_greater_than_1_25_Gk": Qk / Gk <= 1.25,
            "Qk_not_greater_than_5_kN_m2": Qk <= 5.0,
            "end_support_condition": end_support_condition,
            "span_count": span_count,
            "approximately_equal_spans_confirmed": approximately_equal_spans_confirmed,
            "uniformly_distributed_loading_confirmed": uniformly_distributed_loading_confirmed,
            "all_spans_at_maximum_ultimate_load_confirmed": all_spans_at_maximum_ultimate_load_confirmed,
            "table_3_12_includes_code_20_percent_support_moment_reduction": True,
        },
        "loads": {"Gk_kN_m2": Gk, "Qk_kN_m2": Qk, "ultimate_load_kN_m2": wu},
        "geometry": {"span_m": L, "bay_width_m": width, "thickness_mm": h, "effective_depth_mm": d},
        "moment_design_stations": stations,
        "shear_screen": {
            "method": "BS 8110 Table 3.12 one-way slab support shear coefficients checked against concrete shear resistance without shear links",
            "stations": shear_results,
            "overall": shear_screen_status,
            "note": "Where the screen fails, solid-slab shear-reinforcement design per clause 3.5.5/Table 3.16 is not implemented and ASTER must stop for a separate design.",
        },
        "reinforcement": {
            "main_bars": {
                "position": "bottom at sagging spans",
                "bar_designation": f"Y{main_dia:g}",
                "spacing_mm": main_s,
                "provided_area_mm2_per_m": main_As,
                "maximum_required_steel_over_positive_moment_stations_mm2_per_m": max_bottom_required,
                "minimum_area_mm2_per_m": As_min,
                "clear_spacing_mm": main_spacing_clear,
                "minimum_clear_spacing_mm": min_clear,
                "maximum_clear_spacing_mm": max_clear,
                "check": main_check,
            },
            "top_support_bars_for_negative_moment": {
                "position": "top over supports where Table 3.12 gives hogging moment",
                "bar_designation": f"Y{top_dia:g}",
                "spacing_mm": top_s,
                "provided_area_mm2_per_m": top_As,
                "maximum_required_steel_over_negative_moment_stations_mm2_per_m": max_top_required,
                "clear_spacing_mm": top_spacing_clear,
                "check": top_check,
                "curtailment_and_anchorage": "Must be detailed from the actual moment envelope, support geometry and clauses 3.12.9–3.12.10. Do not assume a universal L/4 or L/5 extension.",
                "conditional_simple_end_support_detail": simple_end_support_detail,
            },
            "distribution_bars": {
                "position": "transverse to the main one-way span reinforcement",
                "bar_designation": f"Y{dist_dia:g}",
                "spacing_mm": dist_s,
                "provided_area_mm2_per_m": dist_As,
                "minimum_area_mm2_per_m": As_min,
                "clear_spacing_mm": dist_spacing_clear,
                "minimum_clear_spacing_mm": min_clear,
                "maximum_clear_spacing_mm": max_clear,
                "check": dist_check,
                "two_way_warning": "For a two-way slab, both directions require primary flexural design; the second direction is not merely distribution steel.",
            },
        },
        "deflection_screen": {
            "actual_L_over_d": actual_ratio,
            "basic_continuous_ratio": 26.0,
            "tension_steel_stress_N_mm2": fs,
            "modification_factor": modifier,
            "modified_permissible_ratio": permissible_ratio,
            "check": "pass" if actual_ratio <= permissible_ratio else "fail",
        },
        "overall_calculation_status": (
            "table_3_12_member_flexure_minimum_steel_spacing_and_deflection_screen_pass"
            if main_check == "pass" and top_check == "pass" and dist_check == "pass"
            and actual_ratio <= permissible_ratio
            and shear_screen_status == "pass"
            and (simple_end_support_detail is None or simple_end_support_detail["check"] == "pass")
            else "fail_or_incomplete"
        ),
        "not_checked": [
            "two-way slab action and two-way moment coefficients",
            "concentrated loads and openings",
            "punching shear and flat-slab behaviour",
            "support torsion and corner torsion reinforcement",
            "effective anchorage into actual supporting beams/walls",
            "full crack-width check for unusual exposure",
            "fire resistance and durability cover selection",
            "construction-stage falsework and back-propping",
            "final bar curtailment lengths from full moment envelope",
        ],
    }


def design_rc_lintel_bs8110(
    *,
    mark: str,
    clear_opening_m: float,
    bearing_length_each_end_m: float,
    wall_thickness_m: float,
    masonry_height_above_m: float,
    verified_unit_weight_kN_m3: float,
    lintel_breadth_mm: float,
    lintel_depth_mm: float,
    cover_mm: float,
    main_bar_count: int,
    main_bar_diameter_mm: float,
    link_diameter_mm: float,
    link_spacing_mm: float,
    fcu_N_mm2: float,
    fy_N_mm2: float,
    aggregate_size_mm: float,
    unit_bearing_capacity_N_mm2: float | None = None,
) -> dict[str, Any]:
    """Design an RC lintel member; masonry bearing capacity remains a separate check."""
    clear = _positive("clear_opening_m", clear_opening_m)
    bearing = _positive("bearing_length_each_end_m", bearing_length_each_end_m)
    tw = _positive("wall_thickness_m", wall_thickness_m)
    wall_h = _positive("masonry_height_above_m", masonry_height_above_m)
    unit_weight = _positive("verified_unit_weight_kN_m3", verified_unit_weight_kN_m3)
    b = _positive("lintel_breadth_mm", lintel_breadth_mm)
    h = _positive("lintel_depth_mm", lintel_depth_mm)
    cover = _nonnegative("cover_mm", cover_mm)
    link_dia = _positive("link_diameter_mm", link_diameter_mm)
    link_pitch = _positive("link_spacing_mm", link_spacing_mm)
    agg = _positive("aggregate_size_mm", aggregate_size_mm)
    fcu = _positive("fcu_N_mm2", fcu_N_mm2)
    fy = _positive("fy_N_mm2", fy_N_mm2)

    effective_span = clear + bearing
    wall_line = tw * wall_h * unit_weight
    lintel_self_weight = (b / 1000.0) * (h / 1000.0) * 24.0
    Gk = wall_line + lintel_self_weight
    wu = 1.4 * Gk
    M = wu * effective_span**2 / 8.0
    V = wu * effective_span / 2.0
    d = h - cover - link_dia - main_bar_diameter_mm / 2.0

    flexure = design_rectangular_flexure(
        moment_kNm=M,
        breadth_mm=b,
        overall_depth_mm=h,
        effective_depth_mm=d,
        fcu_N_mm2=fcu,
        fy_N_mm2=fy,
        provided_bar_count=main_bar_count,
        provided_bar_diameter_mm=main_bar_diameter_mm,
        cover_mm=cover,
        link_diameter_mm=link_dia,
        aggregate_size_mm=agg,
        redistribution_ratio=1.0,
    )
    shear = design_beam_shear_links(
        shear_kN=V,
        breadth_mm=b,
        effective_depth_mm=d,
        fcu_N_mm2=fcu,
        fyv_N_mm2=fy,
        tension_steel_mm2=flexure.provided_tension_steel_mm2,
        link_diameter_mm=link_dia,
        link_legs=2,
        provided_spacing_mm=link_pitch,
        maximum_tension_bar_distance_from_link_leg_mm=10.0,
        structural_importance=True,
    )
    bearing_area_mm2 = b * bearing * 1000.0
    bearing_stress = V * 1000.0 / bearing_area_mm2
    bearing_check = (
        "not_checked_missing_masonry_design_capacity"
        if unit_bearing_capacity_N_mm2 is None
        else "pass" if bearing_stress <= unit_bearing_capacity_N_mm2 else "fail"
    )
    return {
        "member_type": "reinforced_concrete_lintel",
        "member_mark": mark,
        "code_route": CODE_ID,
        "code_clauses": ["3.4.4.4", "3.4.5 Table 3.7", "3.4.5.2–3.4.5.5", "3.12.5.3", "3.12.8"],
        "analysis_scope": "simply_supported_RC_lintel_with_uniform_masonry_line_load_only",
        "geometry": {
            "clear_opening_m": clear,
            "bearing_length_each_end_m": bearing,
            "effective_span_m": effective_span,
            "breadth_mm": b,
            "overall_depth_mm": h,
            "effective_depth_mm": d,
        },
        "load_takedown": {
            "wall_unit_weight_kN_m3": unit_weight,
            "wall_line_load_kN_m": wall_line,
            "lintel_self_weight_kN_m": lintel_self_weight,
            "Gk_kN_m": Gk,
            "ultimate_udl_kN_m": wu,
            "arch_action_assumed": False,
        },
        "analysis": {"moment_kNm": M, "support_shear_kN": V},
        "flexure": asdict(flexure),
        "shear": shear,
        "masonry_bearing": {
            "bearing_area_mm2": bearing_area_mm2,
            "bearing_stress_N_mm2": bearing_stress,
            "design_capacity_input_N_mm2": unit_bearing_capacity_N_mm2,
            "check": bearing_check,
            "warning": "A lintel section check is not a masonry bearing check. The actual unit type, tested properties, mortar, bearing detail and wall structural role must be resolved under the selected masonry route.",
        },
        "overall_calculation_status": (
            "RC_lintel_member_checks_pass_masonry_bearing_review_required"
            if flexure.flexural_check == "pass" and flexure.detailing_check == "pass" and shear["link"]["spacing_check"] == "pass" and bearing_check.startswith("not_checked")
            else "fail_or_incomplete"
        ),
        "not_checked": [
            "masonry unit strength, density class and mortar conformity beyond supplied density input",
            "masonry bearing resistance and local crushing",
            "wall stability, eccentricity and out-of-plane restraint",
            "floor/roof concentrated loads or arches above the opening",
            "RC jamb/support design",
            "fire resistance, exposure and cover selection",
            "full crack-width and deflection assessment",
            "anchorage into the actual jamb/support geometry",
        ],
    }


def design_bar_anchorage_bs8110(
    *,
    bar_diameter_mm: float,
    bar_count: int,
    fy_N_mm2: float,
    fcu_N_mm2: float,
    bar_type: str,
    stress_state: str = "tension",
) -> dict[str, Any]:
    """Calculate development length from BS 8110 clauses 3.12.8.2–3.12.8.4."""
    dia = _positive("bar_diameter_mm", bar_diameter_mm)
    fy = _positive("fy_N_mm2", fy_N_mm2)
    fcu = _positive("fcu_N_mm2", fcu_N_mm2)
    area = bar_area_mm2(dia, bar_count)
    if bar_type not in {"type_1_deformed", "type_2_deformed", "plain"}:
        raise ValueError("bar_type must be selected from the code bond categories")
    if stress_state not in {"tension", "compression"}:
        raise ValueError("stress_state must be tension or compression")
    beta_table = {
        ("plain", "tension"): 0.28,
        ("plain", "compression"): 0.35,
        ("type_1_deformed", "tension"): 0.40,
        ("type_1_deformed", "compression"): 0.50,
        ("type_2_deformed", "tension"): 0.50,
        ("type_2_deformed", "compression"): 0.63,
    }
    beta = beta_table[(bar_type, stress_state)]
    bond_stress = beta * sqrt(fcu)
    steel_force_N = 0.87 * fy * area
    equivalent_diameter = sqrt(bar_count) * dia
    length = steel_force_N / (pi * equivalent_diameter * bond_stress)
    minimum_lap = max(15.0 * dia, 300.0)
    return {
        "bar_count": bar_count,
        "bar_diameter_mm": dia,
        "bar_type": bar_type,
        "stress_state": stress_state,
        "bond_coefficient_beta": beta,
        "design_ultimate_bond_stress_N_mm2": bond_stress,
        "design_bar_force_N": steel_force_N,
        "calculated_development_length_mm": length,
        "minimum_lap_floor_mm": minimum_lap,
        "warning": "The calculated development length is not automatically the final lap length. Lap class, stress, bar position, percentage lapped, confinement, available anchorage, member geometry and Table 3.27 conditions must also be checked.",
    }


def design_lap_length_table327_bs8110(
    *,
    bar_diameter_mm: float,
    bar_count: int,
    fy_N_mm2: float,
    concrete_strength_class: str,
    bar_type: str,
    stress_state: str,
    top_cast_position_with_low_cover: bool = False,
    corner_or_close_lap: bool = False,
    clear_distance_between_adjacent_laps_mm: float | None = None,
    section_breadth_mm: float | None = None,
) -> dict[str, Any]:
    """Determine BS 8110 Table 3.27 lap length for the stated grade/type/class.

    The input flags represent actual detailing conditions and must be verified
    from the reinforcement drawing. This table route is implemented for
    Grade 250 plain bars and Grade 500 plain/deformed Type 1/Type 2 bars.
    """
    dia = _positive("bar_diameter_mm", bar_diameter_mm)
    fy = _positive("fy_N_mm2", fy_N_mm2)
    if not isinstance(bar_count, int) or bar_count < 1:
        raise ValueError("bar_count must be a positive integer")
    if concrete_strength_class not in {"20/25", "25/30", "28/35", "32/40"}:
        raise ValueError("Concrete strength class must be one of the Table 3.27 classes")
    if stress_state not in {"tension", "compression"}:
        raise ValueError("stress_state must be tension or compression")
    if fy == 250:
        if bar_type != "plain":
            raise ValueError("Table 3.27 Grade 250 route is only implemented for plain bars")
        grade_key = "grade250_plain"
    elif fy == 500:
        if bar_type not in {"plain", "type_1_deformed", "type_2_deformed"}:
            raise ValueError("Unsupported Grade 500 Table 3.27 bar type")
        grade_key = f"grade500_{bar_type}"
    else:
        raise ValueError("Table 3.27 is implemented only for Grade 250 plain or Grade 500 bars")

    table = {
        "20/25": {
            "grade250_plain": {"tension": 43, "tension_1_4": 60, "tension_2_0": 85, "compression_anchorage": 34, "compression_lap": 43},
            "grade500_plain": {"tension": 79, "tension_1_4": 110, "tension_2_0": 157, "compression_anchorage": 63, "compression_lap": 79},
            "grade500_type_1_deformed": {"tension": 55, "tension_1_4": 77, "tension_2_0": 110, "compression_anchorage": 44, "compression_lap": 55},
            "grade500_type_2_deformed": {"tension": 44, "tension_1_4": 62, "tension_2_0": 88, "compression_anchorage": 35, "compression_lap": 44},
        },
        "25/30": {
            "grade250_plain": {"tension": 39, "tension_1_4": 55, "tension_2_0": 78, "compression_anchorage": 32, "compression_lap": 39},
            "grade500_plain": {"tension": 72, "tension_1_4": 100, "tension_2_0": 143, "compression_anchorage": 58, "compression_lap": 72},
            "grade500_type_1_deformed": {"tension": 50, "tension_1_4": 70, "tension_2_0": 100, "compression_anchorage": 40, "compression_lap": 50},
            "grade500_type_2_deformed": {"tension": 40, "tension_1_4": 56, "tension_2_0": 80, "compression_anchorage": 32, "compression_lap": 40},
        },
        "28/35": {
            "grade250_plain": {"tension": 36, "tension_1_4": 51, "tension_2_0": 72, "compression_anchorage": 29, "compression_lap": 36},
            "grade500_plain": {"tension": 67, "tension_1_4": 93, "tension_2_0": 133, "compression_anchorage": 53, "compression_lap": 67},
            "grade500_type_1_deformed": {"tension": 47, "tension_1_4": 65, "tension_2_0": 93, "compression_anchorage": 38, "compression_lap": 47},
            "grade500_type_2_deformed": {"tension": 38, "tension_1_4": 52, "tension_2_0": 75, "compression_anchorage": 30, "compression_lap": 38},
        },
        "32/40": {
            "grade250_plain": {"tension": 34, "tension_1_4": 48, "tension_2_0": 68, "compression_anchorage": 27, "compression_lap": 34},
            "grade500_plain": {"tension": 62, "tension_1_4": 87, "tension_2_0": 124, "compression_anchorage": 50, "compression_lap": 62},
            "grade500_type_1_deformed": {"tension": 44, "tension_1_4": 61, "tension_2_0": 81, "compression_anchorage": 35, "compression_lap": 44},
            "grade500_type_2_deformed": {"tension": 35, "tension_1_4": 49, "tension_2_0": 70, "compression_anchorage": 28, "compression_lap": 35},
        },
    }
    values = table[concrete_strength_class][grade_key]
    if stress_state == "compression":
        multiplier = values["compression_lap"]
        basis = "Table 3.27 compression lap length"
        anchorage_multiplier = values["compression_anchorage"]
        raw_length = multiplier * dia
        min_lap_floor = max(15.0 * dia, 300.0)
        calculated_length = max(raw_length, min_lap_floor)
        return {
            "stress_state": stress_state,
            "concrete_strength_class": concrete_strength_class,
            "reinforcement_grade_N_mm2": fy,
            "bar_type": bar_type,
            "bar_count": bar_count,
            "bar_diameter_mm": dia,
            "table_3_27_compression_anchorage_multiple": anchorage_multiplier,
            "table_3_27_compression_lap_multiple": multiplier,
            "minimum_lap_floor_mm": min_lap_floor,
            "calculated_compression_lap_mm": calculated_length,
            "calculated_compression_lap_multiple_after_floor": calculated_length / dia,
            "basis": basis,
            "not_checked": ["splice location/staggering", "bar congestion and lap layer 40% breadth limit", "transverse lap links for large bars and limited cover", "mechanical coupler qualification"],
        }

    if top_cast_position_with_low_cover and corner_or_close_lap:
        key, factor = "tension_2_0", 2.0
    elif top_cast_position_with_low_cover or corner_or_close_lap:
        key, factor = "tension_1_4", 1.4
    else:
        key, factor = "tension", 1.0

    if corner_or_close_lap:
        if clear_distance_between_adjacent_laps_mm is None or section_breadth_mm is None:
            raise ValueError(
                "Corner/close-lap condition requires clear_distance_between_adjacent_laps_mm "
                "and section_breadth_mm for review"
            )
        clear_lap = _nonnegative("clear_distance_between_adjacent_laps_mm", clear_distance_between_adjacent_laps_mm)
        breadth = _positive("section_breadth_mm", section_breadth_mm)
        if clear_lap >= max(75.0, 6.0 * dia):
            raise ValueError(
                "The provided lap spacing does not meet the defined close-lap threshold; "
                "set corner_or_close_lap=False only after checking the actual corner/cover clauses."
            )
        lap_layer_width = bar_count * dia
        if lap_layer_width > 0.40 * breadth:
            raise ValueError("Lap bars in one layer exceed 40% of the section breadth (3.12.8.14)")
    elif clear_distance_between_adjacent_laps_mm is not None:
        _nonnegative("clear_distance_between_adjacent_laps_mm", clear_distance_between_adjacent_laps_mm)

    multiplier = values[key]
    min_lap_floor = max(15.0 * dia, 300.0)
    calculated_length = max(multiplier * dia, min_lap_floor)
    return {
        "stress_state": stress_state,
        "concrete_strength_class": concrete_strength_class,
        "reinforcement_grade_N_mm2": fy,
        "bar_type": bar_type,
        "bar_count": bar_count,
        "bar_diameter_mm": dia,
        "top_cast_position_with_low_cover": top_cast_position_with_low_cover,
        "corner_or_close_lap": corner_or_close_lap,
        "table_3_27_multiplier": multiplier,
        "additional_factor": factor,
        "minimum_lap_floor_mm": min_lap_floor,
        "calculated_tension_lap_mm": calculated_length,
        "calculated_tension_lap_multiple_after_floor": calculated_length / dia,
        "basis": "BS 8110-1:1997 clauses 3.12.8.11–3.12.8.14 and Table 3.27",
        "not_checked": ["splice location away from high-stress zones", "staggering of parallel bars", "transverse links where large bars and limited cover conditions apply", "mechanical coupler qualification", "full lap development stress distribution"],
    }


def effective_hook_or_bend_anchorage_bs8110(
    *,
    bar_diameter_mm: float,
    internal_bend_radius_mm: float,
    straight_tail_mm: float,
    bend_angle_degrees: int,
) -> dict[str, float]:
    """Evaluate the code's effective anchorage contribution of a 90° or 180° bend."""
    dia = _positive("bar_diameter_mm", bar_diameter_mm)
    radius = _positive("internal_bend_radius_mm", internal_bend_radius_mm)
    tail = _nonnegative("straight_tail_mm", straight_tail_mm)
    if bend_angle_degrees == 180:
        radius_factor, cap_factor = 8.0, 24.0
    elif bend_angle_degrees == 90:
        radius_factor, cap_factor = 4.0, 12.0
    else:
        raise ValueError("Only 90° bends and 180° hooks are implemented")
    radius_contribution = min(radius_factor * radius, cap_factor * dia)
    centreline_radius = radius + dia / 2.0
    arc_length = centreline_radius * bend_angle_degrees * pi / 180.0
    actual_length = arc_length + max(tail, 4.0 * dia)
    effective = max(radius_contribution, actual_length)
    return {
        "radius_based_contribution_mm": radius_contribution,
        "actual_bar_length_in_bend_mm": actual_length,
        "effective_anchorage_contribution_mm": effective,
    }
