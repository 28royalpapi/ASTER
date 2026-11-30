"""Typed domain models for source-backed construction printer capabilities.

Unknown capabilities remain unknown. A manufacturer name is not a machine
configuration, and a vertical reach value is not automatically a storey limit.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Capability:
    value: float | int | str | None
    unit: str | None
    evidence_status: str
    source_url: str | None = None
    note: str | None = None

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> "Capability":
        raw = raw or {}
        return cls(
            value=raw.get("value"),
            unit=raw.get("unit"),
            evidence_status=raw.get("evidence_status", "unknown"),
            source_url=raw.get("source_url"),
            note=raw.get("note"),
        )

    @property
    def is_verified(self) -> bool:
        return self.evidence_status == "verified_official" and self.value is not None


@dataclass(frozen=True)
class PrinterProfile:
    profile_id: str
    manufacturer: str
    model: str
    machine_type: str
    configuration_note: str
    source_reviewed_at: str
    envelope_x_mm: Capability
    envelope_y_mm: Capability
    envelope_z_mm: Capability
    max_stories: Capability
    max_deposition_speed_mm_s: Capability
    max_travel_speed_mm_s: Capability
    min_layer_height_mm: Capability
    max_layer_height_mm: Capability
    min_bead_width_mm: Capability
    max_bead_width_mm: Capability
    max_aggregate_size_mm: Capability
    min_operating_temp_c: Capability
    max_operating_temp_c: Capability
    max_sustained_wind_kmh: Capability
    max_wind_gust_kmh: Capability
    source_urls: tuple[str, ...]

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "PrinterProfile":
        capabilities = raw.get("capabilities", {})
        def cap(name: str) -> Capability:
            return Capability.from_dict(capabilities.get(name))
        return cls(
            profile_id=raw["profile_id"],
            manufacturer=raw["manufacturer"],
            model=raw["model"],
            machine_type=raw["machine_type"],
            configuration_note=raw.get("configuration_note", ""),
            source_reviewed_at=raw.get("source_reviewed_at", "not_recorded"),
            envelope_x_mm=cap("envelope_x_mm"),
            envelope_y_mm=cap("envelope_y_mm"),
            envelope_z_mm=cap("envelope_z_mm"),
            max_stories=cap("max_stories"),
            max_deposition_speed_mm_s=cap("max_deposition_speed_mm_s"),
            max_travel_speed_mm_s=cap("max_travel_speed_mm_s"),
            min_layer_height_mm=cap("min_layer_height_mm"),
            max_layer_height_mm=cap("max_layer_height_mm"),
            min_bead_width_mm=cap("min_bead_width_mm"),
            max_bead_width_mm=cap("max_bead_width_mm"),
            max_aggregate_size_mm=cap("max_aggregate_size_mm"),
            min_operating_temp_c=cap("min_operating_temp_c"),
            max_operating_temp_c=cap("max_operating_temp_c"),
            max_sustained_wind_kmh=cap("max_sustained_wind_kmh"),
            max_wind_gust_kmh=cap("max_wind_gust_kmh"),
            source_urls=tuple(raw.get("source_urls", [])),
        )

    def display_name(self) -> str:
        return f"{self.manufacturer} {self.model}"
