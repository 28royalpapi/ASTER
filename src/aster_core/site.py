"""Local-first project-site and geotechnical context models.

This module deliberately does not infer soil parameters from an address.
Site identity, field observations and laboratory results must carry provenance.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from math import asin, cos, radians, sin, sqrt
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
    latitude: float | None = None
    longitude: float | None = None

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
            latitude=optional_number("latitude"),
            longitude=optional_number("longitude"),
        )


@dataclass(frozen=True)
class WeatherForecast:
    issued_at: datetime
    valid_from: datetime
    valid_until: datetime
    source: str
    temperature_c: float | None
    relative_humidity_pct: float | None
    wind_speed_m_s: float | None
    wind_gust_m_s: float | None
    rainfall_mm_h: float | None
    solar_radiation_w_m2: float | None
    station_or_grid_id: str | None
    spatial_resolution_m: float | None
    latitude: float | None
    longitude: float | None
    dataset_version: str | None

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "WeatherForecast":
        issued = _parse_time(raw.get("issued_at"))
        start = _parse_time(raw.get("valid_from"))
        end = _parse_time(raw.get("valid_until"))
        if issued is None or start is None or end is None or end <= start:
            raise ValueError("Forecast needs timezone-aware issue, valid-from and valid-until times")
        def optional_number(name: str) -> float | None:
            value = raw.get(name)
            return float(value) if value is not None else None
        humidity = optional_number("relative_humidity_pct")
        if humidity is not None and not (0 <= humidity <= 100):
            raise ValueError("Forecast relative humidity must be between 0 and 100 percent")
        for name in ("wind_speed_m_s", "wind_gust_m_s", "rainfall_mm_h", "solar_radiation_w_m2", "spatial_resolution_m"):
            value = optional_number(name)
            if value is not None and value < 0:
                raise ValueError(f"Forecast {name} cannot be negative")
        lat, lon = optional_number("latitude"), optional_number("longitude")
        if (lat is None) != (lon is None):
            raise ValueError("Forecast grid coordinates must be supplied together")
        if lat is not None and not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Forecast grid coordinates are invalid")
        return cls(
            issued_at=issued, valid_from=start, valid_until=end, source=str(raw["source"]),
            temperature_c=optional_number("temperature_c"), relative_humidity_pct=humidity,
            wind_speed_m_s=optional_number("wind_speed_m_s"), wind_gust_m_s=optional_number("wind_gust_m_s"),
            rainfall_mm_h=optional_number("rainfall_mm_h"), solar_radiation_w_m2=optional_number("solar_radiation_w_m2"),
            station_or_grid_id=raw.get("station_or_grid_id"),
            spatial_resolution_m=optional_number("spatial_resolution_m"),
            latitude=lat, longitude=lon, dataset_version=raw.get("dataset_version"),
        )


@dataclass(frozen=True)
class ForecastSelection:
    forecast: WeatherForecast | None
    status: str
    site_distance_m: float | None
    issues: tuple[str, ...]


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371000.0
    dlat, dlon = radians(lat2-lat1), radians(lon2-lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1))*cos(radians(lat2))*sin(dlon/2)**2
    return 2 * radius * asin(sqrt(a))


def select_weather_forecast(
    site: "SiteIdentity",
    forecasts: tuple[WeatherForecast, ...],
    *,
    target_time: datetime,
    max_issue_age_hours: float = 72.0,
) -> ForecastSelection:
    """Select a cached forecast valid for the construction time and site location."""
    if target_time.tzinfo is None:
        raise ValueError("target_time must include a timezone")
    if max_issue_age_hours <= 0:
        raise ValueError("max_issue_age_hours must be positive")
    if site.latitude is None or site.longitude is None:
        return ForecastSelection(None, "not_assessable", None, ("Site coordinates are required to spatially match a weather grid or station.",))
    target = target_time.astimezone(timezone.utc)
    candidates = [item for item in forecasts if item.valid_from <= target <= item.valid_until]
    if not candidates:
        return ForecastSelection(None, "not_assessable", None, ("No imported forecast covers the requested construction time.",))
    spatial = []
    for item in candidates:
        if item.latitude is None or item.longitude is None:
            continue
        distance = _haversine_m(site.latitude, site.longitude, item.latitude, item.longitude)
        resolution = item.spatial_resolution_m
        if resolution is not None and distance <= max(resolution * 1.5, 250):
            age = (target - item.issued_at).total_seconds() / 3600
            spatial.append((distance, age, item))
    if not spatial:
        return ForecastSelection(None, "not_assessable", None, ("No forecast grid/station has coordinates and spatial resolution adequate to match this site.",))
    spatial.sort(key=lambda row: (row[0], row[1]))
    distance, age, selected = spatial[0]
    issues = []
    if age < 0:
        return ForecastSelection(None, "not_assessable", distance, ("Selected forecast issue time is after the target construction time.",))
    if age > max_issue_age_hours:
        issues.append(f"Forecast was issued {age:.1f} hours before construction; it exceeds the configured freshness limit.")
    if selected.spatial_resolution_m and selected.spatial_resolution_m > 10000:
        issues.append("Forecast spatial resolution is coarser than 10 km; do not describe it as street-level weather.")
    return ForecastSelection(selected, "review_required" if issues else "matched", distance, tuple(issues))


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
    weather_forecasts: tuple[WeatherForecast, ...]
    soil_layers: tuple[SoilLayer, ...]
    soil_investigation_status: str
    soil_investigation_reference: str | None

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "SiteContext":
        soil = raw.get("geotechnical", {})
        weather = tuple(WeatherObservation.from_dict(x) for x in raw.get("weather_observations", []))
        forecasts = tuple(WeatherForecast.from_dict(x) for x in raw.get("weather_forecasts", []))
        layers = tuple(SoilLayer.from_dict(x) for x in soil.get("layers", []))
        status = soil.get("investigation_status", "not_provided")
        if status not in {"not_provided", "desktop_only", "field_investigation", "laboratory_tested"}:
            raise ValueError("Unsupported soil investigation status")
        return cls(
            site=SiteIdentity.from_dict(raw["site"]),
            weather_observations=weather,
            weather_forecasts=forecasts,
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
    if not context.weather_observations and not context.weather_forecasts:
        issues.append(SiteIssue("weather_data_missing", "warning",
            "No local weather observation or cached forecast is loaded. Do not infer weather from the state name."))
    if context.weather_observations:
        latest = max(context.weather_observations, key=lambda item: item.observed_at)
        age_hours = (as_of.astimezone(timezone.utc) - latest.observed_at).total_seconds() / 3600
        if age_hours < 0:
            issues.append(SiteIssue("weather_observation_from_future", "blocking",
                "The newest weather observation is later than the project assessment time."))
        elif age_hours > weather_max_age_hours:
            issues.append(SiteIssue("weather_observation_stale", "warning",
                f"The latest site weather observation is {age_hours:.1f} hours old; the configured freshness limit is {weather_max_age_hours:g} hours."))
    if context.weather_forecasts and not context.weather_observations:
        issues.append(SiteIssue("weather_forecast_not_selected", "info",
            "Cached forecasts are available. Select a forecast for the planned construction time before making a weather-dependent decision."))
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
