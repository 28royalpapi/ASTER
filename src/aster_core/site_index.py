"""Exact-match street lookup over a locally imported road-name dataset.

No network geocoder is used. This enables offline locality lookup when a user
has imported a licensed and versioned local dataset such as an OSM extract.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def normalise_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


@dataclass(frozen=True)
class StreetRecord:
    street_id: str
    name: str
    state_or_region: str
    local_government_area: str | None
    locality: str | None
    latitude: float | None
    longitude: float | None
    source: str
    dataset_version: str


class OfflineStreetIndex:
    def __init__(self, records: tuple[StreetRecord, ...]) -> None:
        self._records = records

    @classmethod
    def load(cls, path: str | Path) -> "OfflineStreetIndex":
        source = Path(path)
        raw = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or not isinstance(raw.get("records"), list):
            raise ValueError("Street index must contain a records array")
        version = str(raw.get("dataset_version", "unknown"))
        dataset_source = str(raw.get("source", "unknown"))
        records: list[StreetRecord] = []
        for item in raw["records"]:
            if not item.get("name"):
                continue
            lat = item.get("latitude")
            lon = item.get("longitude")
            records.append(StreetRecord(
                street_id=str(item["street_id"]),
                name=str(item["name"]),
                state_or_region=str(item["state_or_region"]),
                local_government_area=item.get("local_government_area"),
                locality=item.get("locality"),
                latitude=float(lat) if lat is not None else None,
                longitude=float(lon) if lon is not None else None,
                source=str(item.get("source", dataset_source)),
                dataset_version=str(item.get("dataset_version", version)),
            ))
        return cls(tuple(records))

    def search(
        self,
        *,
        street_name: str,
        state_or_region: str,
        local_government_area: str | None = None,
        locality: str | None = None,
    ) -> tuple[StreetRecord, ...]:
        target = normalise_name(street_name)
        state = normalise_name(state_or_region)
        lga = normalise_name(local_government_area or "")
        place = normalise_name(locality or "")
        if not target:
            return ()
        matches = []
        for item in self._records:
            if normalise_name(item.name) != target:
                continue
            if normalise_name(item.state_or_region) != state:
                continue
            if lga and normalise_name(item.local_government_area or "") != lga:
                continue
            if place and normalise_name(item.locality or "") != place:
                continue
            matches.append(item)
        return tuple(matches)
