import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _load(relative_path):
    return json.loads((ROOT / relative_path).read_text(encoding="utf-8"))


def test_slab_catalogue_has_unique_concepts_and_evidence_requirements():
    raw = _load("data/catalogues/slab_systems.json")
    systems = raw["systems"]
    ids = [item["id"] for item in systems]
    assert len(systems) >= 25
    assert len(ids) == len(set(ids))
    assert all(item["discipline"] == "slab" for item in systems)
    assert all(item["evidence_requirements"] for item in systems)


def test_foundation_catalogue_has_unique_concepts_and_geotechnical_requirements():
    raw = _load("data/catalogues/foundation_systems.json")
    systems = raw["systems"]
    ids = [item["id"] for item in systems]
    assert len(systems) == 25
    assert len(ids) == len(set(ids))
    assert all(item["discipline"] == "foundation" for item in systems)
    assert all(item["evidence_requirements"] for item in systems)


def test_printer_capability_unknowns_are_explicit():
    raw = _load("data/printers/printer_profiles.json")
    ids = [item["profile_id"] for item in raw]
    assert len(ids) == len(set(ids))
    for profile in raw:
        for field, value in profile["capabilities"].items():
            assert "evidence_status" in value
            assert value["evidence_status"] in {
                "verified_official", "independently_tested",
                "research_reported", "estimated", "unknown"
            }
            if value.get("value") is None:
                assert value["evidence_status"] == "unknown"
