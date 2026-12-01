import json

import pytest

from aster_core.standards import load_standards_registry, resolve_design_basis


def test_registry_contains_legacy_eurocode_geotechnical_and_additive_references():
    registry = load_standards_registry()
    assert registry["BS8110-1:1997"]["uk_status"] == "withdrawn_legacy"
    assert registry["BSEN1992-1-1:2023"]["generation"] == "second_generation"
    assert registry["BSEN1997-1:2024"]["category"] == "geotechnical"
    assert registry["ISOASTM52939:2023"]["implementation_status"] == "reference_only"


def test_nigeria_selection_explicitly_warns_that_uk_status_is_not_nigerian_law():
    basis = resolve_design_basis({
        "jurisdiction": "Nigeria",
        "structural_standard_id": "BSEN1992-1-1:2004+A1:2014",
        "geotechnical_standard_id": "BSEN1997-1:2004+A1:2013",
        "concrete_specification_standard_ids": ["BS8500-1:2023"],
        "additive_quality_standard_ids": ["ISOASTM52939:2023"],
        "quantity_measurement_standard_id": "RICS-NRM2:2021",
    })
    assert basis.status == "selected_reference_only"
    assert basis.code_calculations_implemented is False
    assert any("project jurisdiction" in item for item in basis.warnings)
    assert any("does not replace structural design approval" in item for item in basis.warnings)


def test_uk_second_generation_requires_matching_national_annex_warning():
    basis = resolve_design_basis({
        "jurisdiction": "United Kingdom",
        "structural_standard_id": "BSEN1992-1-1:2023",
        "geotechnical_standard_id": "BSEN1997-1:2024",
    })
    assert any("Eurocode 2" in item for item in basis.warnings)
    assert any("Eurocode 7" in item for item in basis.warnings)
    assert any("mix first- and second-generation" not in item for item in basis.warnings) is True


def test_mixed_generations_are_flagged_for_review():
    basis = resolve_design_basis({
        "jurisdiction": "UK",
        "structural_standard_id": "BSEN1992-1-1:2004+A1:2014",
        "geotechnical_standard_id": "BSEN1997-1:2024",
    })
    assert any("mix first- and second-generation" in item for item in basis.warnings)


def test_withdrawn_bs8110_requires_explicit_legacy_confirmation():
    payload = {
        "jurisdiction": "Nigeria",
        "structural_standard_id": "BS8110-1:1997",
    }
    with pytest.raises(ValueError, match="withdrawn legacy"):
        resolve_design_basis(payload)
    payload["legacy_basis_confirmed"] = True
    basis = resolve_design_basis(payload)
    assert any("withdrawn in the UK" in item for item in basis.warnings)


def test_registry_rejects_wrong_category_and_unknown_standard():
    with pytest.raises(ValueError, match="category"):
        resolve_design_basis({
            "jurisdiction": "UK",
            "structural_standard_id": "RICS-NRM2:2021",
        })
    with pytest.raises(ValueError, match="Unknown standard"):
        resolve_design_basis({
            "jurisdiction": "UK",
            "structural_standard_id": "UNKNOWN",
        })
