"""Fail-closed project code and clause-source gate for ASTER.

This module validates provenance and completeness metadata for licensed standards.
It does not contain copyrighted standards text, interpret clauses, verify a licence
contract, calculate resistance, or approve a design.
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_EUROCODE_PREFIXES = ("EN199", "BSEN199", "NA-BSEN199")


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _source_is_verified(standard: Mapping[str, Any]) -> tuple[bool, list[str]]:
    errors: list[str] = []
    standard_id = str(standard.get("standard_id", "<unknown>"))
    if not _text(standard.get("part")):
        errors.append(f"{standard_id}: exact standard part is missing")
    if not _text(standard.get("edition")):
        errors.append(f"{standard_id}: exact edition is missing")
    if standard.get("source_status") != "verified_licensed_copy":
        errors.append(f"{standard_id}: licensed source copy is not verified")
    source = standard.get("source")
    if not isinstance(source, Mapping):
        errors.append(f"{standard_id}: source provenance is missing")
    else:
        if not _text(source.get("asset_id")):
            errors.append(f"{standard_id}: licensed source asset_id is missing")
        digest = source.get("sha256")
        if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
            errors.append(f"{standard_id}: source SHA-256 must be a 64-character lowercase hex digest")
        if not _text(source.get("licence_basis")):
            errors.append(f"{standard_id}: licence basis is not recorded")
        if source.get("verification_status") != "verified":
            errors.append(f"{standard_id}: source identity/licence verification is incomplete")
        if not _text(source.get("verified_by")) or not _text(source.get("verified_at")):
            errors.append(f"{standard_id}: source reviewer and verification date are required")

    if standard_id.startswith(_EUROCODE_PREFIXES):
        national = standard.get("national_parameters")
        if not isinstance(national, Mapping):
            errors.append(f"{standard_id}: applicable National Annex/NDP disposition is missing")
        else:
            if national.get("status") not in {
                "verified_national_annex",
                "authority_confirmed_national_document",
                "authority_confirmed_not_applicable",
            }:
                errors.append(f"{standard_id}: National Annex/NDP status is not verified")
            if not _text(national.get("reference")) or not _text(national.get("verified_by")):
                errors.append(f"{standard_id}: National Annex/NDP reference and reviewer are required")
    return not errors, errors


def evaluate_code_gate(
    design_basis: Mapping[str, Any],
    *,
    required_standard_ids: Sequence[str],
    required_check_ids: Sequence[str],
) -> dict[str, Any]:
    """Check whether code-dependent checks have an exact project-bound source basis.

    A passed result is only a prerequisite gate. It does not mean that calculations
    are implemented or correct, or that any design is approved for construction.
    """
    errors: list[str] = []
    warnings = [
        "A passed source gate does not validate equations, solvers, member capacity, detailing or construction safety.",
        "Every design result still requires an independently validated calculation path and qualified engineer review.",
    ]
    if not isinstance(design_basis, Mapping):
        design_basis = {}
        errors.append("Project design basis must be an object")

    for key in ("design_basis_id", "jurisdiction", "approving_authority", "project_specification_ref"):
        if not _text(design_basis.get(key)):
            errors.append(f"Project design basis requires {key}")

    standards = design_basis.get("standards")
    if not isinstance(standards, list):
        standards = []
        errors.append("Project design basis requires a standards array")
    by_id: dict[str, Mapping[str, Any]] = {}
    generations: set[str] = set()
    for standard in standards:
        if not isinstance(standard, Mapping):
            errors.append("Each selected standard must be an object")
            continue
        sid = standard.get("standard_id")
        if not _text(sid):
            errors.append("Each selected standard requires standard_id")
            continue
        if sid in by_id:
            errors.append(f"Duplicate selected standard: {sid}")
            continue
        by_id[str(sid)] = standard
        generation = standard.get("generation")
        if not _text(generation):
            errors.append(f"{sid}: standard generation must be explicit")
        else:
            generations.add(str(generation))
        _, source_errors = _source_is_verified(standard)
        errors.extend(source_errors)

    missing_standards = sorted(set(required_standard_ids) - set(by_id))
    if missing_standards:
        errors.append("Required standards are not selected: " + ", ".join(missing_standards))

    if len(generations) > 1:
        errors.append(
            "Selected code suite mixes generations; ASTER will not combine first-, second-generation "
            "or legacy rules without an explicitly validated transition design basis"
        )

    clause_bindings = design_basis.get("clause_bindings")
    if not isinstance(clause_bindings, list):
        clause_bindings = []
        errors.append("Clause bindings must be an array")
    bound_checks: set[str] = set()
    for binding in clause_bindings:
        if not isinstance(binding, Mapping):
            errors.append("Each clause binding must be an object")
            continue
        check_id = binding.get("check_id")
        standard_id = binding.get("standard_id")
        if not _text(check_id) or not _text(standard_id):
            errors.append("Clause binding requires check_id and standard_id")
            continue
        standard = by_id.get(str(standard_id))
        if standard is None:
            errors.append(f"{check_id}: clause binding refers to an unselected standard {standard_id}")
            continue
        source = standard.get("source", {})
        source_hash = source.get("sha256") if isinstance(source, Mapping) else None
        if not _text(binding.get("clause_reference")):
            errors.append(f"{check_id}: exact clause/table/annex reference is missing")
        if binding.get("source_sha256") != source_hash:
            errors.append(f"{check_id}: clause binding source hash does not match selected licensed source")
        if binding.get("verification_status") != "verified":
            errors.append(f"{check_id}: clause mapping has not been verified")
        if not _text(binding.get("verified_by")) or not _text(binding.get("verified_at")):
            errors.append(f"{check_id}: clause mapping reviewer and date are required")
        if check_id in bound_checks:
            errors.append(f"{check_id}: duplicate clause binding")
        bound_checks.add(str(check_id))

    missing_checks = sorted(set(required_check_ids) - bound_checks)
    if missing_checks:
        errors.append("Code-dependent checks lack verified clause bindings: " + ", ".join(missing_checks))

    ready = not errors
    return {
        "design_basis_id": design_basis.get("design_basis_id"),
        "jurisdiction": design_basis.get("jurisdiction"),
        "status": "ready_for_source_bound_calculation_review" if ready else "blocked_missing_or_unverified_code_basis",
        "ready_for_source_bound_calculation_review": ready,
        "selected_standard_ids": sorted(by_id),
        "verified_clause_check_ids": sorted(bound_checks),
        "required_check_ids": sorted(set(required_check_ids)),
        "errors": errors,
        "warnings": warnings,
        "construction_approval": False,
        "source_text_reproduced": False,
    }
