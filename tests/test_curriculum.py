from copy import deepcopy

from aster_core.curriculum import audit_curriculum, load_curriculum_registry


def test_engineering_operator_curriculum_has_complete_interdisciplinary_specification():
    raw = load_curriculum_registry()
    result = audit_curriculum(raw)

    assert result.specification_valid is True
    assert result.module_count == 11
    assert result.lesson_count == 22
    assert raw["training_data_status"] == "not_generated"
    assert raw["model_contract"]["execution_authority"] == "deterministic_tools_only"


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
    raw["modules"][0]["prerequisites"] = ["independent-review"]

    result = audit_curriculum(raw)

    assert result.specification_valid is False
    assert any("contains a cycle" in item for item in result.errors)


def test_curriculum_requires_zero_tolerance_for_critical_errors():
    raw = deepcopy(load_curriculum_registry())
    raw["modules"][0]["lessons"][0]["critical_error_tolerance"] = 1

    result = audit_curriculum(raw)

    assert result.specification_valid is False
    assert any("zero critical errors" in item for item in result.errors)
