from aster_core.code_governance import evaluate_code_gate


def complete_basis():
    digest = "a" * 64
    standard = {
        "standard_id": "BSEN1992-1-1:2023",
        "part": "EN 1992-1-1",
        "edition": "2023",
        "generation": "second_generation",
        "source_status": "verified_licensed_copy",
        "source": {
            "asset_id": "licensed-library/EC2-2023.pdf",
            "sha256": digest,
            "licence_basis": "user_or_institutional_licence",
            "verification_status": "verified",
            "verified_by": "qualified-reviewer-001",
            "verified_at": "2026-12-04",
        },
        "national_parameters": {
            "status": "verified_national_annex",
            "reference": "NA-BSEN1992-1-1:2023:2026",
            "verified_by": "qualified-reviewer-001",
        },
    }
    return {
        "design_basis_id": "PROJECT-DB-001",
        "jurisdiction": "United Kingdom",
        "approving_authority": "Relevant local building control authority",
        "project_specification_ref": "SPEC-REV-04",
        "standards": [standard],
        "clause_bindings": [
            {
                "check_id": "rc_beam_flexure",
                "standard_id": "BSEN1992-1-1:2023",
                "clause_reference": "Exact clause reference entered from the licensed project copy",
                "source_sha256": digest,
                "verification_status": "verified",
                "verified_by": "qualified-reviewer-001",
                "verified_at": "2026-12-04",
            }
        ],
    }


def test_exact_licensed_source_and_clause_binding_passes_only_the_source_gate():
    result = evaluate_code_gate(
        complete_basis(),
        required_standard_ids=["BSEN1992-1-1:2023"],
        required_check_ids=["rc_beam_flexure"],
    )
    assert result["ready_for_source_bound_calculation_review"] is True
    assert result["status"] == "ready_for_source_bound_calculation_review"
    assert result["construction_approval"] is False
    assert result["source_text_reproduced"] is False


def test_reference_only_source_is_not_enough():
    basis = complete_basis()
    basis["standards"][0]["source_status"] = "reference_only"
    result = evaluate_code_gate(
        basis,
        required_standard_ids=["BSEN1992-1-1:2023"],
        required_check_ids=["rc_beam_flexure"],
    )
    assert result["ready_for_source_bound_calculation_review"] is False
    assert any("licensed source copy is not verified" in x for x in result["errors"])


def test_missing_national_annex_blocks_eurocode_design_check():
    basis = complete_basis()
    basis["standards"][0].pop("national_parameters")
    result = evaluate_code_gate(
        basis,
        required_standard_ids=["BSEN1992-1-1:2023"],
        required_check_ids=["rc_beam_flexure"],
    )
    assert result["ready_for_source_bound_calculation_review"] is False
    assert any("National Annex/NDP" in x for x in result["errors"])


def test_clause_binding_must_match_the_verified_source_hash():
    basis = complete_basis()
    basis["clause_bindings"][0]["source_sha256"] = "b" * 64
    result = evaluate_code_gate(
        basis,
        required_standard_ids=["BSEN1992-1-1:2023"],
        required_check_ids=["rc_beam_flexure"],
    )
    assert result["ready_for_source_bound_calculation_review"] is False
    assert any("source hash does not match" in x for x in result["errors"])


def test_missing_clause_mapping_blocks_code_dependent_check():
    basis = complete_basis()
    basis["clause_bindings"] = []
    result = evaluate_code_gate(
        basis,
        required_standard_ids=["BSEN1992-1-1:2023"],
        required_check_ids=["rc_beam_flexure", "rc_beam_shear"],
    )
    assert result["ready_for_source_bound_calculation_review"] is False
    assert any("rc_beam_flexure" in x and "lack verified clause bindings" in x for x in result["errors"])


def test_mixed_code_generations_are_rejected():
    basis = complete_basis()
    old = dict(basis["standards"][0])
    old["standard_id"] = "BSEN1990-FIRST-GEN"
    old["part"] = "EN 1990"
    old["edition"] = "2002+A1:2005"
    old["generation"] = "first_generation"
    old["national_parameters"] = {
        "status": "verified_national_annex",
        "reference": "NA-EN1990-first-generation",
        "verified_by": "qualified-reviewer-001",
    }
    basis["standards"].append(old)
    result = evaluate_code_gate(
        basis,
        required_standard_ids=["BSEN1992-1-1:2023", "BSEN1990-FIRST-GEN"],
        required_check_ids=["rc_beam_flexure"],
    )
    assert result["ready_for_source_bound_calculation_review"] is False
    assert any("mixes generations" in x for x in result["errors"])


def test_nigeria_or_any_non_uk_project_is_not_forced_to_use_uk_national_annex():
    basis = complete_basis()
    basis["jurisdiction"] = "Nigeria"
    basis["standards"][0]["national_parameters"] = {
        "status": "authority_confirmed_not_applicable",
        "reference": "Written national/project authority disposition REF-001",
        "verified_by": "qualified-reviewer-001",
    }
    result = evaluate_code_gate(
        basis,
        required_standard_ids=["BSEN1992-1-1:2023"],
        required_check_ids=["rc_beam_flexure"],
    )
    assert result["ready_for_source_bound_calculation_review"] is True
