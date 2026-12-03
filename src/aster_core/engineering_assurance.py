"""Fail-closed engineering evidence checks used by ASTER workflows.

These validators do not perform structural calculations. They prevent unverified
drawing interpretations, code bases, manual-calculation reports or lifespan
claims from being promoted as engineering-ready records.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite
from typing import Any, Iterable, Mapping


SCOPE_EVIDENCE_KINDS = {
    "level_marker", "dimension", "section_reference", "view_extent",
    "grid_reference", "user_decision",
}
VERIFIED_EVIDENCE_STATES = {"source_verified", "user_confirmed"}
EUROCODE_FAMILIES = {f"EN_{year}" for year in range(1990, 2000)}


@dataclass(frozen=True)
class ValidationReport:
    valid: bool
    status: str
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_drawing_view_scope(
    view: Mapping[str, Any],
    known_storey_ids: Iterable[str],
) -> ValidationReport:
    """Validate floor/view links; orientation labels alone cannot assign a floor."""
    errors: list[str] = []
    warnings: list[str] = []
    view_id = str(view.get("view_id", "")).strip()
    if not view_id:
        errors.append("view_id is required")

    storey_ids = view.get("storey_ids", [])
    if not isinstance(storey_ids, list):
        errors.append("storey_ids must be a list")
        storey_ids = []
    known = set(known_storey_ids)
    unknown = sorted(set(storey_ids) - known)
    if unknown:
        errors.append(f"Unknown storey ids: {', '.join(unknown)}")

    scope = view.get("scope", "unknown")
    if scope not in {"single_storey", "multi_storey", "whole_building", "partial", "unknown"}:
        errors.append("Unsupported view scope")

    evidence = view.get("scope_evidence", [])
    if not isinstance(evidence, list):
        errors.append("scope_evidence must be a list")
        evidence = []
    usable = [
        item for item in evidence
        if isinstance(item, Mapping)
        and item.get("kind") in SCOPE_EVIDENCE_KINDS
        and str(item.get("evidence_id", "")).strip()
    ]

    orientation = str(view.get("orientation", "")).strip().lower()
    if storey_ids and not usable:
        errors.append(
            "Storey assignment lacks level, dimension, section, view-extent, grid or user-decision evidence"
        )
    if orientation in {"rear", "front", "left", "right", "north", "south", "east", "west"}:
        if storey_ids and all(
            isinstance(item, Mapping) and item.get("kind") == "orientation_label"
            for item in evidence
        ):
            errors.append("Facade orientation label alone cannot establish a floor assignment")

    if scope == "single_storey" and len(storey_ids) != 1:
        errors.append("single_storey scope requires exactly one linked storey")
    if scope in {"multi_storey", "whole_building"} and len(storey_ids) < 2:
        errors.append(f"{scope} scope requires at least two linked storeys")
    if not storey_ids and scope != "unknown":
        errors.append("A non-unknown scope requires one or more evidenced storey links")

    evidence_state = str(view.get("review_state", "extracted_unverified"))
    if evidence_state not in VERIFIED_EVIDENCE_STATES:
        warnings.append("View/storey interpretation is not source-verified or user-confirmed")
    if scope == "unknown":
        warnings.append("View scope remains unknown; do not use it as a floor-specific design input")

    design_eligible = not errors and evidence_state in VERIFIED_EVIDENCE_STATES and scope != "unknown"
    return ValidationReport(
        valid=not errors,
        status="design_eligible" if design_eligible else "not_ready_for_design",
        errors=tuple(errors),
        warnings=tuple(warnings),
    )


def find_dimension_conflicts(
    observations: Iterable[Mapping[str, Any]],
    *,
    absolute_tolerance: float = 1e-6,
    relative_tolerance: float = 1e-6,
) -> list[dict[str, Any]]:
    """Return conflicting observations without averaging or silently choosing one."""
    grouped: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for item in observations:
        key = str(item.get("dimension_key", "")).strip()
        unit = str(item.get("unit", "")).strip()
        value = item.get("value")
        if not key or not unit or not isinstance(value, (int, float)) or not isfinite(value):
            continue
        grouped.setdefault((key, unit), []).append(item)

    conflicts: list[dict[str, Any]] = []
    for (key, unit), items in grouped.items():
        values = [float(item["value"]) for item in items]
        if len(values) < 2:
            continue
        spread = max(values) - min(values)
        threshold = max(absolute_tolerance, relative_tolerance * max(abs(v) for v in values))
        if spread > threshold:
            conflicts.append({
                "dimension_key": key,
                "unit": unit,
                "observations": [dict(item) for item in items],
                "spread": spread,
                "status": "unresolved_conflict",
                "resolution": "required_authoritative_revision_or_user_decision",
            })
    return conflicts


def validate_design_basis(basis: Mapping[str, Any]) -> ValidationReport:
    """Require an explicit, source-verified code basis; never default a National Annex."""
    errors: list[str] = []
    warnings: list[str] = []
    required = (
        "jurisdiction_country", "approving_authority", "code_family", "code_part",
        "exact_edition", "amendments_status", "national_annex_status",
        "authoritative_source_ref", "source_access_status",
    )
    for field in required:
        if not str(basis.get(field, "")).strip():
            errors.append(f"{field} is required")

    code_family = str(basis.get("code_family", "")).strip()
    if code_family and code_family not in EUROCODE_FAMILIES and not code_family.startswith("BS_"):
        errors.append("code_family must use a registered Eurocode or British Standard family identifier")

    na_status = basis.get("national_annex_status")
    na_country = str(basis.get("national_annex_country", "")).strip()
    if code_family in EUROCODE_FAMILIES:
        if na_status not in {"verified", "not_applicable"}:
            errors.append("Eurocode National Annex/NDP status must be verified or explicitly not_applicable")
        if na_status == "verified" and not na_country:
            errors.append("Verified National Annex requires its country")
        jurisdiction = str(basis.get("jurisdiction_country", "")).strip().lower()
        if na_status == "verified" and na_country.lower() != jurisdiction:
            justification = str(basis.get("national_annex_use_justification", "")).strip()
            authority_approval = basis.get("national_annex_approved_by_authority") is True
            if not justification or not authority_approval:
                errors.append(
                    "A National Annex from another country requires explicit project justification "
                    "and approval by the responsible authority; it must never be assumed automatically"
                )
    elif na_status not in {"not_applicable", "verified"}:
        errors.append("Non-Eurocode basis must explicitly declare National Annex status")

    if basis.get("source_access_status") != "lawful_authoritative_access":
        errors.append("Code-dependent work requires lawful access to the authoritative edition")
    if basis.get("source_verification_status") != "verified":
        errors.append("Exact edition, amendment and source reference have not been verified")
    if basis.get("project_basis_approved") is not True:
        warnings.append("Project design basis has not been approved by the responsible engineer/client authority")

    ready = not errors and basis.get("project_basis_approved") is True
    return ValidationReport(
        valid=not errors,
        status="approved_design_basis" if ready else "not_ready_for_code_calculation",
        errors=tuple(errors),
        warnings=tuple(warnings),
    )


def validate_manual_calculation_record(record: Mapping[str, Any]) -> ValidationReport:
    """Require a reproducible manual calculation trace and a distinct oracle."""
    errors: list[str] = []
    required = (
        "calculation_id", "revision", "member_or_component_id", "solver_version",
        "model_sha256", "inputs", "standard_reference", "worked_steps",
        "governing_case", "result", "independent_check", "review_status",
    )
    for field in required:
        if field not in record or record.get(field) in (None, "", []):
            errors.append(f"{field} is required")

    inputs = record.get("inputs", [])
    if not isinstance(inputs, list) or not inputs:
        errors.append("At least one input with value, unit and provenance is required")
    elif any(
        not isinstance(item, Mapping)
        or item.get("value") is None
        or not str(item.get("unit", "")).strip()
        or not str(item.get("provenance", "")).strip()
        for item in inputs
    ):
        errors.append("Every calculation input requires value, unit and provenance")

    steps = record.get("worked_steps", [])
    if not isinstance(steps, list) or len(steps) < 3:
        errors.append("At least three explicit worked calculation steps are required")
    elif any(
        not isinstance(step, Mapping)
        or not str(step.get("equation", "")).strip()
        or not str(step.get("substitution", "")).strip()
        or step.get("result") is None
        or not str(step.get("unit", "")).strip()
        for step in steps
    ):
        errors.append("Every worked step requires equation, substitution, result and unit")

    standard = record.get("standard_reference", {})
    if not isinstance(standard, Mapping) or not all(
        str(standard.get(field, "")).strip()
        for field in ("code_part", "edition", "national_annex_status", "source_ref")
    ):
        errors.append("Standard reference must identify part, edition, National Annex status and source")

    check = record.get("independent_check", {})
    if not isinstance(check, Mapping):
        errors.append("independent_check must be an object")
    elif check.get("same_implementation_as_primary") is not False:
        errors.append("Independent check must not reuse the primary implementation as its oracle")
    elif not all(str(check.get(field, "")).strip() for field in ("method_id", "reference_id", "unit")):
        errors.append("Independent check requires a distinct method, reference and unit")

    if record.get("review_status") not in {"reviewed", "pending_review"}:
        errors.append("review_status must be reviewed or pending_review")
    status = "reproducible_pending_or_reviewed" if not errors else "not_reproducible"
    return ValidationReport(valid=not errors, status=status, errors=tuple(errors), warnings=())


def assess_remaining_service_life_evidence(
    assessment: Mapping[str, Any],
) -> ValidationReport:
    """Fail closed when a remaining-life number is not supported by condition evidence."""
    errors: list[str] = []
    warnings: list[str] = []
    if assessment.get("assessment_type") != "existing_structure":
        return ValidationReport(
            valid=True,
            status="remaining_life_not_applicable_to_new_design",
            errors=(),
            warnings=("For new design, report design working life and durability provisions, not a guaranteed actual lifespan.",),
        )

    evidence = set(assessment.get("evidence_types", []))
    required_evidence = {
        "inspection_and_defect_survey",
        "as_built_verification",
        "material_or_condition_tests",
        "exposure_and_environment",
        "maintenance_and_alteration_history",
    }
    missing = sorted(required_evidence - evidence)
    method = str(assessment.get("validated_method_id", "")).strip()
    calibration = str(assessment.get("calibration_reference", "")).strip()
    uncertainty = assessment.get("uncertainty_range_years")
    claimed = assessment.get("remaining_service_life_years")

    if missing:
        warnings.append("Missing remaining-life evidence: " + ", ".join(missing))
    if not method or not calibration:
        warnings.append("A validated deterioration/condition method and calibration reference are required")
    if not isinstance(uncertainty, (list, tuple)) or len(uncertainty) != 2:
        warnings.append("A quantified uncertainty range is required for a numerical remaining-life estimate")

    ready = not missing and bool(method) and bool(calibration) and isinstance(uncertainty, (list, tuple)) and len(uncertainty) == 2
    if not ready and claimed is not None:
        errors.append("A remaining-service-life number cannot be reported without adequate condition evidence, validated method and uncertainty")
    if not ready:
        return ValidationReport(
            valid=not errors,
            status="not_assessable",
            errors=tuple(errors),
            warnings=tuple(warnings + ["Drawings alone do not establish remaining service life."]),
        )

    low, high = uncertainty
    if not all(isinstance(x, (int, float)) and isfinite(x) for x in (low, high)) or low < 0 or high < low:
        errors.append("uncertainty_range_years must be a non-negative [low, high] interval")
    if claimed is not None and (not isinstance(claimed, (int, float)) or claimed < 0):
        errors.append("remaining_service_life_years must be a non-negative number")
    if errors:
        return ValidationReport(
            valid=False,
            status="not_assessable",
            errors=tuple(errors),
            warnings=(),
        )
    return ValidationReport(
        valid=True,
        status="evidence_supported_estimate" if claimed is not None else "evidence_ready_for_engineer_estimate",
        errors=(),
        warnings=(),
    )
