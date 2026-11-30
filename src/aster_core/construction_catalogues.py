"""Wall and stair construction-system catalogue loading."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DATA_ROOT = Path(__file__).resolve().parents[2] / "data" / "catalogues"


@dataclass(frozen=True)
class ConstructionSystemDefinition:
    system_id: str
    name: str
    discipline: str
    construction_method: str
    family: str
    description: str
    evidence_requirements: tuple[str, ...]
    engineering_status: str

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "ConstructionSystemDefinition":
        return cls(
            system_id=str(raw["id"]),
            name=str(raw["name"]),
            discipline=str(raw["discipline"]),
            construction_method=str(raw["construction_method"]),
            family=str(raw["family"]),
            description=str(raw["description"]),
            evidence_requirements=tuple(raw.get("evidence_requirements", [])),
            engineering_status=str(raw.get("engineering_status", "concept_catalogue_only")),
        )


def load_construction_system_catalogue(
    discipline: str,
    path: str | Path | None = None,
) -> dict[str, ConstructionSystemDefinition]:
    if discipline not in {"wall", "stair"}:
        raise ValueError("Construction discipline must be wall or stair")
    source = Path(path) if path is not None else DATA_ROOT / f"{discipline}_systems.json"
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot load {discipline} system catalogue: {exc}") from exc
    if not raw.get("notice") or not isinstance(raw.get("systems"), list):
        raise ValueError(f"{discipline.title()} catalogue requires a notice and systems array")

    systems: dict[str, ConstructionSystemDefinition] = {}
    for item in raw["systems"]:
        system = ConstructionSystemDefinition.from_dict(item)
        if system.discipline != discipline:
            raise ValueError(f"Unexpected discipline {system.discipline} in {discipline} catalogue")
        if system.system_id in systems:
            raise ValueError(f"Duplicate {discipline} system ID: {system.system_id}")
        if not system.evidence_requirements:
            raise ValueError(f"{discipline} system {system.system_id} has no evidence requirements")
        systems[system.system_id] = system
    return systems


def load_wall_system_catalogue(
    path: str | Path | None = None,
) -> dict[str, ConstructionSystemDefinition]:
    return load_construction_system_catalogue("wall", path)


def load_stair_system_catalogue(
    path: str | Path | None = None,
) -> dict[str, ConstructionSystemDefinition]:
    return load_construction_system_catalogue("stair", path)
