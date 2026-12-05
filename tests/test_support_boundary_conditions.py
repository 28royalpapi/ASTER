import pytest

from aster_core.frame2d import analyze_frame2d, load_frame_model
from aster_core.support_boundary_conditions import (
    BoundaryConditionError, resolve_support, validate_member_end_condition,
)


def teaching_support(support_id, support_type, statement):
    return {
        "support_id": support_id,
        "support_type": support_type,
        "basis": {
            "basis_type": "explicit_problem_statement",
            "explicit_statement": statement,
            "not_for_project_use": True,
        },
    }


def project_support(support_id, support_type):
    return {
        "support_id": support_id,
        "support_type": support_type,
        "basis": {
            "basis_type": "drawing_detail",
            "verification_status": "verified",
            "verified_by": "qualified-reviewer-001",
            "verified_at": "2026-12-04",
            "evidence": {
                "document_id": "S-100",
                "revision": "P03",
                "sheet_id": "S-100",
                "page_number": 1,
                "region_id": "detail-4",
            },
        },
    }


@pytest.mark.parametrize(
    "support_type,expected",
    [
        ("fixed", {"ux": True, "uy": True, "rz": True}),
        ("pinned", {"ux": True, "uy": True, "rz": False}),
        ("roller_free_x", {"ux": False, "uy": True, "rz": False}),
        ("roller_free_y", {"ux": True, "uy": False, "rz": False}),
        ("free", {"ux": False, "uy": False, "rz": False}),
    ],
)
def test_support_types_map_to_explicit_global_dofs(support_type, expected):
    resolved = resolve_support(
        teaching_support("S1", support_type, f"Assume a {support_type} idealisation."),
        context="teaching",
    )
    assert resolved["restraints"] == expected
    assert resolved["status"] == "teaching_idealisation_only"
    assert resolved["eligible_for_project_analysis"] is False
    assert resolved["code_design_status"] == "not_authorised_by_boundary_condition_resolution"


def test_project_fixed_support_requires_verified_drawing_region_and_sets_zero_rotation():
    resolved = resolve_support(project_support("BASE-01", "fixed"), context="project")
    assert resolved["restraints"] == {"ux": True, "uy": True, "rz": True}
    assert resolved["rotation"] == "zero_rotation"
    assert resolved["eligible_for_project_analysis"] is True


def test_unverified_project_support_fails_closed():
    raw = project_support("BASE-02", "fixed")
    raw["basis"]["verification_status"] = "unverified"
    with pytest.raises(BoundaryConditionError, match="not engineer-verified"):
        resolve_support(raw, context="project")


def test_fixed_support_without_detail_evidence_fails_closed():
    raw = project_support("BASE-03", "fixed")
    del raw["basis"]["evidence"]["region_id"]
    with pytest.raises(BoundaryConditionError, match="region_id"):
        resolve_support(raw, context="project")


@pytest.mark.parametrize("unsupported", ["rotational_spring", "semi_rigid", "inclined_roller", "hinge"])
def test_unsupported_support_idealisation_is_not_silently_approximated(unsupported):
    with pytest.raises(BoundaryConditionError, match="unsupported support_type"):
        resolve_support(
            teaching_support("S4", unsupported, "Explicit unsupported idealisation."),
            context="teaching",
        )


def test_teaching_assumption_cannot_be_used_as_project_evidence():
    with pytest.raises(BoundaryConditionError, match="project support requires"):
        resolve_support(
            teaching_support("S5", "fixed", "Both beam ends are fixed."),
            context="project",
        )


def test_frame_solver_gives_zero_rotation_at_both_explicitly_fixed_beam_ends():
    left = resolve_support(
        teaching_support("A", "fixed", "The beam is fixed at its left end for this teaching case."),
        context="teaching",
    )
    right = resolve_support(
        teaching_support("B", "fixed", "The beam is fixed at its right end for this teaching case."),
        context="teaching",
    )
    mid = resolve_support(
        teaching_support("M", "free", "The internal mesh node is free for this teaching case."),
        context="teaching",
    )
    raw = {
        "schema_version": "1.0.0",
        "model_id": "FIXED-FIXED-UDL-01",
        "project_id": "TEACHING-ONLY",
        "units": {
            "length": "mm", "force": "N", "moment": "N*mm",
            "stress": "N/mm2", "area": "mm2", "inertia": "mm4",
            "distributed_load": "N/mm",
        },
        "load_cases": [{"load_case_id": "G", "name": "Uniform load"}],
        "load_combinations": [],
        "nodes": [
            {"node_id": "A", "x_mm": 0, "y_mm": 0, "restraints": left["restraints"], "loads": {}},
            {"node_id": "M", "x_mm": 1500, "y_mm": 0, "restraints": mid["restraints"], "loads": {}},
            {"node_id": "B", "x_mm": 3000, "y_mm": 0, "restraints": right["restraints"], "loads": {}},
        ],
        "members": [
            {
                "member_id": "AB-1", "start_node": "A", "end_node": "M",
                "elastic_modulus_n_per_mm2": 200000, "area_mm2": 10000,
                "inertia_mm4": 800000000,
                "loads": [{"load_case_id": "G", "qx_n_per_mm": 0, "qy_n_per_mm": -10}],
            },
            {
                "member_id": "AB-2", "start_node": "M", "end_node": "B",
                "elastic_modulus_n_per_mm2": 200000, "area_mm2": 10000,
                "inertia_mm4": 800000000,
                "loads": [{"load_case_id": "G", "qx_n_per_mm": 0, "qy_n_per_mm": -10}],
            },
        ],
        "provenance": {
            "source": "Synthetic fixed-fixed Euler-Bernoulli beam teaching idealisation",
            "not_for_construction_use": True,
            "support_basis": "explicit_problem_statement",
            "code_design_status": "not_assessed",
        },
    }
    report = analyze_frame2d(load_frame_model(raw))
    case = report["load_cases"][0]
    assert case["displacements"]["A"]["rz_rad"] == pytest.approx(0.0, abs=1e-14)
    assert case["displacements"]["B"]["rz_rad"] == pytest.approx(0.0, abs=1e-14)
    assert abs(case["displacements"]["M"]["uy_mm"]) > 0
    assert case["equilibrium_check"]["status"] == "pass"


def test_frame_solver_member_release_is_rejected_by_scope_guard():
    with pytest.raises(BoundaryConditionError, match="not supported"):
        validate_member_end_condition({
            "member_id": "B1",
            "start_end_condition": "pinned_release",
            "end_end_condition": "rigid_continuity",
        })


def test_frame_solver_requires_explicit_evidenced_rigid_connection_declaration():
    with pytest.raises(BoundaryConditionError, match="must be explicit"):
        validate_member_end_condition({"member_id": "B2"})
    result = validate_member_end_condition({
        "member_id": "B2",
        "start_end_condition": "rigid_continuity",
        "end_end_condition": "rigid_continuity",
        "basis": {
            "basis_type": "approved_analysis_model",
            "verification_status": "verified",
            "verified_by": "qualified-reviewer-001",
            "verified_at": "2026-12-04",
            "evidence": {
                "model_id": "MODEL-001",
                "revision": "P03",
                "approval_reference": "ENG-APPROVAL-001"
            }
        }
    })
    assert result["status"] == "verified_rigid_continuity_idealisation"
