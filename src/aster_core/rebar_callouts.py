"""Project-legend-driven reinforcement callout interpretation.

This module parses notation only when the project drawing legend supplies the
pattern and bar-type mapping. It does not assume that Y universally establishes
a grade, or that bar area alone proves a column design.
"""
from __future__ import annotations

import math
import re
from dataclasses import asdict,dataclass
from typing import Any,Mapping


class RebarCalloutError(ValueError):
    """Raised when drawing reinforcement notation lacks sufficient legend data."""


@dataclass(frozen=True)
class ParsedLongitudinalBars:
    callout:str
    count:int
    nominal_diameter_mm:float
    area_per_bar_mm2:float
    total_area_mm2:float
    bar_type_token:str
    material_id:str
    material_grade:str
    product_standard:str
    legend_reference:str
    arrangement_status:str
    notes:tuple[str,...]

    def to_dict(self)->dict[str,Any]:
        return asdict(self)


@dataclass(frozen=True)
class ParsedTransverseLinks:
    callout:str
    bar_type_token:str
    nominal_diameter_mm:float
    spacing_mm:float
    material_id:str
    material_grade:str
    product_standard:str
    legend_reference:str
    leg_count_status:str
    notes:tuple[str,...]

    def to_dict(self)->dict[str,Any]:
        return asdict(self)


def _legend_rule(legend:Mapping[str,Any],name:str)->tuple[re.Pattern[str],dict[str,Any]]:
    raw_rule=legend.get(name)
    if not isinstance(raw_rule,Mapping):
        raise RebarCalloutError(f"Project legend must define {name}")
    pattern=str(raw_rule.get("pattern","")).strip()
    if not pattern:
        raise RebarCalloutError(f"Project legend {name}.pattern is required")
    try:
        compiled=re.compile(pattern)
    except re.error as exc:
        raise RebarCalloutError(f"Project legend {name}.pattern is invalid: {exc}") from exc
    required={"count","diameter","bar_type"} if name=="longitudinal_bars" else {"diameter","spacing","bar_type"}
    if not required.issubset(set(compiled.groupindex)):
        raise RebarCalloutError(f"{name}.pattern must define named groups {sorted(required)}")
    bar_types=raw_rule.get("bar_types")
    if not isinstance(bar_types,Mapping) or not bar_types:
        raise RebarCalloutError(f"Project legend {name}.bar_types must map bar tokens to product definitions")
    return compiled,dict(raw_rule)


def _bar_definition(rule:Mapping[str,Any],token:str)->dict[str,Any]:
    mapping=rule.get("bar_types",{})
    key=token.upper()
    definition=mapping.get(key)
    if not isinstance(definition,Mapping):
        raise RebarCalloutError(f"Bar type token {token!r} is not defined in the project drawing legend")
    fields=("material_id","material_grade","product_standard","legend_reference")
    missing=[field for field in fields if not str(definition.get(field,"")).strip()]
    if missing:
        raise RebarCalloutError(f"Legend definition for {token} is missing {', '.join(missing)}")
    return {field:str(definition[field]).strip() for field in fields}


def parse_longitudinal_bar_callout(
    callout:str,
    project_legend:Mapping[str,Any],
)->ParsedLongitudinalBars:
    value=str(callout).strip()
    if not value:
        raise RebarCalloutError("Longitudinal reinforcement callout is empty")
    pattern,rule=_legend_rule(project_legend,"longitudinal_bars")
    match=pattern.fullmatch(value)
    if match is None:
        raise RebarCalloutError("Callout does not match the explicitly supplied project longitudinal-bar notation")
    groups=match.groupdict()
    count=int(groups["count"])
    diameter=float(groups["diameter"])
    if count<1 or not math.isfinite(diameter) or diameter<=0:
        raise RebarCalloutError("Bar count and diameter must be positive")
    token=groups.get("bar_type","")
    definition=_bar_definition(rule,token)
    area=math.pi*diameter*diameter/4.0
    return ParsedLongitudinalBars(
        callout=value,
        count=count,
        nominal_diameter_mm=diameter,
        area_per_bar_mm2=area,
        total_area_mm2=area*count,
        bar_type_token=token,
        **definition,
        arrangement_status="not_interpreted_from_callout_alone",
        notes=(
            "Bar count, nominal diameter and project-legend product mapping were parsed.",
            "The callout alone does not establish bar coordinates, layers, clear spacing, cover, anchorage, laps, hooks or congestion.",
            "The bar-type meaning is taken only from the supplied drawing legend; token Y is not a universal grade declaration.",
        ),
    )


def parse_column_link_callout(
    callout:str,
    project_legend:Mapping[str,Any],
)->ParsedTransverseLinks:
    value=str(callout).strip()
    if not value:
        raise RebarCalloutError("Column link/tie callout is empty")
    pattern,rule=_legend_rule(project_legend,"transverse_links")
    match=pattern.fullmatch(value)
    if match is None:
        raise RebarCalloutError("Callout does not match the explicitly supplied project link/tie notation")
    groups=match.groupdict()
    diameter=float(groups["diameter"])
    spacing=float(groups["spacing"])
    if not math.isfinite(diameter) or diameter<=0 or not math.isfinite(spacing) or spacing<=0:
        raise RebarCalloutError("Link/tie diameter and spacing must be positive")
    token=groups.get("bar_type","")
    definition=_bar_definition(rule,token)
    return ParsedTransverseLinks(
        callout=value,
        bar_type_token=token,
        nominal_diameter_mm=diameter,
        spacing_mm=spacing,
        **definition,
        leg_count_status="unknown_until_detail_or_schedule_is_interpreted",
        notes=(
            "Link/tie diameter and spacing were parsed using the project legend.",
            "Leg count, shape, hook angle, anchorage, confinement zones and longitudinal bar restraint are not established by this callout alone.",
            "No generic code spacing limit is applied by this parser.",
        ),
    )


def compare_longitudinal_area_to_required(
    parsed:ParsedLongitudinalBars,
    required_area_mm2:float,
    *,
    required_area_source_reference:str,
)->dict[str,Any]:
    try:
        required=float(required_area_mm2)
    except (TypeError,ValueError) as exc:
        raise RebarCalloutError("required_area_mm2 must be numeric") from exc
    if not math.isfinite(required) or required<=0:
        raise RebarCalloutError("required_area_mm2 must be positive and finite")
    source=str(required_area_source_reference).strip()
    if not source:
        raise RebarCalloutError("required_area_source_reference is required")
    provided=parsed.total_area_mm2
    return {
        "status":"area_comparison_complete",
        "engineering_use_status":"steel_area_comparison_only_not_a_column_design_check",
        "callout":parsed.callout,
        "provided_steel_area_mm2":provided,
        "required_steel_area_mm2":required,
        "area_margin_mm2":provided-required,
        "area_ratio":provided/required,
        "area_only_result":"provided_area_meets_supplied_area_demand" if provided>=required else "provided_area_below_supplied_area_demand",
        "required_area_source_reference":source,
        "limitations":[
            "This compares longitudinal steel area only against the supplied required area.",
            "It does not verify axial/biaxial interaction, slenderness, second-order effects, bar layout, spacing, cover, links, confinement, anchorage, laps, fire, durability or constructability.",
            "A higher steel area does not automatically prove a better or code-compliant column.",
        ],
    }
