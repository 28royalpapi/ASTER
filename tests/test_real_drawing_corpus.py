from aster_core.real_drawing_corpus import (
    _is_rights_eligible,
    audit_records,
    classify_sheet,
)


def test_public_domain_nps_rights_are_required():
    ext = {
        "LicenseShortName": {"value": "Public domain"},
        "UsageTerms": {"value": "Public domain"},
    }
    assert _is_rights_eligible(ext, ["Category:PD_US_NPS"])[0] is True
    assert _is_rights_eligible(ext, ["Category:Files from HABS"])[0] is False
    assert _is_rights_eligible({"LicenseShortName": {"value": "CC BY-SA 4.0"}}, ["Category:PD_US_NPS"])[0] is False


def test_real_sheet_catalogue_labels_remain_candidates():
    industrial = classify_sheet(
        "Ground Floor Plan - National Orange Company Packing House HAER (sheet 3 of 8)",
        "Industrial packing house measured drawing",
    )
    assert industrial["sheet_type_candidate"] == "architectural_floor_plan_candidate"
    assert industrial["building_type_candidate"] == "industrial"
    assert industrial["sheet_number_candidate"] == 3
    assert industrial["sheet_count_candidate"] == 8
    assert industrial["project_group_candidate"] is not None
    assert "candidate" in industrial["classification_evidence"]


def test_six_storey_title_is_not_confused_with_a_bungalow():
    result = classify_sheet(
        "Six-story elevator apartment house - plan of first floor and upper floors"
    )
    assert result["building_type_candidate"] == "residential"
    assert result["storey_count_candidate"] == 6


def test_corpus_audit_never_marks_unannotated_images_training_ready():
    row = {
        "asset_id": "asset-1",
        "source_page_url": "https://commons.wikimedia.org/wiki/File:Plan.png",
        "image_sha256": "abc123",
        "rights_basis": "Commons PD-US-NPS/PD-US-Gov category plus explicit public-domain usage label",
        "training_use_gate": "rights_gate_passed_annotation_and_domain_review_pending",
        "not_for_structural_design_or_code_compliance": True,
        "sheet_type_candidate": "structural_or_foundation",
    }
    report = audit_records([row])
    assert report["rights_gate_valid"] is True
    assert report["annotation_ready"] is False
    assert report["training_ready"] is False
    assert report["engineering_design_ready"] is False

def test_curated_seed_registry_includes_real_paired_and_quarantined_sources():
    from aster_core.real_drawing_corpus import _curated_seeds_from_manifest

    seeds = _curated_seeds_from_manifest(
        "data/drawing_sources/firecrawl_discovered_real_drawing_sources_v1.json"
    )
    eligible = [x for x in seeds if x.get("rights_status") == "verified_public_domain_us_nps"]
    ids = {x.get("id") for x in eligible}
    assert "FC-HABS-FORT-BENNING-BUNGALOW-2007" in ids
    assert "FC-HABS-BUGBEE-RANCH-HOUSE-1914" in ids
    assert any("paired-structural" in str(x.get("id")) for x in eligible)
    assert any("National Orange Company Packing House" in str(x.get("downloaded_asset_title", "")) for x in eligible)
    assert not any(x.get("id") == "FC-NIGERIA-LAGOS-STATE-PRIMARY-SCHOOL-1976" for x in eligible)
