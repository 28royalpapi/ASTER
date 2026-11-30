"""Evidence-aware concrete mix and 3D-print process qualification checks.

ASTER records a tested mix and checks a proposed job against its documented
qualification envelope. It never invents admixture dosage or water/binder
recommendations from weather alone.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .site import WeatherForecast, WeatherObservation


@dataclass(frozen=True)
class Admixture:
    product_name: str
    admixture_type: str
    manufacturer: str
    dosage_pct_of_binder: float
    supplier_min_pct: float | None
    supplier_max_pct: float | None
    trial_validated_min_pct: float | None
    trial_validated_max_pct: float | None
    technical_data_sheet: str | None

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Admixture":
        dosage = float(raw["dosage_pct_of_binder"])
        if dosage < 0:
            raise ValueError("Admixture dosage cannot be negative")
        def opt(name: str) -> float | None:
            return float(raw[name]) if raw.get(name) is not None else None
        return cls(
            product_name=str(raw["product_name"]),
            admixture_type=str(raw["admixture_type"]),
            manufacturer=str(raw["manufacturer"]),
            dosage_pct_of_binder=dosage,
            supplier_min_pct=opt("supplier_min_pct"),
            supplier_max_pct=opt("supplier_max_pct"),
            trial_validated_min_pct=opt("trial_validated_min_pct"),
            trial_validated_max_pct=opt("trial_validated_max_pct"),
            technical_data_sheet=raw.get("technical_data_sheet"),
        )


@dataclass(frozen=True)
class MixQualification:
    qualification_id: str
    mix_name: str
    binder_content_kg_m3: float
    water_content_kg_m3: float
    maximum_aggregate_size_mm: float
    admixtures: tuple[Admixture, ...]
    qualified_temperature_min_c: float | None
    qualified_temperature_max_c: float | None
    qualified_relative_humidity_min_pct: float | None
    qualified_relative_humidity_max_pct: float | None
    qualified_wind_max_m_s: float | None
    maximum_interlayer_interval_minutes: float | None
    measured_static_yield_stress_pa: float | None
    measured_dynamic_yield_stress_pa: float | None
    measured_open_time_minutes: float | None
    measured_interlayer_bond_mpa: float | None
    qualification_evidence_status: str
    laboratory_report_reference: str | None
    tested_printer_profile_ids: tuple[str, ...]

    @property
    def water_binder_ratio(self) -> float | None:
        if self.binder_content_kg_m3 <= 0:
            return None
        return self.water_content_kg_m3 / self.binder_content_kg_m3

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "MixQualification":
        binder = float(raw["binder_content_kg_m3"])
        water = float(raw["water_content_kg_m3"])
        aggregate = float(raw["maximum_aggregate_size_mm"])
        if binder <= 0 or water < 0 or aggregate <= 0:
            raise ValueError("Binder, water and aggregate inputs are invalid")
        def opt(name: str) -> float | None:
            return float(raw[name]) if raw.get(name) is not None else None
        return cls(
            qualification_id=str(raw["qualification_id"]),
            mix_name=str(raw["mix_name"]),
            binder_content_kg_m3=binder,
            water_content_kg_m3=water,
            maximum_aggregate_size_mm=aggregate,
            admixtures=tuple(Admixture.from_dict(x) for x in raw.get("admixtures", [])),
            qualified_temperature_min_c=opt("qualified_temperature_min_c"),
            qualified_temperature_max_c=opt("qualified_temperature_max_c"),
            qualified_relative_humidity_min_pct=opt("qualified_relative_humidity_min_pct"),
            qualified_relative_humidity_max_pct=opt("qualified_relative_humidity_max_pct"),
            qualified_wind_max_m_s=opt("qualified_wind_max_m_s"),
            maximum_interlayer_interval_minutes=opt("maximum_interlayer_interval_minutes"),
            measured_static_yield_stress_pa=opt("measured_static_yield_stress_pa"),
            measured_dynamic_yield_stress_pa=opt("measured_dynamic_yield_stress_pa"),
            measured_open_time_minutes=opt("measured_open_time_minutes"),
            measured_interlayer_bond_mpa=opt("measured_interlayer_bond_mpa"),
            qualification_evidence_status=str(raw.get("qualification_evidence_status", "unqualified")),
            laboratory_report_reference=raw.get("laboratory_report_reference"),
            tested_printer_profile_ids=tuple(raw.get("tested_printer_profile_ids", [])),
        )


def validate_mix_dosages(mix: MixQualification) -> tuple[str, ...]:
    issues: list[str] = []
    for item in mix.admixtures:
        if item.supplier_min_pct is None or item.supplier_max_pct is None:
            issues.append(f"{item.product_name}: supplier dosage range is missing.")
        elif not item.supplier_min_pct <= item.dosage_pct_of_binder <= item.supplier_max_pct:
            issues.append(f"{item.product_name}: dosage is outside the recorded supplier range.")
        if item.trial_validated_min_pct is None or item.trial_validated_max_pct is None:
            issues.append(f"{item.product_name}: no project trial range is recorded; compatibility is unverified.")
        elif not item.trial_validated_min_pct <= item.dosage_pct_of_binder <= item.trial_validated_max_pct:
            issues.append(f"{item.product_name}: dosage is outside the project trial-validated range.")
    return tuple(issues)


def evaluate_print_exposure(
    mix: MixQualification,
    weather: WeatherObservation | WeatherForecast | None,
    *,
    interlayer_interval_minutes: float | None,
    printer_profile_id: str,
) -> dict[str, object]:
    """Evaluate only whether recorded conditions are inside tested limits."""
    issues: list[dict[str, str]] = []
    if mix.qualification_evidence_status not in {"independently_tested", "engineer_checked"}:
        issues.append({
            "severity": "blocking",
            "code": "mix_not_qualified",
            "message": "This mix does not have an accepted project qualification record."
        })
    if printer_profile_id not in mix.tested_printer_profile_ids:
        issues.append({
            "severity": "blocking",
            "code": "printer_mix_compatibility_unknown",
            "message": "The mix has not been recorded as qualified with this exact printer profile."
        })
    if weather is None:
        issues.append({
            "severity": "blocking",
            "code": "weather_observation_missing",
            "message": "No site weather observation is available for exposure screening."
        })
    else:
        checks = (
            ("temperature", weather.temperature_c, mix.qualified_temperature_min_c, mix.qualified_temperature_max_c, "°C"),
            ("relative humidity", weather.relative_humidity_pct, mix.qualified_relative_humidity_min_pct, mix.qualified_relative_humidity_max_pct, "%"),
            ("wind speed", weather.wind_speed_m_s, None, mix.qualified_wind_max_m_s, "m/s"),
        )
        for label, value, lower, upper, unit in checks:
            if value is None:
                issues.append({"severity": "warning", "code": f"{label.replace(' ', '_')}_missing",
                    "message": f"{label.title()} is missing; compare with a site measurement before printing."})
            elif lower is None and upper is None:
                issues.append({"severity": "warning", "code": f"{label.replace(' ', '_')}_qualification_missing",
                    "message": f"No tested {label} envelope is recorded for this mix."})
            elif lower is not None and value < lower:
                issues.append({"severity": "blocking", "code": f"{label.replace(' ', '_')}_below_tested_range",
                    "message": f"{label.title()} is below the mix's tested qualification range."})
            elif upper is not None and value > upper:
                issues.append({"severity": "blocking", "code": f"{label.replace(' ', '_')}_above_tested_range",
                    "message": f"{label.title()} is above the mix's tested qualification range."})

    if interlayer_interval_minutes is None:
        issues.append({"severity": "warning", "code": "interlayer_interval_unknown",
            "message": "The expected time between adjacent layers is not supplied."})
    elif mix.maximum_interlayer_interval_minutes is None:
        issues.append({"severity": "warning", "code": "interlayer_interval_not_qualified",
            "message": "The mix has no tested maximum interlayer interval."})
    elif interlayer_interval_minutes > mix.maximum_interlayer_interval_minutes:
        issues.append({"severity": "blocking", "code": "interlayer_interval_exceeded",
            "message": "The proposed interval exceeds the mix's tested maximum interval; interlayer bond must be requalified."})

    for message in validate_mix_dosages(mix):
        issues.append({"severity": "blocking", "code": "admixture_dosage_unverified", "message": message})

    return {
        "qualification_id": mix.qualification_id,
        "mix_name": mix.mix_name,
        "water_binder_ratio": mix.water_binder_ratio,
        "status": "outside_qualified_envelope" if any(x["severity"] == "blocking" for x in issues)
                  else ("review_required" if issues else "inside_recorded_qualification_envelope"),
        "issues": tuple(issues),
        "warning": "This is an evidence-envelope check only. It does not calculate evaporation rate, predict setting, prove pumpability/buildability, or approve concrete for construction.",
    }
