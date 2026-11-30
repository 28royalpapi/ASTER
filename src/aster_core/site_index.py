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
        if not isinstance(raw, dict) or not (
            isinstance(raw.get("records"), list)
            or (raw.get("type") == "FeatureCollection" and isinstance(raw.get("features"), list))
        ):
            raise ValueError("Street index must contain a records array or a GeoJSON FeatureCollection")
        version = str(raw.get("dataset_version", "unknown"))
        dataset_source = str(raw.get("source", "unknown"))
        if raw.get("type") == "FeatureCollection":
            source_crs = raw.get("crs", {}).get("properties", {}).get("name", "EPSG:4326")
            if "4326" not in str(source_crs) and "CRS84" not in str(source_crs):
                raise ValueError("Offline road GeoJSON must use WGS84/EPSG:4326 coordinates")
            parsed_records = []
            for index, feature in enumerate(raw.get("features", [])):
                props = feature.get("properties", {})
                name = props.get("name") or props.get("name:en") or props.get("street")
                if not name:
                    continue
                geometry = feature.get("geometry") or {}
                coords = geometry.get("coordinates")
                points: list[tuple[float, float]] = []
                def collect(value: Any) -> None:
                    if isinstance(value, list) and len(value) >= 2 and all(isinstance(x, (int, float)) for x in value[:2]):
                        points.append((float(value[0]), float(value[1])))
                    elif isinstance(value, list):
                        for child in value:
                            collect(child)
                if coords is not None:
                    collect(coords)
                lon = sum(p[0] for p in points) / len(points) if points else None
                lat = sum(p[1] for p in points) / len(points) if points else None
                parsed_records.append({
                    "street_id": feature.get("id", props.get("osm_id", f"feature-{index}")),
                    "name": name,
                    "state_or_region": props.get("state") or props.get("addr:state") or props.get("region"),
                    "local_government_area": props.get("local_government_area") or props.get("lga") or props.get("addr:district"),
                    "locality": props.get("locality") or props.get("place") or props.get("addr:suburb"),
                    "latitude": lat, "longitude": lon,
                    "source": dataset_source, "dataset_version": version
                })
            source_records = parsed_records
        elif isinstance(raw.get("records"), list):
            source_records = raw["records"]
        else:
            raise ValueError("Street index must be a records array or a WGS84 GeoJSON FeatureCollection")

        records: list[StreetRecord] = []
        for index, item in enumerate(source_records):
            if not item.get("name") or not item.get("state_or_region"):
                continue
            lat = item.get("latitude")
            lon = item.get("longitude")
            records.append(StreetRecord(
                street_id=str(item.get("street_id", f"record-{index}")),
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
