import json
from pathlib import Path
import pytest

from aster_core.curriculum_expansion import (
    MASTER_PATH, TEACHING_PATH, EXPANSION_PATH,
    audit_curriculum_expansion, build_student_lesson,
    load_curriculum_sources,
)

ROOT=Path(__file__).resolve().parents[1]


def sources():
    return load_curriculum_sources()


def test_expansion_covers_every_master_topic_and_allocates_10k_each():
    master, teaching, expansion=sources()
    audit=audit_curriculum_expansion(
        master,teaching,expansion,
        foundational_bank=json.loads((ROOT/"data/training/aster_foundational_worked_examples_v1.json").read_text()),
        structural_cases=json.loads((ROOT/"data/training/aster_structural_core_teaching_cases_v1.json").read_text()),
        conventional_curriculum=json.loads((ROOT/"data/curriculum/aster_master_conventional_building_curriculum.json").read_text()))
    assert audit.specification_valid, audit.errors
    assert audit.topic_count==187
    assert audit.lesson_count==198
    assert audit.dataset_target==1_870_000
    assert audit.per_topic_quota_total==1_870_000
    assert audit.generated_example_count==59
    assert audit.domain_count==16
    assert audit.example_blueprint_count==145
    assert audit.training_ready is False


def test_student_lesson_compiler_links_dome_topic_and_case_families():
    master,teaching,expansion=sources()
    lesson=next(x["lesson_id"] for x in teaching["lessons"]
                if "dome-shell-membrane-bending-analysis" in x["linked_master_topic_ids"])
    package=build_student_lesson(lesson_id=lesson,master=master,teaching=teaching,expansion=expansion)
    assert package["topics"][0]["title"]=="Dome shell membrane forces, bending and stability"
    assert len(package["worked_example_contract"]["required_case_families"])>=8
    assert package["training_status"]=="instructional_material_not_finetuning_data"


def test_code_dependent_water_ratio_lesson_is_source_gated():
    master,teaching,expansion=sources()
    lesson=next(x["lesson_id"] for x in teaching["lessons"]
                if "effective-water-cementitious-ratio" in x["linked_master_topic_ids"])
    package=build_student_lesson(lesson_id=lesson,master=master,teaching=teaching,expansion=expansion)
    assert package["code_gate"]["status"]=="blocked_pending_exact_source_and_project_adoption"
    assert package["code_gate"]["licensed_source_required"] is True
    assert "project design approval" in package["code_gate"]["blocked_claims"]


def test_invalid_topic_lesson_id_is_rejected():
    master,teaching,expansion=sources()
    with pytest.raises(ValueError,match="Unknown ASTER lesson ID"):
        build_student_lesson(lesson_id="not-a-real-lesson",master=master,teaching=teaching,expansion=expansion)
