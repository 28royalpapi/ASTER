"""Research-only empirical model adapters with explicit calibration boundaries.

Models in this module are not ASTER design equations. Every result carries its
source, input domain and warning; callers must not use it as a construction
approval or a universal material prediction.
"""
from __future__ import annotations

from dataclasses import dataclass


INTERLAYER_BOND_2026_SOURCE = (
    "https://www.mdpi.com/1996-1944/19/7/1377"
)


@dataclass(frozen=True)
class ResearchEstimate:
    model_id: str
    estimate_name: str
    value: float
    unit: str
    source_url: str
    source_reported_r_squared: float | None
    calibration_reference: str
    domain: str
    status: str
    limitations: tuple[str, ...]


def estimate_interlayer_bond_from_2026_study(
    *,
    printing_interval_hours: float,
    air_temperature_c: float,
    relative_humidity_pct: float,
    wind_speed_m_s: float,
    calibration_match_confirmed: bool,
    calibration_reference: str,
) -> ResearchEstimate:
    """Apply the published regression only within its stated experiment ranges.

    Equation reported by the paper:
      f = 0.2948 t² - 1.2766 t - 0.0073 T + 0.93 RH + 1.7431 - 0.0461 v

    RH is a fraction [0, 1], interval is hours, temperature is °C, wind is m/s.
    The article reports R² = 0.9565. That fit statistic is not a guarantee of
    predictive accuracy for another mix, printer, site or material system.
    """
    if not calibration_match_confirmed:
        raise ValueError(
            "This research model requires an explicit confirmation that the "
            "project mix/material system and test configuration match the source study."
        )
    if not calibration_reference.strip():
        raise ValueError("A calibration/laboratory reference is required")
    if not 0 <= printing_interval_hours <= 2:
        raise ValueError("Research model is only exposed for 0–2 hour intervals")
    if not 10 <= air_temperature_c <= 30:
        raise ValueError("Research model temperature domain is 10–30 °C")
    if not 55 <= relative_humidity_pct <= 85:
        raise ValueError("Research model humidity domain is 55–85 percent")
    if not 0 <= wind_speed_m_s <= 2:
        raise ValueError("Research model wind domain is 0–2 m/s")

    rh_fraction = relative_humidity_pct / 100.0
    t = printing_interval_hours
    estimate = (
        0.2948 * t * t
        - 1.2766 * t
        - 0.0073 * air_temperature_c
        + 0.93 * rh_fraction
        + 1.7431
        - 0.0461 * wind_speed_m_s
    )
    return ResearchEstimate(
        model_id="interlayer-bond-2026-study-regression",
        estimate_name="interlayer splitting tensile strength",
        value=estimate,
        unit="MPa",
        source_url=INTERLAYER_BOND_2026_SOURCE,
        source_reported_r_squared=0.9565,
        calibration_reference=calibration_reference,
        domain="10–30 °C; 55–85% relative humidity; 0–2 m/s wind; 0–2 h printing interval",
        status="research_estimate_not_design_value",
        limitations=(
            "Only use when the project mix/material system and test configuration have been explicitly matched to the source experiment.",
            "The reported model is empirical and must not be generalised to other admixtures, binders, aggregates, printers, nozzle geometries or Nigerian sites without new calibration.",
            "The model does not account for substrate temperature, solar radiation, concrete temperature, surface moisture, pump residence time or all relevant process variables.",
            "The estimate is not a structural design strength, code value, acceptance threshold or approval to print.",
            "Confirm results with project-specific interlayer bond testing and qualified engineering review.",
        ),
    )
