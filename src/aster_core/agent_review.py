"""Evidence-gated multi-agent review for ASTER engineering packages.

This module coordinates structured reports from separately tasked reviewers. It
does not calculate structural/geotechnical capacity and cannot approve a design
for construction. All packets must refer to the same immutable artifact digest.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any, Mapping, Sequence


REVIEW_ROLES = (
    "structural_reviewer",
    "geotechnical_reviewer",
    "quantity_auditor",
    "construction_planner",
    "standards_and_evidence_reviewer",
    "independent_checker",
)
FINDING_STATUSES = {"verified", "concern", "not_assessable", "resolved"}
SEVERITIES = {"info", "warning", "major", "critical"}
DISPOSITIONS = {"clear", "issues_found", "not_assessable"}


def canonical_artifact_sha256(artifact: Mapping[str, Any]) -> str:
    """Hash a JSON-compatible engineering package deterministically."""
    try:
        payload = json.dumps(
            artifact,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Engineering artifact must be finite JSON-compatible data: {exc}") from exc
    return hashlib.sha256(payload).hexdigest()


@dataclass(frozen=True)
class ReviewFinding:
    finding_id: str
    status: str
    severity: str
    summary: str
    evidence_refs: tuple[str, ...]
    affected_element_ids: tuple[str, ...] = ()
    proposed_action: str | None = None
    claim_key: str | None = None
    claim_value: Any = None

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "ReviewFinding":
        finding_id = str(raw.get("finding_id", "")).strip()
        status = str(raw.get("status", "")).strip()
        severity = str(raw.get("severity", "")).strip()
        summary = str(raw.get("summary", "")).strip()
        refs = raw.get("evidence_refs", [])
        elements = raw.get("affected_element_ids", [])
        if not finding_id or not summary:
            raise ValueError("Each review finding requires finding_id and summary")
        if status not in FINDING_STATUSES:
            raise ValueError(f"Unsupported finding status: {status}")
        if severity not in SEVERITIES:
            raise ValueError(f"Unsupported finding severity: {severity}")
        if not isinstance(refs, list) or not refs or not all(
            isinstance(value, str) and value.strip() for value in refs
        ):
            raise ValueError(f"Finding {finding_id} requires stable evidence_refs")
        if not isinstance(elements, list) or not all(
            isinstance(value, str) and value.strip() for value in elements
        ):
            raise ValueError(f"Finding {finding_id} has invalid affected_element_ids")
        proposed = raw.get("proposed_action")
        if status == "concern" and not str(proposed or "").strip():
            raise ValueError(f"Concern {finding_id} requires a proposed_action")
        if status == "resolved" and not str(proposed or "").strip():
            raise ValueError(f"Resolved finding {finding_id} requires its resolution evidence/action")
        claim_key = raw.get("claim_key")
        if claim_key is not None and not str(claim_key).strip():
            raise ValueError(f"Finding {finding_id} has an empty claim_key")
        return cls(
            finding_id=finding_id,
            status=status,
            severity=severity,
            summary=summary,
            evidence_refs=tuple(dict.fromkeys(refs)),
            affected_element_ids=tuple(dict.fromkeys(elements)),
            proposed_action=str(proposed) if proposed is not None else None,
            claim_key=str(claim_key) if claim_key is not None else None,
            claim_value=raw.get("claim_value"),
        )


@dataclass(frozen=True)
class AgentReviewPacket:
    agent_id: str
    run_id: str
    role: str
    model_id: str
    artifact_sha256: str
    reviewed_evidence_refs: tuple[str, ...]
    disposition: str
    findings: tuple[ReviewFinding, ...]

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "AgentReviewPacket":
        required_text = ("agent_id", "run_id", "role", "model_id", "artifact_sha256")
        values = {key: str(raw.get(key, "")).strip() for key in required_text}
        missing = [key for key, value in values.items() if not value]
        if missing:
            raise ValueError(f"Review packet is missing: {', '.join(missing)}")
        if values["role"] not in REVIEW_ROLES:
            raise ValueError(f"Unsupported reviewer role: {values['role']}")
        if len(values["artifact_sha256"]) != 64 or any(
            char not in "0123456789abcdef" for char in values["artifact_sha256"].lower()
        ):
            raise ValueError("artifact_sha256 must be a 64-character SHA-256 hex digest")
        disposition = str(raw.get("disposition", "")).strip()
        if disposition not in DISPOSITIONS:
            raise ValueError(f"Unsupported reviewer disposition: {disposition}")
        evidence_refs = raw.get("reviewed_evidence_refs", [])
        if not isinstance(evidence_refs, list) or not evidence_refs or not all(
            isinstance(value, str) and value.strip() for value in evidence_refs
        ):
            raise ValueError(f"Reviewer {values['agent_id']} requires reviewed_evidence_refs")
        raw_findings = raw.get("findings", [])
        if not isinstance(raw_findings, list):
            raise ValueError("Review packet findings must be a list")
        findings = tuple(ReviewFinding.from_dict(item) for item in raw_findings)
        if disposition == "clear" and any(
            item.status in {"concern", "not_assessable"}
            or (item.severity in {"major", "critical"} and item.status != "resolved")
            for item in findings
        ):
            raise ValueError(
                f"Reviewer {values['agent_id']} declared clear while reporting an unresolved finding"
            )
        if disposition == "issues_found" and not any(
            item.status == "concern"
            or (item.severity in {"major", "critical"} and item.status != "resolved")
            for item in findings
        ):
            raise ValueError(
                f"Reviewer {values['agent_id']} declared issues_found without a concern finding"
            )
        if disposition == "not_assessable" and not any(
            item.status == "not_assessable" for item in findings
        ):
            raise ValueError(
                f"Reviewer {values['agent_id']} declared not_assessable without a supporting finding"
            )
        return cls(
            **values,
            reviewed_evidence_refs=tuple(dict.fromkeys(evidence_refs)),
            disposition=disposition,
            findings=findings,
        )


@dataclass(frozen=True)
class ReviewPanelResult:
    artifact_sha256: str
    status: str
    required_roles: tuple[str, ...]
    completed_roles: tuple[str, ...]
    missing_roles: tuple[str, ...]
    integrity_issues: tuple[str, ...]
    conflicting_claims: tuple[str, ...]
    unresolved_findings: tuple[str, ...]
    not_assessable_findings: tuple[str, ...]
    human_review_required: bool
    construction_approval_granted: bool
    reviewer_count: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def review_engineering_package(
    artifact: Mapping[str, Any],
    packets: Sequence[AgentReviewPacket | Mapping[str, Any]],
    *,
    required_roles: Sequence[str] = REVIEW_ROLES,
) -> ReviewPanelResult:
    """Apply ASTER's fail-closed review policy to independent role packets.

    A successful result means only "ready for human review". The function never
    grants construction approval, even when all reviewers report no concerns.
    """
    required = tuple(dict.fromkeys(str(role) for role in required_roles))
    if not required or any(role not in REVIEW_ROLES for role in required):
        raise ValueError("required_roles must contain one or more supported reviewer roles")
    digest = canonical_artifact_sha256(artifact)
    parsed = tuple(
        packet if isinstance(packet, AgentReviewPacket) else AgentReviewPacket.from_dict(packet)
        for packet in packets
    )

    integrity: list[str] = []
    completed = {packet.role for packet in parsed}
    missing = tuple(role for role in required if role not in completed)
    if missing:
        integrity.append("Required discipline reviewers are missing.")
    duplicates = sorted({
        role for role in completed if sum(item.role == role for item in parsed) > 1
    })
    if duplicates:
        integrity.append("More than one packet claims the same reviewer role: " + ", ".join(duplicates))
    if len({packet.agent_id for packet in parsed}) != len(parsed):
        integrity.append("Reviewer agent_id values are not distinct.")
    if len({packet.run_id for packet in parsed}) != len(parsed):
        integrity.append("Reviewer run_id values are not distinct.")
    for packet in parsed:
        if packet.artifact_sha256.lower() != digest:
            integrity.append(
                f"Reviewer {packet.agent_id} reviewed a different artifact digest."
            )
    if any(packet.role not in required for packet in parsed):
        integrity.append("A packet was supplied for a role outside required_roles.")

    claims: dict[str, dict[str, str]] = {}
    for packet in parsed:
        for finding in packet.findings:
            if finding.claim_key is None:
                continue
            value = json.dumps(
                finding.claim_value, sort_keys=True, separators=(",", ":"),
                ensure_ascii=False, allow_nan=False,
            )
            claims.setdefault(finding.claim_key, {})[value] = packet.role
    conflicts = tuple(sorted(
        key for key, values in claims.items() if len(values) > 1
    ))

    unresolved = tuple(
        f"{packet.role}:{finding.finding_id}"
        for packet in parsed for finding in packet.findings
        if finding.status == "concern"
        or (finding.severity in {"major", "critical"} and finding.status != "resolved")
    )
    not_assessable = tuple(
        f"{packet.role}:{finding.finding_id}"
        for packet in parsed for finding in packet.findings
        if finding.status == "not_assessable"
    )

    if integrity:
        status = "hold_integrity_or_coverage"
    elif conflicts:
        status = "conflicting_claims"
    elif not_assessable:
        status = "not_assessable"
    elif unresolved:
        status = "hold_for_resolution"
    else:
        status = "ready_for_human_review"

    return ReviewPanelResult(
        artifact_sha256=digest,
        status=status,
        required_roles=required,
        completed_roles=tuple(role for role in required if role in completed),
        missing_roles=missing,
        integrity_issues=tuple(integrity),
        conflicting_claims=conflicts,
        unresolved_findings=unresolved,
        not_assessable_findings=not_assessable,
        human_review_required=True,
        construction_approval_granted=False,
        reviewer_count=len(parsed),
    )
