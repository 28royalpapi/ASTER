import pytest

from aster_core.agent_review import (
    REVIEW_ROLES,
    canonical_artifact_sha256,
    review_engineering_package,
)


ARTIFACT = {
    "project_id": "test-project",
    "revision": 3,
    "elements": [{"id": "beam-01", "span_m": 4.2, "source_ref": "drawing:A-103"}],
}


def packet(role, digest, *, agent_id=None, run_id=None, findings=None, disposition="clear"):
    return {
        "agent_id": agent_id or f"agent-{role}",
        "run_id": run_id or f"run-{role}",
        "role": role,
        "model_id": "aster-local-reviewer",
        "artifact_sha256": digest,
        "reviewed_evidence_refs": ["drawing:A-103", "model:beam-01"],
        "disposition": disposition,
        "findings": findings or [],
    }


def full_panel(digest):
    return [packet(role, digest) for role in REVIEW_ROLES]


def test_all_independent_roles_only_reach_human_review_not_approval():
    digest = canonical_artifact_sha256(ARTIFACT)
    result = review_engineering_package(ARTIFACT, full_panel(digest))

    assert result.status == "ready_for_human_review"
    assert result.missing_roles == ()
    assert result.reviewer_count == len(REVIEW_ROLES)
    assert result.human_review_required is True
    assert result.construction_approval_granted is False


def test_missing_geotechnical_reviewer_holds_panel():
    digest = canonical_artifact_sha256(ARTIFACT)
    packets = [item for item in full_panel(digest) if item["role"] != "geotechnical_reviewer"]

    result = review_engineering_package(ARTIFACT, packets)

    assert result.status == "hold_integrity_or_coverage"
    assert "geotechnical_reviewer" in result.missing_roles


def test_review_packet_for_a_different_model_revision_is_rejected():
    digest = canonical_artifact_sha256(ARTIFACT)
    packets = full_panel(digest)
    packets[0]["artifact_sha256"] = "0" * 64

    result = review_engineering_package(ARTIFACT, packets)

    assert result.status == "hold_integrity_or_coverage"
    assert any("different artifact digest" in item for item in result.integrity_issues)


def test_duplicate_agent_identity_cannot_count_as_independent_reviewers():
    digest = canonical_artifact_sha256(ARTIFACT)
    packets = full_panel(digest)
    packets[1]["agent_id"] = packets[0]["agent_id"]

    result = review_engineering_package(ARTIFACT, packets)

    assert result.status == "hold_integrity_or_coverage"
    assert any("agent_id values are not distinct" in item for item in result.integrity_issues)


def test_duplicate_run_identity_cannot_count_as_independent_reviewers():
    digest = canonical_artifact_sha256(ARTIFACT)
    packets = full_panel(digest)
    packets[1]["run_id"] = packets[0]["run_id"]

    result = review_engineering_package(ARTIFACT, packets)

    assert result.status == "hold_integrity_or_coverage"
    assert any("run_id values are not distinct" in item for item in result.integrity_issues)


def test_duplicate_role_packets_are_not_silently_counted_twice():
    digest = canonical_artifact_sha256(ARTIFACT)
    packets = full_panel(digest)
    packets.append(packet(REVIEW_ROLES[0], digest, agent_id="another-agent", run_id="another-run"))

    result = review_engineering_package(ARTIFACT, packets)

    assert result.status == "hold_integrity_or_coverage"
    assert any("same reviewer role" in item for item in result.integrity_issues)


def test_conflicting_claim_values_are_reported():
    digest = canonical_artifact_sha256(ARTIFACT)
    packets = full_panel(digest)
    for index, value in ((0, 250), (1, 300)):
        packets[index]["findings"] = [{
            "finding_id": f"claim-{index}",
            "status": "verified",
            "severity": "info",
            "summary": "Reported characteristic value",
            "evidence_refs": ["calculation:load-case-01"],
            "claim_key": "beam-01.design_shear_kN",
            "claim_value": value,
        }]

    result = review_engineering_package(ARTIFACT, packets)

    assert result.status == "conflicting_claims"
    assert result.conflicting_claims == ("beam-01.design_shear_kN",)


def test_unresolved_major_structural_concern_blocks_release():
    digest = canonical_artifact_sha256(ARTIFACT)
    packets = full_panel(digest)
    packets[0]["disposition"] = "issues_found"
    packets[0]["findings"] = [{
        "finding_id": "shear-check-gap",
        "status": "concern",
        "severity": "major",
        "summary": "Required shear verification is missing",
        "evidence_refs": ["design:beam-01"],
        "proposed_action": "Run the supported shear check and independently verify the output",
    }]

    result = review_engineering_package(ARTIFACT, packets)

    assert result.status == "hold_for_resolution"
    assert result.unresolved_findings == ("structural_reviewer:shear-check-gap",)
    assert result.construction_approval_granted is False


def test_not_assessable_ground_data_is_not_promoted_to_pass():
    digest = canonical_artifact_sha256(ARTIFACT)
    packets = full_panel(digest)
    packets[1]["disposition"] = "not_assessable"
    packets[1]["findings"] = [{
        "finding_id": "missing-borehole",
        "status": "not_assessable",
        "severity": "critical",
        "summary": "No project borehole records were supplied",
        "evidence_refs": ["project-inputs:geotechnical-investigation"],
    }]

    result = review_engineering_package(ARTIFACT, packets)

    assert result.status == "not_assessable"
    assert result.not_assessable_findings == ("geotechnical_reviewer:missing-borehole",)


def test_clear_disposition_cannot_hide_a_concern():
    digest = canonical_artifact_sha256(ARTIFACT)
    packets = full_panel(digest)
    packets[0]["findings"] = [{
        "finding_id": "hidden-blocker",
        "status": "concern",
        "severity": "major",
        "summary": "Unresolved design check",
        "evidence_refs": ["design:beam-01"],
        "proposed_action": "Resolve the check",
    }]

    with pytest.raises(ValueError, match="declared clear"):
        review_engineering_package(ARTIFACT, packets)


def test_every_reviewer_must_identify_the_evidence_it_actually_reviewed():
    digest = canonical_artifact_sha256(ARTIFACT)
    packets = full_panel(digest)
    packets[0]["reviewed_evidence_refs"] = []

    with pytest.raises(ValueError, match="reviewed_evidence_refs"):
        review_engineering_package(ARTIFACT, packets)


def test_review_digest_is_stable_and_rejects_non_finite_numbers():
    assert canonical_artifact_sha256(ARTIFACT) == canonical_artifact_sha256(ARTIFACT)
    with pytest.raises(ValueError, match="finite JSON-compatible"):
        canonical_artifact_sha256({"invalid": float("nan")})


def test_required_roles_can_be_scoped_but_human_boundary_is_never_removed():
    digest = canonical_artifact_sha256(ARTIFACT)
    roles = ("quantity_auditor", "construction_planner")
    result = review_engineering_package(
        ARTIFACT,
        [packet(role, digest) for role in roles],
        required_roles=roles,
    )

    assert result.status == "ready_for_human_review"
    assert result.human_review_required is True
    assert result.construction_approval_granted is False


def test_verified_critical_finding_still_blocks_until_explicitly_resolved():
    digest = canonical_artifact_sha256(ARTIFACT)
    packets = full_panel(digest)
    packets[0]["disposition"] = "issues_found"
    packets[0]["findings"] = [{
        "finding_id": "critical-load-path-gap",
        "status": "verified",
        "severity": "critical",
        "summary": "A load path is missing from the model",
        "evidence_refs": ["model:load-path-audit"],
    }]

    result = review_engineering_package(ARTIFACT, packets)

    assert result.status == "hold_for_resolution"
    assert result.unresolved_findings == ("structural_reviewer:critical-load-path-gap",)


def test_resolved_critical_finding_still_requires_human_review():
    digest = canonical_artifact_sha256(ARTIFACT)
    packets = full_panel(digest)
    packets[0]["findings"] = [{
        "finding_id": "critical-load-path-gap",
        "status": "resolved",
        "severity": "critical",
        "summary": "Previously identified load-path gap has been resolved",
        "evidence_refs": ["model:load-path-audit", "calculation:revised-load-path"],
        "proposed_action": "Resolution recorded in revised calculation package",
    }]

    result = review_engineering_package(ARTIFACT, packets)

    assert result.status == "ready_for_human_review"
    assert result.human_review_required is True
    assert result.construction_approval_granted is False
