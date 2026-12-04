"""Evidence-gated support and member-end idealisation for ASTER's 2D frame solver.

This module maps explicitly stated support idealisations to the boolean DOFs
accepted by frame2d.py. It does not infer supports from a drawing and does not
implement springs, arbitrary inclined rollers, or member-end releases.
"""
from __future__ import annotations

from typing import Any, Mapping


class BoundaryConditionError(ValueError):
    """Raised when a support or connection condition is unsupported or unverified."""


# Each tuple is (ux restrained, uy restrained, rz restrained).
# Roller names describe the free global translation, not the contact normal.
_SUPPORTS: dict[str, tuple[bool, bool, bool]] = {
    "fixed": (True, True, True),
    "pinned": (True, True, False),
    "roller_free_x": (False, True, False),
    "roller_free_y": (True, False, False),
    "free": (False, False, False),
}


def _non_empty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _verified_project_basis(basis: Mapping[str, Any], support_id: str) -> dict[str, Any]:
    kind = basis.get("basis_type")
    if kind not in {"drawing_detail", "approved_analysis_model", "engineer_instruction"}:
        raise BoundaryConditionError(
            f"{support_id}: project support requires drawing_detail, "
            "approved_analysis_model or engineer_instruction evidence"
        )
    if basis.get("verification_status") != "verified":
        raise BoundaryConditionError(f"{support_id}: support evidence is not engineer-verified")
    if not _non_empty(basis.get("verified_by")) or not _non_empty(basis.get("verified_at")):
        raise BoundaryConditionError(f"{support_id}: reviewer identity and verification date are required")

    evidence = basis.get("evidence")
    if not isinstance(evidence, Mapping):
        raise BoundaryConditionError(f"{support_id}: support evidence record is required")

    if kind == "drawing_detail":
        required = ("document_id", "revision", "sheet_id", "region_id")
        missing = [key for key in required if not _non_empty(evidence.get(key))]
        page = evidence.get("page_number")
        if isinstance(page, bool) or not isinstance(page, int) or page < 1:
            missing.append("page_number (1-based)")
        if missing:
            raise BoundaryConditionError(
                f"{support_id}: drawing evidence missing {', '.join(missing)}"
            )
    elif kind == "approved_analysis_model":
        required = ("model_id", "revision", "approval_reference")
        missing = [key for key in required if not _non_empty(evidence.get(key))]
        if missing:
            raise BoundaryConditionError(
                f"{support_id}: approved analysis model evidence missing {', '.join(missing)}"
            )
    elif kind == "engineer_instruction":
        if not _non_empty(evidence.get("instruction_reference")):
            raise BoundaryConditionError(
                f"{support_id}: engineer instruction reference is required"
            )
    return dict(evidence)


def _teaching_basis(basis: Mapping[str, Any], support_id: str) -> dict[str, Any]:
    if basis.get("basis_type") != "explicit_problem_statement":
        raise BoundaryConditionError(
            f"{support_id}: teaching idealisation must be explicitly stated in the problem"
        )
    if not _non_empty(basis.get("explicit_statement")):
        raise BoundaryConditionError(
            f"{support_id}: the explicit support condition statement is required"
        )
    if basis.get("not_for_project_use") is not True:
        raise BoundaryConditionError(
            f"{support_id}: teaching assumptions must be explicitly barred from project use"
        )
    return {"explicit_statement": basis["explicit_statement"]}


def resolve_support(raw: Mapping[str, Any], *, context: str = "project") -> dict[str, Any]:
    """Resolve one support idealisation, requiring evidence appropriate to context.

    Supported 2D conditions:
      fixed: ux=0, uy=0, rz=0
      pinned: ux=0, uy=0, rz free
      roller_free_x: ux free, uy=0, rz free
      roller_free_y: ux=0, uy free, rz free
      free: all three DOFs free

    context='project' requires verified project evidence. context='teaching'
    accepts only an explicit problem-statement idealisation and labels the result
    teaching-only. A passing result is not a code design or construction approval.
    """
    if not isinstance(raw, Mapping):
        raise BoundaryConditionError("Support definition must be an object")
    support_id = raw.get("support_id")
    support_type = raw.get("support_type")
    if not _non_empty(support_id):
        raise BoundaryConditionError("support_id is required")
    if support_type not in _SUPPORTS:
        raise BoundaryConditionError(
            f"{support_id}: unsupported support_type {support_type!r}; "
            "springs, semi-rigid restraints and inclined rollers are not implemented"
        )
    if context not in {"project", "teaching"}:
        raise BoundaryConditionError("context must be 'project' or 'teaching'")

    basis = raw.get("basis")
    if not isinstance(basis, Mapping):
        raise BoundaryConditionError(f"{support_id}: an explicit support basis is required")
    evidence = (
        _verified_project_basis(basis, support_id)
        if context == "project"
        else _teaching_basis(basis, support_id)
    )
    ux, uy, rz = _SUPPORTS[support_type]
    return {
        "support_id": str(support_id),
        "support_type": support_type,
        "restraints": {"ux": ux, "uy": uy, "rz": rz},
        "rotation": "zero_rotation" if rz else "free_rotation",
        "translations": {
            "ux": "restrained" if ux else "free",
            "uy": "restrained" if uy else "free",
        },
        "basis_type": basis["basis_type"],
        "evidence": evidence,
        "status": "project_evidence_verified" if context == "project" else "teaching_idealisation_only",
        "eligible_for_project_analysis": context == "project",
        "code_design_status": "not_authorised_by_boundary_condition_resolution",
        "solver_compatibility": "aster-frame2d-0.1.0_boolean_global_dofs",
    }


def validate_member_end_condition(
    raw: Mapping[str, Any],
    *,
    context: str = "project",
) -> dict[str, Any]:
    """Require explicit, evidenced member-end idealisation for every frame member."""
    if not isinstance(raw, Mapping):
        raise BoundaryConditionError("Member end condition must be an object")
    member_id = raw.get("member_id")
    if not _non_empty(member_id):
        raise BoundaryConditionError("member_id is required")
    start = raw.get("start_end_condition")
    end = raw.get("end_end_condition")
    if not _non_empty(start) or not _non_empty(end):
        raise BoundaryConditionError(
            f"{member_id}: start_end_condition and end_end_condition must be explicit"
        )
    allowed = {"rigid_continuity"}
    if start not in allowed or end not in allowed:
        raise BoundaryConditionError(
            f"{member_id}: pin/hinge/release or semi-rigid member ends are not supported "
            "by aster-frame2d-0.1.0; do not approximate them as rigid joints"
        )
    basis = raw.get("basis")
    if not isinstance(basis, Mapping):
        raise BoundaryConditionError(f"{member_id}: evidence for the member-end idealisation is required")
    if context == "project":
        evidence = _verified_project_basis(basis, str(member_id))
    elif context == "teaching":
        evidence = _teaching_basis(basis, str(member_id))
    else:
        raise BoundaryConditionError("context must be 'project' or 'teaching'")
    return {
        "member_id": str(member_id),
        "start_end_condition": start,
        "end_end_condition": end,
        "basis_type": basis["basis_type"],
        "evidence": evidence,
        "status": "verified_rigid_continuity_idealisation" if context == "project" else "teaching_idealisation_only",
        "eligible_for_project_analysis": context == "project",
        "solver_compatibility": "aster-frame2d-0.1.0",
    }
