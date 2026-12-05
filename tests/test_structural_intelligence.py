from copy import deepcopy

from aster_core.structural_intelligence import (
    audit_structural_intelligence,
    load_structural_intelligence,
)


def test_structural_curriculum_is_granular_and_auditable():
    raw = load_structural_intelligence()
    result = audit_structural_intelligence(raw)
    assert result.specification_valid, result.errors
    assert result.domain_count >= 10
    assert result.topic_count >= 100
    assert result.target_example_count == 2_020_000
    assert result.llm_model_selected is False


def test_platform_scope_is_exactly_desktop_operating_systems():
    raw = load_structural_intelligence()
    result = audit_structural_intelligence(raw)
    assert result.platform_targets == ("Windows", "Linux", "macOS")
    assert result.specification_valid


def test_mobile_platforms_cannot_be_added():
    raw = deepcopy(load_structural_intelligence())
    raw["platforms"]["supported"].append("Android")
    result = audit_structural_intelligence(raw)
    assert not result.specification_valid
    assert any("exactly Windows, Linux and macOS" in error for error in result.errors)


def test_duplicate_topic_ids_are_rejected():
    raw = deepcopy(load_structural_intelligence())
    raw["curriculum_domains"][1]["topics"][0]["id"] = raw["curriculum_domains"][0]["topics"][0]["id"]
    result = audit_structural_intelligence(raw)
    assert not result.specification_valid
    assert any("Duplicate topic id" in error for error in result.errors)


def test_model_is_not_automatically_selected_from_small_size():
    raw = deepcopy(load_structural_intelligence())
    raw["learner_and_local_ai"]["model_selection"]["status"] = "selected"
    result = audit_structural_intelligence(raw)
    assert not result.specification_valid
    assert any("must remain unselected" in error for error in result.errors)


def test_202m_total_planned_plan_is_a_target_not_a_claim_of_generated_examples():
    raw = deepcopy(load_structural_intelligence())
    raw["dataset_scale_plan"]["status"] = "generated"
    result = audit_structural_intelligence(raw)
    assert not result.specification_valid
    assert any("reported as a target" in error for error in result.errors)


def test_foundation_cannot_be_sized_from_column_load_alone():
    raw = deepcopy(load_structural_intelligence())
    raw["soil_and_foundation_requirements"]["fail_closed_rules"] = [
        "Choose a footing from column load without soil data."
    ]
    result = audit_structural_intelligence(raw)
    assert not result.specification_valid
    assert any("column-load-only" in error for error in result.errors)


def test_lifespan_requires_condition_evidence_and_uncertainty():
    raw = deepcopy(load_structural_intelligence())
    raw["service_life_contract"]["output_rule"] = "Always give guaranteed years from drawings."
    result = audit_structural_intelligence(raw)
    assert not result.specification_valid
    assert any("guaranteed actual lifespan" in error for error in result.errors)


def test_reinforcement_callout_is_not_universal_grade_proof():
    raw = deepcopy(load_structural_intelligence())
    raw["reinforcement_explanation_contract"]["notation_policy"] = "4Y16 always means the same steel grade."
    result = audit_structural_intelligence(raw)
    assert not result.specification_valid
    assert any("drawing conventions" in error for error in result.errors)


def test_floor_scope_cannot_be_inferred_from_rear_or_front_label_alone():
    raw = deepcopy(load_structural_intelligence())
    raw["building_understanding_contract"]["floor_policy"] = "Rear elevations are assigned to ground floor by default."
    result = audit_structural_intelligence(raw)
    assert not result.specification_valid
    assert any("floor/view scope must not be guessed" in error for error in result.errors)


def test_manual_calculation_report_requires_intermediate_steps_and_sources():
    raw = deepcopy(load_structural_intelligence())
    raw["manual_calculation_output"]["required_for_each_check"] = ["final answer"]
    result = audit_structural_intelligence(raw)
    assert not result.specification_valid
    assert any("reproducible inputs" in error for error in result.errors)
