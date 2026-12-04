"""Fail-closed rights audit for externally sourced drawing datasets."""
from __future__ import annotations
from typing import Any, Mapping


def audit_drawing_sources(raw: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(raw.get("sources"), list):
        raise ValueError("Source registry requires a sources array")
    errors: list[str] = []
    eligible: list[str] = []
    blocked: list[dict[str, str]] = []
    seen: set[str] = set()
    for i, source in enumerate(raw["sources"]):
        if not isinstance(source, Mapping):
            errors.append(f"sources[{i}] must be an object")
            continue
        sid = str(source.get("source_id", "")).strip()
        if not sid or sid in seen:
            errors.append(f"sources[{i}] has a missing or duplicate source_id")
            continue
        seen.add(sid)
        assets = source.get("asset_urls", [])
        if not isinstance(assets, list) or any(not str(u).startswith("https://") for u in assets):
            errors.append(f"{sid}: asset_urls must be an array of HTTPS URLs")
        role = str(source.get("dataset_role", ""))
        if role not in {
            "architectural_drawing_set", "architectural_vector_floor_plan_dataset",
            "architectural_cad_floor_plan_dataset", "supplemental_structural_layout_data",
            "real_structural_drawing_pdf", "real_structural_drawing_pdf_lead", "architectural_and_structural_cad_drawing_slices", "structural_drawing_image_packs",
            "architectural_structural_floor_plan_lead", "verified_cc0_drawing_assets",
        }:
            errors.append(f"{sid}: unknown dataset_role")
        if raw.get("commercial_training_default") is not False:
            errors.append("commercial_training_default must be false")
        ok = (
            source.get("underlying_content_rights_verified") is True
            and source.get("licence_terms_verified") is True
            and source.get("commercial_use_allowed") is True
        )
        if ok:
            eligible.append(sid)
        else:
            status = str(source.get("status", "rights_not_verified"))
            blocked.append({"source_id": sid, "reason": status})
    return {
        "valid": not errors,
        "errors": errors,
        "source_count": len(raw["sources"]),
        "commercial_training_eligible_source_ids": eligible,
        "blocked_or_pending_sources": blocked,
        "downloads_completed": 0,
        "training_started": False,
        "training_ready": False,
        "policy": "Public visibility, paper access or annotation licensing is not sufficient; rights must cover the underlying drawing/data content and commercial model training.",
    }
