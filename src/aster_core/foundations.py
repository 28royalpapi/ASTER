"""Foundation and ground-improvement concept catalogue loader."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_FOUNDATION_CATALOGUE = Path(__file__).resolve().parents[2] / "data" / "catalogues" / "foundation_systems.json"


@dataclass(frozen=True)
class FoundationSystemDefinition:
    system_id: str
    name: str
    discipline: str
    family: str
    description: str
    evidence_requirements: tuple[str, ...]
    engineering_status: str

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "FoundationSystemDefinition":
        return cls(
            system_id=str(raw["id"]),
            name=str(raw["name"]),
            discipline=str(raw["discipline"]),
            family=str(raw["family"]),
            description=str(raw["description"]),
            evidence_requirements=tuple(raw.get("evidence_requirements", [])),
            engineering_status=str(raw.get("engineering_status", "concept_catalogue_only")),
        )


def load_foundation_system_catalogue(
    path: str | Path = DEFAULT_FOUNDATION_CATALOGUE,
) -> dict[str, FoundationSystemDefinition]:
    source = Path(path)
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot load foundation system catalogue: {exc}") from exc
    if raw.get("notice") is None or not isinstance(raw.get("systems"), list):
        raise ValueError("Foundation catalogue requires a notice and systems array")
    result: dict[str, FoundationSystemDefinition] = {}
    for item in raw["systems"]:
        system = FoundationSystemDefinition.from_dict(item)
        if system.discipline != "foundation":
            raise ValueError(f"Non-foundation option in foundation catalogue: {system.system_id}")
        if system.system_id in result:
            raise ValueError(f"Duplicate foundation system ID: {system.system_id}")
        result[system.system_id] = system
    return result
