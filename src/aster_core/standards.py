"""Versioned standards registry and explicit project design-basis selection.

This module records which standards/editions a project selects. It does not
reproduce copyrighted clauses and does not claim that structural or
geotechnical design calculations have been implemented.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


DEFAULT_STANDARDS_REGISTRY = (
    Path(__file__).resolve().parents[2] / "data" / "standards" / "standards_registry.json"
)


@dataclass(frozen=True)
class DesignBasisSelection:
    jurisdiction: str
    selected_standard_ids: tuple[str, ...]
    selected_standards: tuple[dict[str, str], ...]
    warnings: tuple[str, ...]
    status: str
    code_calculations_implemented: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_standards_registry(
    path: str | Path = DEFAULT_STANDARDS_REGISTRY,
) -> dict[str, dict[str, Any]]:
    source = Path(path)
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot load ASTER standards registry: {exc}") from exc
    records = raw.get("records")
    if not isinstance(records, list):
        raise ValueError("Standards registry requires a records array")
    result: dict[str, dict[str, Any]] = {}
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Each standards registry record must be an object")
        required = {"id", "title", "category", "generation", "uk_status", "source_url", "implementation_status"}
        missing = required - set(record)
        if missing:
            raise ValueError(f"Standards registry record is missing fields: {sorted(missing)}")
        standard_id = str(record["id"])
        if not standard_id or standard_id in result:
            raise ValueError(f"Empty or duplicate standard ID: {standard_id!r}")
        result[standard_id] = record
    return result


def resolve_design_basis(
    raw: dict[str, Any],
    *,
    registry: dict[str, dict[str, Any]] | None = None,
) -> DesignBasisSelection:
    """Validate explicit project standards and return traceable reference metadata."""
    if not isinstance(raw, dict):
        raise ValueError("design_basis must be a JSON object")
    catalogue = registry if registry is not None else load_standards_registry()
    jurisdiction = str(raw.get("jurisdiction", "")).strip()
    if not jurisdiction:
        raise ValueError("design_basis.jurisdiction must be supplied explicitly")

    categories: tuple[tuple[str, str, bool], ...] = (
        ("structural_standard_id", "structural_concrete", False),
        ("geotechnical_standard_id", "geotechnical", False),
        ("concrete_specification_standard_ids", "concrete_specification", True),
        ("additive_quality_standard_ids", "additive_construction_quality", True),
        ("quantity_measurement_standard_id", "quantity_measurement", False),
        ("national_annex_ids", "national_annex", True),
    )
    selected: list[str] = []
    for key, expected_category, multiple in categories:
        value = raw.get(key, [] if multiple else None)
        ids = value if multiple else ([value] if value else [])
        if not isinstance(ids, list):
            raise ValueError(f"design_basis.{key} must be a list")
        for standard_id in ids:
            if not isinstance(standard_id, str) or standard_id not in catalogue:
                raise ValueError(f"Unknown standard ID in design_basis.{key}: {standard_id!r}")
            record = catalogue[standard_id]
            if record["category"] != expected_category:
                raise ValueError(
                    f"{standard_id} has category {record['category']!r}; "
                    f"design_basis.{key} requires {expected_category!r}"
                )
            selected.append(standard_id)

    selected = list(dict.fromkeys(selected))
    if not selected:
        raise ValueError("Select at least one explicit standard or measurement rule")
    records = tuple(catalogue[item] for item in selected)
    warnings: list[str] = []

    uk_jurisdiction = jurisdiction.lower() in {"uk", "united kingdom", "great britain", "england", "scotland", "wales", "northern ireland"}
    if not uk_jurisdiction and any(
        item["publisher"] == "British Standards Institution" for item in records
    ):
        warnings.append(
            "BSI publication/withdrawal status and a UK National Annex do not establish the statutory or contractual design basis in this project jurisdiction. Confirm applicable national requirements, authority approvals and the project brief."
        )

    legacy = [item for item in records if item["uk_status"] == "withdrawn_legacy"]
    if legacy and not bool(raw.get("legacy_basis_confirmed", False)):
        raise ValueError(
            "A withdrawn legacy standard was selected. Set legacy_basis_confirmed=true only when the client/contract explicitly requires this historical basis."
        )
    for item in legacy:
        warnings.append(
            f"{item['id']} is withdrawn in the UK and is recorded as a legacy reference, not a new-project default."
        )

    generations = {
        item["generation"] for item in records
        if item["generation"] in {"first_generation", "second_generation"}
    }
    if len(generations) > 1:
        warnings.append(
            "The selected Eurocode references mix first- and second-generation documents. Review the complete Eurocode suite, National Annexes and transition rules as one coherent design basis before calculation."
        )

    if uk_jurisdiction:
        selected_set = set(selected)
        for item in records:
            if item["id"] == "BSEN1992-1-1:2023" and "NA-BSEN1992-1-1:2023:2026" not in selected_set:
                warnings.append("Second-generation UK Eurocode 2 selected without its matching UK National Annex in the registry.")
            if item["id"] == "BSEN1997-1:2024" and "NA-BSEN1997-1:2024:2026" not in selected_set:
                warnings.append("Second-generation UK Eurocode 7 selected without its matching UK National Annex in the registry.")

    if any(item["category"] == "additive_construction_quality" for item in records):
        warnings.append(
            "ISO/ASTM 52939 is a process-quality/qualification standard; it does not replace structural design approval, material characterisation/testing or project HSE requirements."
        )

    if not any(item["category"] == "structural_concrete" for item in records):
        warnings.append("No structural concrete design standard has been selected.")
    if not any(item["category"] == "geotechnical" for item in records):
        warnings.append("No geotechnical design standard has been selected.")
    if not any(item["category"] == "quantity_measurement" for item in records):
        warnings.append("No bill-of-quantities measurement rule has been selected.")

    return DesignBasisSelection(
        jurisdiction=jurisdiction,
        selected_standard_ids=tuple(selected),
        selected_standards=tuple({
            "id": str(item["id"]),
            "title": str(item["title"]),
            "edition": str(item.get("edition", "")),
            "uk_status": str(item["uk_status"]),
            "generation": str(item["generation"]),
            "source_url": str(item["source_url"]),
            "implementation_status": str(item["implementation_status"]),
        } for item in records),
        warnings=tuple(dict.fromkeys(warnings)),
        status="selected_reference_only",
        code_calculations_implemented=False,
    )
