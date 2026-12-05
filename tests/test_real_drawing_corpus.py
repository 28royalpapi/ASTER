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


def test_seed_only_collection_downloads_curated_real_files_without_catalogue_api(monkeypatch, tmp_path):
    import json
    from aster_core import real_drawing_corpus as corpus

    def fake_download(url, destination, max_bytes, timeout=90, retries=4):
        assert url.startswith("https://upload.wikimedia.org/")
        payload = b"test-image-bytes"
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(payload)
        return payload

    def forbidden_api_call(_url):
        raise AssertionError("seed-only mode must not call the bulk Commons API")

    monkeypatch.setattr(corpus, "_download", fake_download)
    report = corpus.collect(
        tmp_path / "seeded",
        max_assets=20,
        max_candidates=100,
        max_bytes=1_000_000,
        seed_only=True,
        sleep_seconds=0,
        fetch_json=forbidden_api_call,
    )
    manifest = [
        json.loads(line)
        for line in (tmp_path / "seeded" / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert report["downloaded_assets"] == 5
    assert report["bulk_scan_requested"] is False
    assert report["bulk_catalogue_scan_complete"] is None
    assert report["training_started"] is False
    assert len(manifest) == 5
    assert all(row["is_real_historical_drawing"] is True for row in manifest)
    assert all(row["training_use_gate"].endswith("_pending") for row in manifest)
    assert all((tmp_path / "seeded" / row["local_image_path"].split("seeded/")[-1]).exists() for row in manifest)
    fort = next(row for row in manifest if "Fort Benning" in row["source_title"])
    assert fort["sheet_type_candidate"] == "elevation"
    assert fort["building_type_candidate"] == "residential"
    assert fort["building_form_candidate"] == "bungalow"
    assert fort["project_group_candidate"] is not None
    industrial = [row for row in manifest if "National Orange Company" in row["source_title"]]
    assert len(industrial) == 2
    assert {row["sheet_type_candidate"] for row in industrial} == {
        "architectural_floor_plan_candidate", "structural_or_foundation"
    }
    assert {row["project_group_candidate"] for row in industrial} == {"HAER CA-121"}
    structural_sheet = next(row for row in industrial if row["sheet_type_candidate"] == "structural_or_foundation")
    assert structural_sheet["building_type_candidate"] == "industrial"


def test_corpus_audit_rejects_duplicate_image_content_hashes():
    row = {
        "source_page_url": "https://commons.wikimedia.org/wiki/File:Plan.png",
        "image_sha256": "same-hash",
        "rights_basis": "PD-US-NPS",
        "training_use_gate": "rights_gate_passed_annotation_and_domain_review_pending",
        "not_for_structural_design_or_code_compliance": True,
    }
    report = audit_records([{**row, "asset_id": "one"}, {**row, "asset_id": "two"}])
    assert "duplicate_image_content_hashes" in report["errors"]
