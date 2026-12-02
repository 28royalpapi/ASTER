from copy import deepcopy

from aster_core.curriculum import audit_curriculum, load_curriculum_registry


def test_master_curriculum_covers_all_five_schools_and_conventional_building_scope():
    raw = load_curriculum_registry()
    result = audit_curriculum(raw)

    assert result.specification_valid is True
    assert result.school_count == 5
    assert result.module_count == 29
    assert result.lesson_count == 58
    assert result.example_family_count >= 100
    assert result.example_blueprint_count == 145
    assert result.eurocode_family_count == 10
    assert result.legacy_bs_family_count == 4
    assert result.supporting_standard_count == 5
    assert result.practical_task_count >= 170
    assert raw["training_data_status"] == "not_generated"
    assert raw["model_contract"]["execution_authority"] == "deterministic_tools_only"
    assert "3D concrete printing" in " ".join(raw["scope"]["deferred"])


def test_curriculum_rejects_any_permission_for_model_to_approve_construction():
    raw = deepcopy(load_curriculum_registry())
    raw["model_contract"]["construction_approval_allowed"] = True

    result = audit_curriculum(raw)

    assert result.specification_valid is False
    assert any("must never grant construction approval" in item for item in result.errors)


def test_curriculum_rejects_missing_independent_oracle_gate():
    raw = deepcopy(load_curriculum_registry())
    raw["dataset_quality_gates"]["independent_reference_oracle"] = False

    result = audit_curriculum(raw)

    assert result.specification_valid is False
    assert any("independent_reference_oracle" in item for item in result.errors)


def test_curriculum_rejects_cycles_in_module_prerequisites():
    raw = deepcopy(load_curriculum_registry())
    raw["modules"][0]["prerequisites"] = [raw["modules"][-1]["id"]]

    result = audit_curriculum(raw)

    assert result.specification_valid is False
    assert any("contains a cycle" in item for item in result.errors)


def test_curriculum_requires_zero_tolerance_for_critical_errors():
    raw = deepcopy(load_curriculum_registry())
    raw["modules"][0]["lessons"][0]["critical_error_tolerance"] = 1

    result = audit_curriculum(raw)

    assert result.specification_valid is False
    assert any("zero critical errors" in item for item in result.errors)


def test_curriculum_rejects_incomplete_block_dimensions():
    raw = deepcopy(load_curriculum_registry())
    raw["editable_assumptions"]["block_dimensions"]["required"] = ["thickness", "unit"]

    result = audit_curriculum(raw)

    assert result.specification_valid is False
    assert any("Blockwork must require" in item for item in result.errors)


def test_curriculum_rejects_lifespan_claims_from_drawings_alone():
    raw = deepcopy(load_curriculum_registry())
    raw["existing_structural_assessment"]["lifespan"]["remaining_life"] = (
        "Calculate remaining years directly from structural drawings alone."
    )

    result = audit_curriculum(raw)

    assert result.specification_valid is False
    assert any("drawings alone" in item for item in result.errors)


def test_curriculum_requires_each_module_to_have_example_families_and_practical_tasks():
    raw = deepcopy(load_curriculum_registry())
    raw["modules"][0]["worked_example_families"] = []
    raw["modules"][1]["lessons"][0]["practical_tasks"] = []

    result = audit_curriculum(raw)

    assert result.specification_valid is False
    assert any("worked-example families" in item for item in result.errors)
    assert any("practical tasks" in item for item in result.errors)


def test_curriculum_requires_contextual_chat_and_dual_model_capability():
    raw = deepcopy(load_curriculum_registry())
    raw["model_contract"]["contextual_chat"]["must_not_be_an_isolated_generic_chatbot"] = False

    result = audit_curriculum(raw)

    assert result.specification_valid is False
    assert any("isolated generic chatbot" in item for item in result.errors)


def test_curriculum_requires_all_eurocode_families_and_legacy_bs_status():
    raw = deepcopy(load_curriculum_registry())
    raw["standards_catalogue"]["eurocode_families"] = [
        item for item in raw["standards_catalogue"]["eurocode_families"]
        if item["id"] != "BS_EN_1992"
    ]
    raw["standards_catalogue"]["legacy_bs_families"][0]["new_design_default"] = True

    result = audit_curriculum(raw)

    assert result.specification_valid is False
    assert any("EN 1990 through EN 1999" in item for item in result.errors)
    assert any("BS 8110" in item for item in result.errors)


def test_curriculum_requires_contextual_questions_for_mix_block_roof_and_resources():
    raw = deepcopy(load_curriculum_registry())
    raw["design_basis_dialogue"]["conditional_questions"] = []

    result = audit_curriculum(raw)

    assert result.specification_valid is False
    assert any("Conditional intake questions" in item for item in result.errors)


def test_curriculum_requires_mix_quality_and_downstream_impact_rules():
    raw = deepcopy(load_curriculum_registry())
    raw["editable_assumptions"]["concrete_mix"]["safeguards"] = [
        "This is an example.",
        "Change the displayed quantity.",
        "Continue."
    ]

    result = audit_curriculum(raw)

    assert result.specification_valid is False
    assert any("unqualified mixes" in item for item in result.errors)
