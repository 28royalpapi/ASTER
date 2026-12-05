from copy import deepcopy

from aster_core.teaching_curriculum import (
    audit_teaching_curriculum,
    load_teaching_curriculum,
    select_next_lesson,
)


def test_structural_teaching_path_has_courses_lessons_and_required_topics():
    raw = load_teaching_curriculum()
    result = audit_teaching_curriculum(raw)
    assert result.specification_valid, result.errors
    assert result.course_count == 21
    assert result.lesson_count == 237
    assert result.code_dependent_lesson_count > 20
    assert result.training_ready is False
    assert len(result.required_lesson_coverage) == 13


def test_student_cannot_skip_prerequisite_lesson():
    raw = load_teaching_curriculum()
    lesson = select_next_lesson(raw, {})
    assert lesson["lesson_id"] == "DR-01-package"
    assert lesson["selection_status"] == "next_unmastered_lesson"


def test_next_lesson_advances_only_when_prior_lesson_is_passed():
    raw = load_teaching_curriculum()
    passed = {f"DR-{i:02d}-" + [
        "package","titleblock","view-type","levels","grids","dimensions",
        "plan-geometry","elevation-link","view-scope","sections-details",
        "stairs-roofs","conflicts"
    ][i-1]: "passed" for i in range(1,13)}
    lesson = select_next_lesson(raw, passed)
    assert lesson["lesson_id"] == "DR-13-architectural-plan-geometry"
    assert lesson["project_code_execution_status"] == "not_a_code_design_lesson"


def test_design_basis_waits_until_all_added_drawing_lessons_are_passed():
    raw = load_teaching_curriculum()
    drawing_ids = [
        f"DR-{i:02d}-" + [
            "package","titleblock","view-type","levels","grids","dimensions",
            "plan-geometry","elevation-link","view-scope","sections-details",
            "stairs-roofs","conflicts","architectural-plan-geometry",
            "dimensions-scale-coordinates","openings-circulation-roofs",
            "plan-elevation-section-coordination","revisions-ambiguity-evidence",
            "structural-ga-interpretation","structural-schedules-and-sections",
            "reinforcement-drawings-and-schedules","architecture-to-structural-scheme",
            "structural-to-architectural-reconstruction",
            "real-bungalow-package","real-multistorey-package",
            "real-structural-set","real-industrial-layout"
        ][i-1] for i in range(1,27)
    ]
    passed = {lesson_id: "passed" for lesson_id in drawing_ids}
    passed["DB-01-jurisdiction"] = "passed"
    lesson = select_next_lesson(raw, passed)
    assert lesson["lesson_id"] == "DB-02-edition"


def test_next_course_requires_previous_course_mastery():
    raw = load_teaching_curriculum()
    mastery = {}
    for course in raw["courses"]:
        if course["course_id"] in {"C00_drawing_intelligence", "C00_design_basis"}:
            mastery.update({lesson_id: "passed" for lesson_id in course["lesson_ids"]})
    lesson = select_next_lesson(raw, mastery)
    assert lesson["lesson_id"] == "LD-01-self-weight"


def test_every_master_topic_has_a_teaching_lesson():
    raw = load_teaching_curriculum()
    result = audit_teaching_curriculum(raw)
    assert result.specification_valid, result.errors
    assert result.lesson_count == 237


def test_curriculum_rejects_unknown_prerequisite():
    raw = deepcopy(load_teaching_curriculum())
    raw["lessons"][0]["prerequisites"] = ["UNKNOWN-LESSON"]
    result = audit_teaching_curriculum(raw)
    assert not result.specification_valid
    assert any("unknown prerequisite" in error for error in result.errors)


def test_curriculum_rejects_prerequisite_cycle():
    raw = deepcopy(load_teaching_curriculum())
    raw["lessons"][0]["prerequisites"] = ["DB-02-edition"]
    result = audit_teaching_curriculum(raw)
    assert not result.specification_valid
    assert any("contains a cycle" in error for error in result.errors)


def test_curriculum_rejects_broken_column_formula_lesson():
    raw = deepcopy(load_teaching_curriculum())
    lesson = next(item for item in raw["lessons"] if item["lesson_id"] == "CL-05-bs-formulas")
    lesson["key_relations"] = ["N = 0.4 fcu Ac + 0.7 Asc fy"]
    result = audit_teaching_curriculum(raw)
    assert not result.specification_valid
    assert any("Equation 38" in error for error in result.errors)
    assert any("Equation 39" in error for error in result.errors)


def test_curriculum_rejects_code_lesson_without_licensed_source_gate():
    raw = deepcopy(load_teaching_curriculum())
    lesson = next(item for item in raw["lessons"] if item["lesson_id"] == "LD-06-bs8110")
    lesson["code_source"]["licensed_source_required"] = False
    result = audit_teaching_curriculum(raw)
    assert not result.specification_valid
    assert any("licensed source evidence" in error for error in result.errors)


def test_curriculum_does_not_claim_model_training_or_engineering_approval():
    raw = deepcopy(load_teaching_curriculum())
    raw["target_training_status"] = "fine_tuned"
    result = audit_teaching_curriculum(raw)
    assert not result.specification_valid
    assert result.training_ready is False
