"""Transparent foundation demand checks using explicit geotechnical inputs.

No soil bearing capacity is inferred from a soil name. The module only compares
a stated design pressure with a stated, basis-compatible project input.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .site import SiteContext

PressureBasis = Literal["gross", "net"]


@dataclass(frozen=True)
class FoundationScenario:
    scenario_id: str
    foundation_type: str
    founding_depth_m: float
    loaded_area_m2: float
    service_load_kN: float
    design_contact_pressure_kPa: float
    design_pressure_basis: PressureBasis
    allowable_bearing_pressure_kPa: float | None
    allowable_pressure_basis: PressureBasis | None
    allowable_pressure_evidence: str
    settlement_mm: float | None
    settlement_limit_mm: float | None
    settlement_evidence: str
    assessment_horizon_years: int = 50
    settlement_assessment_horizon_years: int | None = None
    settlement_predictions_mm: tuple[tuple[int, float, str], ...] = ()
    settlement_limits_mm: tuple[tuple[int, float], ...] = ()

    def __post_init__(self) -> None:
        if self.founding_depth_m < 0 or self.loaded_area_m2 <= 0:
            raise ValueError("Foundation depth and loaded area are invalid")
        if self.service_load_kN < 0 or self.design_contact_pressure_kPa < 0:
            raise ValueError("Loads and pressures cannot be negative")
        if self.allowable_bearing_pressure_kPa is not None and self.allowable_bearing_pressure_kPa < 0:
            raise ValueError("Allowable bearing pressure cannot be negative")
        if self.assessment_horizon_years <= 0:
            raise ValueError("Assessment horizon must be a positive number of years")
        if self.settlement_assessment_horizon_years is not None and self.settlement_assessment_horizon_years <= 0:
            raise ValueError("Settlement assessment horizon must be positive")


def evaluate_foundation_scenario(scenario: FoundationScenario) -> dict[str, object]:
    """Compare explicit pressure/settlement values without deriving soil capacity."""
    issues: list[str] = []
    expected_pressure = scenario.service_load_kN / scenario.loaded_area_m2
    pressure_difference = abs(expected_pressure - scenario.design_contact_pressure_kPa)
    if pressure_difference > max(1.0, 0.02 * max(expected_pressure, scenario.design_contact_pressure_kPa)):
        issues.append(
            f"Entered contact pressure ({scenario.design_contact_pressure_kPa:g} kPa) does not reconcile with service load divided by loaded area ({expected_pressure:g} kPa); confirm gross/net effects and additional footing loads."
        )
    bearing_status = "not_assessable"
    utilisation = None
    if scenario.allowable_bearing_pressure_kPa is None:
        issues.append("Allowable bearing pressure is missing; soil resistance cannot be checked.")
    elif scenario.allowable_pressure_basis != scenario.design_pressure_basis:
        issues.append("Gross/net pressure bases differ; comparison is invalid until made consistent.")
    elif scenario.allowable_pressure_evidence not in {"verified_official", "independently_tested"}:
        issues.append("Allowable bearing pressure lacks accepted project evidence.")
    else:
        utilisation = scenario.design_contact_pressure_kPa / scenario.allowable_bearing_pressure_kPa if scenario.allowable_bearing_pressure_kPa else float("inf")
        bearing_status = "within_input_limit" if utilisation <= 1.0 else "exceeds_input_limit"

    settlement_status = "not_assessable"
    if scenario.settlement_assessment_horizon_years is not None and scenario.settlement_assessment_horizon_years != scenario.assessment_horizon_years:
        issues.append("Settlement prediction horizon differs from the selected foundation assessment horizon.")
    if scenario.settlement_mm is None or scenario.settlement_limit_mm is None:
        issues.append("Settlement prediction or project settlement limit is missing.")
    elif scenario.settlement_evidence not in {"independently_tested", "engineer_checked"}:
        issues.append("Settlement result is not marked as engineer-checked or independently tested.")
    else:
        settlement_status = "within_input_limit" if scenario.settlement_mm <= scenario.settlement_limit_mm else "exceeds_input_limit"

    return {
        "scenario_id": scenario.scenario_id,
        "foundation_type": scenario.foundation_type,
        "bearing_status": bearing_status,
        "bearing_utilisation": utilisation,
        "settlement_status": settlement_status,
        "issues": tuple(issues),
        "assessment_horizon_years": scenario.assessment_horizon_years,
        "service_load_kN": scenario.service_load_kN,
        "loaded_area_m2": scenario.loaded_area_m2,
        "pressure_from_load_and_area_kPa": expected_pressure,
        "entered_pressure_difference_kPa": pressure_difference,
        "design_approval": "not_provided",
        "note": "This is an input consistency and threshold comparison, not a geotechnical design or foundation recommendation.",
    }


def evaluate_foundation_on_site_profile(
    scenario: FoundationScenario,
    site_context: SiteContext,
) -> dict[str, object]:
    """Resolve the soil stratum at founding depth and compare reported limits.

    This consumes values already present in a site investigation; it does not
    derive allowable pressure from a soil classification or SPT value.
    """
    if site_context.soil_investigation_status not in {"field_investigation", "laboratory_tested"}:
        return {
            "scenario_id": scenario.scenario_id,
            "status": "not_assessable",
            "founding_stratum": None,
            "issues": ("A site-specific field geotechnical investigation is not recorded.",),
        }
    layer = next((item for item in site_context.soil_layers
                  if item.top_depth_m <= scenario.founding_depth_m < item.bottom_depth_m), None)
    if layer is None:
        return {
            "scenario_id": scenario.scenario_id,
            "status": "not_assessable",
            "founding_stratum": None,
            "issues": ("No characterised soil layer covers the selected founding depth.",),
        }
    if layer.allowable_bearing_pressure_kPa is None or layer.allowable_pressure_basis is None:
        return {
            "scenario_id": scenario.scenario_id,
            "status": "not_assessable",
            "founding_stratum": layer.description,
            "issues": ("The investigation record contains no allowable bearing pressure for the founding stratum.",),
        }
    if layer.evidence_status != "independently_tested" or not layer.investigation_reference or not site_context.soil_investigation_reference:
        return {
            "scenario_id": scenario.scenario_id,
            "status": "not_assessable",
            "founding_stratum": layer.description,
            "issues": ("The founding-stratum capacity is not marked as independently tested.",),
        }
    if scenario.design_pressure_basis != layer.allowable_pressure_basis:
        return {
            "scenario_id": scenario.scenario_id,
            "status": "not_assessable",
            "founding_stratum": layer.description,
            "issues": ("Foundation demand and reported allowable pressure use different gross/net bases.",),
        }
    allowable = layer.allowable_bearing_pressure_kPa
    utilisation = scenario.design_contact_pressure_kPa / allowable if allowable else float("inf")
    return {
        "scenario_id": scenario.scenario_id,
        "status": "within_reported_limit" if utilisation <= 1 else "exceeds_reported_limit",
        "founding_stratum": layer.description,
        "founding_depth_m": scenario.founding_depth_m,
        "allowable_bearing_pressure_kPa": allowable,
        "design_contact_pressure_kPa": scenario.design_contact_pressure_kPa,
        "utilisation": utilisation,
        "assessment_horizon_years": scenario.assessment_horizon_years,
        "settlement_status": "not_assessed_by_this_stratum_check",
        "note": "Reported pressure comparison only. This does not calculate capacity, settlement, groundwater effects, global stability or foundation design approval.",
    }


def evaluate_settlement_horizons(
    scenario: FoundationScenario,
    horizons_years: tuple[int, ...] = (15, 50, 70),
) -> tuple[dict[str, object], ...]:
    """Compare engineer-provided settlement predictions at requested time horizons.

    ASTER does not extrapolate between horizons or create a time-settlement
    curve from soil names. Missing predictions stay not_assessable.
    """
    if any(year <= 0 for year in horizons_years):
        raise ValueError("Settlement horizons must be positive years")
    predictions = {year: (value, evidence) for year, value, evidence in scenario.settlement_predictions_mm}
    limits = {year: value for year, value in scenario.settlement_limits_mm}
    results = []
    for year in horizons_years:
        if year not in predictions or year not in limits:
            results.append({
                "horizon_years": year,
                "status": "not_assessable",
                "predicted_settlement_mm": predictions.get(year, (None, None))[0],
                "allowable_settlement_mm": limits.get(year),
                "reason": "A prediction or project settlement limit is missing for this time horizon."
            })
            continue
        predicted, evidence = predictions[year]
        limit = limits[year]
        if predicted < 0 or limit <= 0:
            raise ValueError("Settlement prediction must be non-negative and allowable settlement positive")
        if evidence not in {"independently_tested", "engineer_checked"}:
            status = "not_assessable"
            reason = "Prediction is not marked engineer-checked or independently tested."
        else:
            status = "within_input_limit" if predicted <= limit else "exceeds_input_limit"
            reason = "Comparison of supplied prediction with supplied project limit only."
        results.append({
            "horizon_years": year,
            "status": status,
            "predicted_settlement_mm": predicted,
            "allowable_settlement_mm": limit,
            "utilisation": predicted / limit if limit else None,
            "evidence_status": evidence,
            "reason": reason,
        })
    return tuple(results)
