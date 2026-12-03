from aster_core.engineering_assurance import (
    assess_remaining_service_life_evidence,
    find_dimension_conflicts,
    validate_design_basis,
    validate_drawing_view_scope,
    validate_manual_calculation_record,
)


def test_rear_elevation_orientation_alone_cannot_assign_ground_floor():
    report = validate_drawing_view_scope(
        {
            "view_id": "A-201-REAR",
            "view_type": "elevation",
            "orientation": "rear",
            "scope": "single_storey",
            "storey_ids": ["GF"],
            "scope_evidence": [{"evidence_id": "E1", "kind": "orientation_label"}],
            "review_state": "source_verified",
        },
        {"GF", "FF", "SF"},
    )
    assert not report.valid
    assert report.status == "not_ready_for_design"
    assert any("orientation label alone" in error for error in report.errors)


def test_whole_building_elevation_can_link_to_multiple_floors_with_level_evidence():
    report = validate_drawing_view_scope(
        {
            "view_id": "A-202-REAR",
            "view_type": "elevation",
            "orientation": "rear",
            "scope": "whole_building",
            "storey_ids": ["GF", "FF", "SF"],
            "scope_evidence": [
                {"evidence_id": "L0", "kind": "level_marker"},
                {"evidence_id": "L1", "kind": "level_marker"},
                {"evidence_id": "L2", "kind": "level_marker"},
            ],
            "review_state": "user_confirmed",
        },
        {"GF", "FF", "SF"},
    )
    assert report.valid
    assert report.status == "design_eligible"


def test_storey_link_without_evidence_is_rejected():
    report = validate_drawing_view_scope(
        {"view_id": "S1", "scope": "single_storey", "storey_ids": ["GF"]},
        {"GF"},
    )
    assert not report.valid
    assert any("lacks level" in error for error in report.errors)


def test_conflicting_dimensions_are_reported_not_averaged():
    conflicts = find_dimension_conflicts([
        {"dimension_key": "GRID-A-B", "value": 4200, "unit": "mm", "evidence_id": "S1"},
        {"dimension_key": "GRID-A-B", "value": 4500, "unit": "mm", "evidence_id": "S2"},
    ])
    assert len(conflicts) == 1
    assert conflicts[0]["status"] == "unresolved_conflict"
    assert conflicts[0]["resolution"] == "required_authoritative_revision_or_user_decision"


def test_distinct_units_are_not_compared_without_conversion():
    conflicts = find_dimension_conflicts([
        {"dimension_key": "SPAN-1", "value": 4.2, "unit": "m", "evidence_id": "S1"},
        {"dimension_key": "SPAN-1", "value": 4200, "unit": "mm", "evidence_id": "S2"},
    ])
    assert conflicts == []


def _approved_basis():
    return {
        "jurisdiction_country": "Nigeria",
        "approving_authority": "Project approving authority",
        "code_family": "EN_1992",
        "code_part": "EN 1992-1-1",
        "exact_edition": "project-verified edition identifier",
        "amendments_status": "verified no known amendment omitted",
        "national_annex_status": "verified",
        "national_annex_country": "Nigeria",
        "authoritative_source_ref": "licensed-source-record-01",
        "source_access_status": "lawful_authoritative_access",
        "source_verification_status": "verified",
        "project_basis_approved": True,
    }


def test_code_basis_requires_verified_project_specific_national_annex():
    report = validate_design_basis(_approved_basis())
    assert report.valid
    assert report.status == "approved_design_basis"


def test_uk_national_annex_is_not_automatically_used_for_nigeria():
    basis = _approved_basis()
    basis["national_annex_country"] = "United Kingdom"
    report = validate_design_basis(basis)
    assert not report.valid
    assert any("requires explicit project justification" in error for error in report.errors)


def test_non_local_national_annex_can_only_be_used_with_explicit_approval():
    basis = _approved_basis()
    basis["national_annex_country"] = "United Kingdom"
    basis["national_annex_use_justification"] = "Contract explicitly adopts this National Annex for this project."
    basis["national_annex_approved_by_authority"] = True
    report = validate_design_basis(basis)
    assert report.valid


def test_unverified_standard_edition_blocks_code_dependent_calculation():
    basis = _approved_basis()
    basis["source_verification_status"] = "pending"
    report = validate_design_basis(basis)
    assert not report.valid


def test_manual_calculation_requires_visible_steps_and_independent_oracle():
    record = {
        "calculation_id": "C-01",
        "revision": "A",
        "member_or_component_id": "COL-GF-01",
        "solver_version": "aster-engine-pending",
        "model_sha256": "a" * 64,
        "inputs": [{"name": "N_Ed", "value": 500, "unit": "kN", "provenance": "analysis-run-1"}],
        "standard_reference": {
            "code_part": "EN 1992-1-1",
            "edition": "verified-edition",
            "national_annex_status": "verified",
            "source_ref": "licensed-source-record-01",
        },
        "worked_steps": [
            {"equation": "Step 1", "substitution": "Inputs", "result": 1, "unit": "kN"},
            {"equation": "Step 2", "substitution": "Values", "result": 2, "unit": "mm"},
            {"equation": "Step 3", "substitution": "Values", "result": 3, "unit": "mm2"},
        ],
        "governing_case": "ULS-01",
        "result": {"value": 3, "unit": "mm2"},
        "independent_check": {
            "same_implementation_as_primary": False,
            "method_id": "hand-check-v1",
            "reference_id": "oracle-001",
            "unit": "mm2",
        },
        "review_status": "pending_review",
    }
    assert validate_manual_calculation_record(record).valid
    record["independent_check"]["same_implementation_as_primary"] = True
    assert not validate_manual_calculation_record(record).valid


def test_drawings_alone_cannot_produce_remaining_life_number():
    report = assess_remaining_service_life_evidence({
        "assessment_type": "existing_structure",
        "evidence_types": ["structural_drawings"],
        "remaining_service_life_years": 25,
    })
    assert report.status == "not_assessable"
    assert not report.valid
    assert any("Drawings alone" in warning for warning in report.warnings)


def test_new_design_reports_design_working_life_not_guaranteed_remaining_life():
    report = assess_remaining_service_life_evidence({
        "assessment_type": "new_design",
        "design_working_life_years": 50,
    })
    assert report.valid
    assert report.status == "remaining_life_not_applicable_to_new_design"
