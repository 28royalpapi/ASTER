"""Evidence-gated construction-stage release checks for ASTER.

This module evaluates whether recorded evidence is complete enough to present a
stage for professional sign-off. It never approves structural work, signs a
certificate, replaces LASBCA inspection, or releases a site operation.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping


DEFAULT_CURRICULUM_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "curriculum"
    / "aster_superstructure_construction_curriculum_v1.json"
)

_ALLOWED_EVIDENCE_STATUSES = {
    "verified",
    "accepted_by_responsible_professional",
    "not_applicable_approved",
    "pending",
    "rejected",
}
_ACCEPTED_EVIDENCE_STATUSES = {
    "verified",
    "accepted_by_responsible_professional",
    "not_applicable_approved",
}


@dataclass(frozen=True)
class StageEvidence:
    """One evidence item attached to a construction stage."""

    evidence_id: str
    status: str
    reference: str | None = None
    reviewer_role: str | None = None
    reviewer_registration: str | None = None
    note: str | None = None


@dataclass(frozen=True)
class StageReleaseEvaluation:
    """Evidence completeness result; never a professional or regulatory release."""

    stage_id: str
    pathway_id: str
    status: str
    missing_dependency_stage_ids: tuple[str, ...]
    dependency_signoff_issues: tuple[str, ...]
    missing_evidence_ids: tuple[str, ...]
    pending_evidence_ids: tuple[str, ...]
    rejected_evidence_ids: tuple[str, ...]
    accepted_evidence_ids: tuple[str, ...]
    issues: tuple[str, ...]

    @property
    def ready_for_professional_signoff(self) -> bool:
        return self.status == "ready_for_professional_signoff"

    @property
    def released(self) -> bool:
        """The evaluator intentionally never releases work."""
        return False


def load_superstructure_construction_curriculum(
    path: str | Path | None = None,
) -> dict[str, Any]:
    """Load and minimally validate the machine-readable stage curriculum."""
    source = Path(path) if path is not None else DEFAULT_CURRICULUM_PATH
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot load ASTER construction curriculum: {exc}") from exc

    if raw.get("curriculum_id") != "aster_superstructure_construction_curriculum_v1":
        raise ValueError("Unexpected ASTER construction curriculum ID")
    for pathway_key in ("multi_storey_pathway", "bungalow_pathway"):
        pathway = raw.get(pathway_key)
        if not isinstance(pathway, dict) or not isinstance(pathway.get("stages"), list):
            raise ValueError(f"Curriculum is missing valid {pathway_key}.stages")
    return raw


def _stage_index(curriculum: Mapping[str, Any]) -> dict[str, tuple[str, dict[str, Any]]]:
    index: dict[str, tuple[str, dict[str, Any]]] = {}
    for key in ("multi_storey_pathway", "bungalow_pathway"):
        pathway = curriculum[key]
        pathway_id = str(pathway["pathway_id"])
        for stage in pathway["stages"]:
            stage_id = str(stage["id"])
            if stage_id in index:
                raise ValueError(f"Duplicate construction stage ID: {stage_id}")
            required = stage.get("required_evidence_ids")
            dependencies = stage.get("depends_on_stage_ids")
            if not isinstance(required, list) or not required:
                raise ValueError(f"Stage {stage_id} has no required_evidence_ids")
            if not isinstance(dependencies, list):
                raise ValueError(f"Stage {stage_id} has invalid dependencies")
            if len(required) != len(set(required)):
                raise ValueError(f"Stage {stage_id} has duplicate evidence IDs")
            index[stage_id] = (pathway_id, stage)
    return index


def _normalise_evidence(
    evidence_id: str,
    raw: StageEvidence | Mapping[str, Any],
) -> StageEvidence:
    if isinstance(raw, StageEvidence):
        item = raw
    elif isinstance(raw, Mapping):
        item = StageEvidence(
            evidence_id=str(raw.get("evidence_id", evidence_id)),
            status=str(raw.get("status", "")),
            reference=raw.get("reference"),
            reviewer_role=raw.get("reviewer_role"),
            reviewer_registration=raw.get("reviewer_registration"),
            note=raw.get("note"),
        )
    else:
        raise TypeError(f"Evidence {evidence_id} must be StageEvidence or a mapping")

    if item.evidence_id != evidence_id:
        raise ValueError(
            f"Evidence key {evidence_id!r} does not match record ID {item.evidence_id!r}"
        )
    if item.status not in _ALLOWED_EVIDENCE_STATUSES:
        raise ValueError(
            f"Evidence {evidence_id} has unsupported status {item.status!r}"
        )
    if item.status in _ACCEPTED_EVIDENCE_STATUSES and not item.reference:
        raise ValueError(f"Accepted evidence {evidence_id} requires a reference")
    if item.status in _ACCEPTED_EVIDENCE_STATUSES:
        if not item.reviewer_role or not item.reviewer_registration:
            raise ValueError(
                f"Accepted evidence {evidence_id} requires reviewer_role and reviewer_registration"
            )
    return item


def evaluate_construction_stage_release(
    *,
    stage_id: str,
    evidence: Mapping[str, StageEvidence | Mapping[str, Any]],
    completed_stage_signoffs: Mapping[str, Mapping[str, Any]] | None = None,
    curriculum: Mapping[str, Any] | None = None,
) -> StageReleaseEvaluation:
    """Evaluate evidence and predecessor completion for one construction stage.

    Accepted evidence can make a stage ready for a responsible professional's
    sign-off. This function never sets a released/approved status.
    """
    loaded = curriculum or load_superstructure_construction_curriculum()
    index = _stage_index(loaded)
    try:
        pathway_id, stage = index[stage_id]
    except KeyError as exc:
        raise KeyError(f"Unknown ASTER construction stage: {stage_id}") from exc

    signoffs = completed_stage_signoffs or {}
    if not isinstance(signoffs, Mapping):
        raise TypeError("completed_stage_signoffs must be a mapping keyed by stage ID")
    dependencies = tuple(str(item) for item in stage["depends_on_stage_ids"])
    missing_dependency_list: list[str] = []
    dependency_signoff_issues: list[str] = []
    for dependency in dependencies:
        record = signoffs.get(dependency)
        if record is None:
            missing_dependency_list.append(dependency)
            dependency_signoff_issues.append(
                f"{dependency}: predecessor professional release record is missing"
            )
            continue
        if not isinstance(record, Mapping):
            raise TypeError(f"Stage sign-off {dependency} must be an object")
        record_stage_id = str(record.get("stage_id", dependency))
        if record_stage_id != dependency:
            raise ValueError(
                f"Sign-off key {dependency!r} does not match stage_id {record_stage_id!r}"
            )
        signoff_status = str(record.get("status", ""))
        if signoff_status not in {
            "released_by_responsible_professional", "pending", "rejected"
        }:
            raise ValueError(
                f"Stage sign-off {dependency} has unsupported status {signoff_status!r}"
            )
        required_signoff_fields = ("reference", "reviewer_role", "reviewer_registration")
        missing_signoff_fields = [
            field for field in required_signoff_fields if not record.get(field)
        ]
        if signoff_status != "released_by_responsible_professional":
            missing_dependency_list.append(dependency)
            dependency_signoff_issues.append(
                f"{dependency}: predecessor stage is {signoff_status}, not professionally released"
            )
        elif missing_signoff_fields:
            missing_dependency_list.append(dependency)
            dependency_signoff_issues.append(
                f"{dependency}: professional release record is missing "
                + ", ".join(missing_signoff_fields)
            )
    missing_dependencies = tuple(missing_dependency_list)

    required_ids = tuple(str(item) for item in stage["required_evidence_ids"])
    missing: list[str] = []
    pending: list[str] = []
    rejected: list[str] = []
    accepted: list[str] = []
    issues: list[str] = []

    for evidence_id in required_ids:
        raw = evidence.get(evidence_id)
        if raw is None:
            missing.append(evidence_id)
            continue
        item = _normalise_evidence(evidence_id, raw)
        if item.status in _ACCEPTED_EVIDENCE_STATUSES:
            accepted.append(evidence_id)
        elif item.status == "pending":
            pending.append(evidence_id)
        elif item.status == "rejected":
            rejected.append(evidence_id)

    if missing_dependencies:
        issues.append("Predecessor stages lack traceable professional release records.")
    if missing:
        issues.append("Required stage evidence is missing.")
    if pending:
        issues.append("One or more required evidence items are still pending review.")
    if rejected:
        issues.append("One or more required evidence items have been rejected.")

    if missing_dependencies:
        status = "blocked_dependency"
    elif rejected:
        status = "blocked_rejected_evidence"
    elif missing or pending:
        status = "blocked_missing_or_pending_evidence"
    else:
        status = "ready_for_professional_signoff"
        issues.append(
            "Evidence fields are complete for review; this evaluator does not authenticate "
            "people or signatures. A responsible professional and any required building-control "
            "authority must still make the release decision."
        )

    return StageReleaseEvaluation(
        stage_id=stage_id,
        pathway_id=pathway_id,
        status=status,
        missing_dependency_stage_ids=missing_dependencies,
        dependency_signoff_issues=tuple(dependency_signoff_issues),
        missing_evidence_ids=tuple(missing),
        pending_evidence_ids=tuple(pending),
        rejected_evidence_ids=tuple(rejected),
        accepted_evidence_ids=tuple(accepted),
        issues=tuple(issues),
    )
