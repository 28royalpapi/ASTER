"""Local-first project-site and geotechnical context models.

This module deliberately does not infer soil parameters from an address.
Site identity, field observations and laboratory results must carry provenance.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


VALID_EVIDENCE = {"verified_official", "independently_tested", "research_reported", "estimated", "unknown"}


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Timestamps must include a timezone offset")
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class SiteIdentity:
    country: str
    state_or_region: str
    local_government_area: str | None
    locality: str | None
    street: str | None
    latitude: float | None
    longitude: float | None
    geospatial_source: str | None
    geospatial_dataset_version: str | None

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "SiteIdentity":
        lat, lon = raw.get("latitude"), raw.get("longitude")
        if (lat is None) != (lon is None):
            raise ValueError("Latitude and longitude must be supplied together")
        if lat is not None and not (-90 <= float(lat) <= 90 and -180 <= float(lon) <= 180):
            raise ValueError("Invalid latitude/longitude")
        return cls(
            country=str(raw["country"]),
            state_or_region=str(raw["state_or_region"]),
            local_government_area=raw.get("local_government_area"),
            locality=raw.get("locality"),
            street=raw.get("street"),
            latitude=float(lat) if lat is not None else None,
            longitude=float(lon) if lon is not None else None,
            geospatial_source=raw.get("geospatial_source"),
            geospatial_dataset_version=raw.get("geospatial_dataset_version"),
        )


@dataclass(frozen=True)
class WeatherObservation:
    observed_at: datetime
    source: str
    temperature_c: float | None
    relative_humidity_pct: float | None
    wind_speed_m_s: float | None
    wind_gust_m_s: float | None
    rainfall_mm_h: float | None
    solar_radiation_w_m2: float | None
    station_or_grid_id: str | None
    spatial_resolution_m: float | None

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "WeatherObservation":
        def optional_number(name: str) -> float | None:
            value = raw.get(name)
            return float(value) if value is not None else None
        humidity = optional_number("relative_humidity_pct")
        if humidity is not None and not (0 <= humidity <= 100):
            raise ValueError("Relative humidity must be between 0 and 100 percent")
        for name in ("wind_speed_m_s", "wind_gust_m_s", "rainfall_mm_h", "solar_radiation_w_m2"):
            value = optional_number(name)
            if value is not None and value < 0:
                raise ValueError(f"{name} cannot be negative")
        observed = _parse_time(raw["observed_at"])
        if observed is None:
            raise ValueError("Weather observation needs observed_at")
        return cls(
            observed_at=observed,
            source=str(raw["source"]),
            temperature_c=optional_number("temperature_c"),
            relative_humidity_pct=humidity,
            wind_speed_m_s=optional_number("wind_speed_m_s"),
            wind_gust_m_s=optional_number("wind_gust_m_s"),
            rainfall_mm_h=optional_number("rainfall_mm_h"),
            solar_radiation_w_m2=optional_number("solar_radiation_w_m2"),
            station_or_grid_id=raw.get("station_or_grid_id"),
            spatial_resolution_m=optional_number("spatial_resolution_m"),
        )


@dataclass(frozen=True)
class SoilLayer:
    top_depth_m: float
    bottom_depth_m: float
    description: str
    soil_classification: str | None
    unit_weight_kN_m3: float | None
    undrained_shear_strength_kPa: float | None
    effective_cohesion_kPa: float | None
    effective_friction_angle_deg: float | None
    spt_n_value: int | None
    groundwater_depth_m: float | None
    allowable_bearing_pressure_kPa: float | None
    allowable_pressure_basis: str | None
    evidence_status: str
    investigation_reference: str | None

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "SoilLayer":
        top, bottom = float(raw["top_depth_m"]), float(raw["bottom_depth_m"])
        if top < 0 or bottom <= top:
            raise ValueError("Soil layer depths must satisfy 0 <= top < bottom")
        evidence = raw.get("evidence_status", "unknown")
        if evidence not in VALID_EVIDENCE:
            raise ValueError(f"Unsupported soil evidence status: {evidence}")
        def optional(name: str) -> float | None:
            value = raw.get(name)
            return float(value) if value is not None else None
        phi = optional("effective_friction_angle_deg")
        if phi is not None and not (0 <= phi < 60):
            raise ValueError("Effective friction angle is outside the supported input range")
        allowable = optional("allowable_bearing_pressure_kPa")
        pressure_basis = raw.get("allowable_pressure_basis")
        if pressure_basis not in {None, "gross", "net"}:
            raise ValueError("Allowable pressure basis must be gross or net")
        if allowable is not None and allowable < 0:
            raise ValueError("Allowable bearing pressure cannot be negative")
        spt = raw.get("spt_n_value")
        if spt is not None and int(spt) < 0:
            raise ValueError("SPT N-value cannot be negative")
        return cls(
            top_depth_m=top,
            bottom_depth_m=bottom,
            description=str(raw["description"]),
            soil_classification=raw.get("soil_classification"),
            unit_weight_kN_m3=optional("unit_weight_kN_m3"),
            undrained_shear_strength_kPa=optional("undrained_shear_strength_kPa"),
            effective_cohesion_kPa=optional("effective_cohesion_kPa"),
            effective_friction_angle_deg=phi,
            spt_n_value=int(spt) if spt is not None else None,
            groundwater_depth_m=optional("groundwater_depth_m"),
            allowable_bearing_pressure_kPa=allowable,
            allowable_pressure_basis=pressure_basis,
            evidence_status=evidence,
            investigation_reference=raw.get("investigation_reference"),
        )


@dataclass(frozen=True)
class SiteContext:
    site: SiteIdentity
    weather_observations: tuple[WeatherObservation, ...]
    soil_layers: tuple[SoilLayer, ...]
    soil_investigation_status: str
    soil_investigation_reference: str | None

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "SiteContext":
        soil = raw.get("geotechnical", {})
        weather = tuple(WeatherObservation.from_dict(x) for x in raw.get("weather_observations", []))
        layers = tuple(SoilLayer.from_dict(x) for x in soil.get("layers", []))
        status = soil.get("investigation_status", "not_provided")
        if status not in {"not_provided", "desktop_only", "field_investigation", "laboratory_tested"}:
            raise ValueError("Unsupported soil investigation status")
        return cls(
            site=SiteIdentity.from_dict(raw["site"]),
            weather_observations=weather,
            soil_layers=layers,
            soil_investigation_status=status,
            soil_investigation_reference=soil.get("investigation_reference"),
        )


@dataclass(frozen=True)
class SiteIssue:
    code: str
    severity: str
    message: str


def assess_site_context(
    context: SiteContext,
    *,
    as_of: datetime,
    weather_max_age_hours: float = 6.0,
) -> tuple[SiteIssue, ...]:
    """Check evidence completeness and freshness; do not infer unseen site data."""
    if as_of.tzinfo is None:
        raise ValueError("as_of must include a timezone")
    if weather_max_age_hours <= 0:
        raise ValueError("weather_max_age_hours must be positive")
    issues: list[SiteIssue] = []
    if not context.site.street and context.site.latitude is None:
        issues.append(SiteIssue("site_location_incomplete", "warning",
            "A street or coordinate is needed to associate imported local site datasets."))
    if context.site.latitude is None:
        issues.append(SiteIssue("site_coordinates_missing", "warning",
            "No coordinates are recorded; ASTER cannot make a street-level spatial match yet."))
    if not context.weather_observations:
        issues.append(SiteIssue("weather_data_missing", "warning",
            "No local weather observation is loaded. Do not infer today's temperature, humidity or wind from the state name."))
    else:
        latest = max(context.weather_observations, key=lambda item: item.observed_at)
        age_hours = (as_of.astimezone(timezone.utc) - latest.observed_at).total_seconds() / 3600
        if age_hours < 0:
            issues.append(SiteIssue("weather_observation_from_future", "blocking",
                "The newest weather observation is later than the project assessment time."))
        elif age_hours > weather_max_age_hours:
            issues.append(SiteIssue("weather_observation_stale", "warning",
                f"The latest site weather observation is {age_hours:.1f} hours old; the configured freshness limit is {weather_max_age_hours:g} hours."))
    if context.soil_investigation_status == "not_provided" or not context.soil_layers:
        issues.append(SiteIssue("geotechnical_data_missing", "blocking",
            "No site-specific soil investigation is available. Foundation and bearing-capacity design cannot be verified."))
    else:
        ordered = sorted(context.soil_layers, key=lambda layer: layer.top_depth_m)
        if ordered[0].top_depth_m != 0:
            issues.append(SiteIssue("soil_profile_surface_gap", "warning",
                "The entered soil profile does not begin at ground level."))
        for previous, current in zip(ordered, ordered[1:]):
            if current.top_depth_m < previous.bottom_depth_m:
                issues.append(SiteIssue("soil_layers_overlap", "blocking",
                    "Soil strata overlap; correct the layer depth intervals before analysis."))
            elif current.top_depth_m > previous.bottom_depth_m:
                issues.append(SiteIssue("soil_profile_gap", "warning",
                    "The entered soil profile contains an uncharacterised depth interval."))
        if any(layer.evidence_status in {"unknown", "estimated"} for layer in ordered):
            issues.append(SiteIssue("soil_parameters_unverified", "warning",
                "One or more strata contain estimated or unknown parameters; they must not be treated as site-test results."))
    return tuple(issues)
