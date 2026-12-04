import json
from pathlib import Path
from aster_core.drawing_source_registry import audit_drawing_sources


REGISTRY = Path(__file__).resolve().parents[1] / "data" / "datasets" / "aster_drawing_source_registry_v1.json"


def test_source_register_is_valid_and_fail_closed():
    raw = json.loads(REGISTRY.read_text(encoding="utf-8"))
    report = audit_drawing_sources(raw)
    assert report["valid"]
    assert report["training_started"] is False
    assert report["training_ready"] is False


def test_noncommercial_and_unknown_drawing_sources_are_blocked():
    raw = json.loads(REGISTRY.read_text(encoding="utf-8"))
    report = audit_drawing_sources(raw)
    blocked = {item["source_id"] for item in report["blocked_or_pending_sources"]}
    assert {"resplan-17000", "floorplancad-15663", "iom-structural-pdf",
            "pned-structural-drawing-community-lead"} <= blocked


def test_procedural_rc_layout_data_is_not_mislabelled_as_real_drawings():
    raw = json.loads(REGISTRY.read_text(encoding="utf-8"))
    source = next(s for s in raw["sources"] if s["source_id"] == "mendeley-rc-layouts-8747")
    assert source["dataset_role"] == "supplemental_structural_layout_data"
    assert "not real structural drawing sheet images" in source["notes"]


def test_freefarmhouse_candidate_is_not_eligible_until_asset_rights_verified():
    raw = json.loads(REGISTRY.read_text(encoding="utf-8"))
    report = audit_drawing_sources(raw)
    assert "freefarmhouse-american-farmhouse" not in report["commercial_training_eligible_source_ids"]



def test_archcad_is_not_eligible_when_huggingface_access_is_noncommercial():
    raw = json.loads(REGISTRY.read_text(encoding="utf-8"))
    report = audit_drawing_sources(raw)
    blocked = {item["source_id"] for item in report["blocked_or_pending_sources"]}
    assert "archcad-400k-40k-release" in blocked


def test_seller_claimed_commercial_structural_drawing_pack_stays_pending_rights_proof():
    raw = json.loads(REGISTRY.read_text(encoding="utf-8"))
    report = audit_drawing_sources(raw)
    pending = {item["source_id"] for item in report["blocked_or_pending_sources"]}
    assert "pn-engineering-datasets-commercial-structural" in pending
    source = next(s for s in raw["sources"] if s["source_id"] == "pn-engineering-datasets-commercial-structural")
    assert source["commercial_use_allowed"] is True
    assert source["underlying_content_rights_verified"] is False
