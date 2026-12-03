"""Audit and teach ASTER's ordered structural-engineering curriculum.

This module handles lesson sequencing and curriculum integrity only. It does not
validate engineering equations, authorise code calculations, train a model or
grant competence for construction design.
"""
from __future__ import annotations

import json
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence


DEFAULT_TEACHING_CURRICULUM_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "curriculum"
    / "aster_structural_design_teaching_path_v1.json"
)
DEFAULT_MASTER_CURRICULUM_PATH = DEFAULT_TEACHING_CURRICULUM_PATH.with_name(
    "aster_structural_engineering_master_v1.json"
)
REQUIRED_LESSONS = {
    "LD-06-bs8110",
    "LD-07-eurocode",
    "AN-06-three-moment",
    "SL-01-families",
    "SL-05-flat",
    "BM-03-patterns",
    "CL-05-bs-formulas",
    "CL-07-second-order",
    "CL-08-main-bars",
    "CL-09-links",
    "HR-06-drift",
    "DT-05-calculation-book",
    "DT-06-structural-4d",
}


@dataclass(frozen=True)
class TeachingCurriculumAudit:
    curriculum_id: str
    course_count: int
    lesson_count: int
    master_topic_count: int
    mapped_master_topic_count: int
    code_dependent_lesson_count: int
    prerequisite_count: int
    required_lesson_coverage: tuple[str, ...]
    specification_valid: bool
    training_ready: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_teaching_curriculum(
    path: str | Path = DEFAULT_TEACHING_CURRICULUM_PATH,
) -> dict[str, Any]:
    source = Path(path)
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot load ASTER teaching curriculum: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("Teaching curriculum root must be a JSON object")
    return raw


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _lesson_graph(lessons: Sequence[Mapping[str, Any]]) -> dict[str, list[str]]:
    """Return prerequisite-to-dependent edges for topological validation."""
    graph = {str(item["lesson_id"]): [] for item in lessons}
    return graph


def _has_cycle(graph: Mapping[str, list[str]]) -> bool:
    indegree = {node: 0 for node in graph}
    for children in graph.values():
        for child in children:
            indegree[child] += 1
    ready = deque(node for node, count in indegree.items() if count == 0)
    visited = 0
    while ready:
        node = ready.popleft()
        visited += 1
        for child in graph[node]:
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
    return visited != len(graph)


def _master_topic_ids(path: str | Path = DEFAULT_MASTER_CURRICULUM_PATH) -> tuple[str, set[str], int]:
    try:
        master = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot load parent structural master curriculum: {exc}") from exc
    if not isinstance(master, Mapping):
        raise ValueError("Parent structural master curriculum root must be an object")
    domains = master.get("curriculum_domains", [])
    if not isinstance(domains, list):
        raise ValueError("Parent structural master curriculum domains must be an array")
    ids = {
        str(topic.get("id"))
        for domain in domains if isinstance(domain, Mapping)
        for topic in domain.get("topics", []) if isinstance(topic, Mapping)
        if _text(topic.get("id"))
    }
    declared = master.get("topic_count", 0)
    if declared != len(ids):
        raise ValueError(f"Parent curriculum topic_count mismatch: declared {declared}, found {len(ids)}")
    return str(master.get("curriculum_id", "")), ids, int(declared)


def audit_teaching_curriculum(
    raw: Mapping[str, Any],
    master_topic_ids: set[str] | None = None,
) -> TeachingCurriculumAudit:
    errors: list[str] = []
    warnings: list[str] = []
    curriculum_id = str(raw.get("curriculum_id", "")).strip()
    if not curriculum_id:
        errors.append("curriculum_id is required")
    if raw.get("schema_version") != "1.0.0":
        errors.append("schema_version must be 1.0.0")
    if raw.get("status") != (
        "instructional_curriculum_authored_pending_engineer_review_training_not_started"
    ):
        errors.append("Curriculum status must not imply qualified approval or completed training")
    if raw.get("target_training_status") != "not_generated_not_training_ready":
        errors.append("Teaching curriculum must not claim an accepted training corpus")

    rules = raw.get("non_negotiable_rules")
    if not isinstance(rules, list) or len(rules) < 6:
        errors.append("At least six non-negotiable engineering teaching rules are required")
    else:
        text_rules = " ".join(str(item).lower() for item in rules)
        for phrase in ("never mix", "deterministic", "not_assessable", "construction approval"):
            if phrase not in text_rules:
                errors.append(f"Teaching rules are missing safeguard: {phrase}")

    courses = raw.get("courses")
    lessons = raw.get("lessons")
    if not isinstance(courses, list) or not courses:
        errors.append("courses must be a non-empty array")
        courses = []
    if not isinstance(lessons, list) or not lessons:
        errors.append("lessons must be a non-empty array")
        lessons = []

    course_by_id: dict[str, Mapping[str, Any]] = {}
    for index, course in enumerate(courses):
        if not isinstance(course, Mapping):
            errors.append(f"course[{index}] must be an object")
            continue
        cid = str(course.get("course_id", "")).strip()
        if not cid:
            errors.append(f"course[{index}] requires course_id")
            continue
        if cid in course_by_id:
            errors.append(f"Duplicate course_id: {cid}")
            continue
        course_by_id[cid] = course
        if course.get("sequence") != index + 1:
            errors.append(f"Course {cid} sequence must be contiguous and ordered")
        if not _text(course.get("title")) or not _text(course.get("purpose")):
            errors.append(f"Course {cid} requires title and purpose")
        if not isinstance(course.get("lesson_ids"), list) or not course.get("lesson_ids"):
            errors.append(f"Course {cid} requires lesson_ids")
        elif len(set(course["lesson_ids"])) != len(course["lesson_ids"]):
            errors.append(f"Course {cid} contains duplicate lesson IDs")
        if not isinstance(course.get("prerequisites", []), list):
            errors.append(f"Course {cid} prerequisites must be an array")

    lessons_by_id: dict[str, Mapping[str, Any]] = {}
    for index, lesson in enumerate(lessons):
        if not isinstance(lesson, Mapping):
            errors.append(f"lesson[{index}] must be an object")
            continue
        lid = str(lesson.get("lesson_id", "")).strip()
        if not lid:
            errors.append(f"lesson[{index}] requires lesson_id")
            continue
        if lid in lessons_by_id:
            errors.append(f"Duplicate lesson_id: {lid}")
            continue
        lessons_by_id[lid] = lesson

    expected_course_lessons: dict[str, list[str]] = {cid: [] for cid in course_by_id}
    prerequisite_count = 0
    code_count = 0
    master_topic_count = 0
    mapped_master_topic_count = 0
    for index, lesson in enumerate(lessons):
        lid = str(lesson.get("lesson_id", f"lesson[{index}]"))
        cid = str(lesson.get("course_id", "")).strip()
        if cid not in course_by_id:
            errors.append(f"Lesson {lid} references unknown course {cid!r}")
        else:
            expected_course_lessons[cid].append(lid)
        if lesson.get("lesson_number") != len(expected_course_lessons.get(cid, [])):
            errors.append(f"Lesson {lid} lesson_number is not contiguous within its course")
        for field in ("title", "competency", "teaching_content", "status"):
            if not _text(lesson.get(field)):
                errors.append(f"Lesson {lid} requires {field}")
        if lesson.get("status") != "authored_instructional_content_pending_qualified_engineer_review":
            errors.append(f"Lesson {lid} must remain provisional pending qualified engineer review")
        for field in ("learning_outcomes", "common_failure_modes"):
            value = lesson.get(field)
            if not isinstance(value, list) or len(value) < 2:
                errors.append(f"Lesson {lid} requires at least two {field}")
        mastery_gate = lesson.get("mastery_gate")
        if not isinstance(mastery_gate, Mapping) or not isinstance(
            mastery_gate.get("required_assessment"), list
        ) or len(mastery_gate.get("required_assessment", [])) < 3:
            errors.append(f"Lesson {lid} requires a mastery_gate with multiple assessments")
        if not isinstance(mastery_gate, Mapping) or mastery_gate.get("no_code_claim_without_source") is not True:
            errors.append(f"Lesson {lid} must block code claims without source evidence")
        if not isinstance(lesson.get("linked_master_topic_ids"), list):
            errors.append(f"Lesson {lid} linked_master_topic_ids must be an array")
        prerequisites = lesson.get("prerequisites", [])
        if not isinstance(prerequisites, list):
            errors.append(f"Lesson {lid} prerequisites must be an array")
            prerequisites = []
        prerequisite_count += len(prerequisites)
        if len(set(prerequisites)) != len(prerequisites):
            errors.append(f"Lesson {lid} contains duplicate prerequisites")
        for prerequisite in prerequisites:
            if prerequisite not in lessons_by_id and prerequisite not in {
                str(item.get("lesson_id", "")) for item in lessons
            }:
                errors.append(f"Lesson {lid} references unknown prerequisite {prerequisite!r}")
        if lesson.get("standards_scope") not in {
            "mechanics_independent", "code_dependent"
        }:
            errors.append(f"Lesson {lid} has unknown standards_scope")
        code_source = lesson.get("code_source")
        if not isinstance(code_source, Mapping):
            errors.append(f"Lesson {lid} requires code_source metadata")
        elif lesson.get("standards_scope") == "code_dependent":
            code_count += 1
            if not _text(code_source.get("standard_family")) or not _text(code_source.get("edition")):
                errors.append(f"Code-dependent lesson {lid} must identify its standard family and edition scope")
            if code_source.get("licensed_source_required") is not True:
                errors.append(f"Code-dependent lesson {lid} must require licensed source evidence")
            if code_source.get("status") not in {
                "project_specific_source_pending",
                "legacy_training_only_secondary_text_reference_pending_licensed_copy",
            }:
                errors.append(f"Code-dependent lesson {lid} has an invalid source status")
            if str(code_source.get("standard_family", "")).startswith("BS_EN_199") and code_source.get("national_annex_required") is not True:
                errors.append(f"Eurocode lesson {lid} must require its applicable National Annex")
        elif code_source.get("required") is not False:
            errors.append(f"Mechanics-only lesson {lid} must not imply an unresolved code dependency")

    for cid, course in course_by_id.items():
        declared = course.get("lesson_ids", [])
        actual = expected_course_lessons[cid]
        if declared != actual:
            errors.append(f"Course {cid} lesson_ids do not exactly match ordered lesson records")
        if course.get("lesson_count") != len(actual):
            errors.append(f"Course {cid} lesson_count mismatch")
        for prerequisite_course in course.get("prerequisites", []):
            if prerequisite_course not in course_by_id:
                errors.append(f"Course {cid} references unknown prerequisite course {prerequisite_course!r}")
        if not isinstance(course.get("completion_rule"), str) or not course.get("completion_rule"):
            errors.append(f"Course {cid} requires a completion_rule")
        for prerequisite_course in course.get("prerequisites", []):
            if prerequisite_course in course_by_id:
                if course_by_id[prerequisite_course].get("sequence", 0) >= course.get("sequence", 0):
                    errors.append(f"Course {cid} prerequisite must appear earlier in the sequence")
        if course.get("prerequisites"):
            prior = course_by_id.get(course.get("prerequisites")[0])
            first_lesson = lessons_by_id.get(declared[0]) if declared else None
            if prior and first_lesson:
                prior_lessons = prior.get("lesson_ids", [])
                if prior_lessons and prior_lessons[-1] not in first_lesson.get("prerequisites", []):
                    errors.append(f"Course {cid} first lesson must depend on the prior course's last lesson")

    if raw.get("courses_count") != len(courses):
        errors.append("courses_count mismatch")
    if raw.get("lesson_count") != len(lessons):
        errors.append("lesson_count mismatch")
    if len(courses) < 10:
        errors.append("Structural teaching path must include at least ten ordered courses")
    if len(lessons) < 80:
        errors.append("Structural teaching path must include at least 80 detailed lessons")

    present_required = tuple(sorted(REQUIRED_LESSONS.intersection(lessons_by_id)))
    missing_required = REQUIRED_LESSONS - set(lessons_by_id)
    if missing_required:
        errors.append("Missing required engineering lessons: " + ", ".join(sorted(missing_required)))

    formula_lesson = lessons_by_id.get("CL-05-bs-formulas")
    if formula_lesson:
        equations = formula_lesson.get("key_relations", [])
        equation_text = " ".join(str(item) for item in equations)
        if "0.4 fcu Ac + 0.8 Asc fy" not in equation_text:
            errors.append("Legacy BS 8110 Equation 38 coefficient/formula is missing or incorrect")
        if "0.35 fcu Ac + 0.7 Asc fy" not in equation_text:
            errors.append("Legacy BS 8110 Equation 39 coefficient/formula is missing or incorrect")
        if "mixed" not in str(formula_lesson.get("teaching_content", "")).lower():
            errors.append("Column lesson must teach that the 0.4/0.7 mixed coefficients are invalid")

    graph = _lesson_graph(list(lessons_by_id.values()))
    for lesson in lessons_by_id.values():
        lid = str(lesson["lesson_id"])
        for prerequisite in lesson.get("prerequisites", []):
            if prerequisite in graph:
                graph[prerequisite].append(lid)
    if _has_cycle(graph):
        errors.append("Lesson prerequisite graph contains a cycle")

    training_ready = False
    if raw.get("status") != "instructional_curriculum_authored_pending_engineer_review_training_not_started":
        warnings.append("Curriculum status is not the expected provisional teaching state")
    warnings.append("Lesson text is authored instructional content and has not been approved by qualified structural engineers.")
    warnings.append("Code-dependent exercises remain provisional until licensed editions, exact National Annexes and authority adoption are verified.")
    warnings.append("This audit validates curriculum structure and sequencing only; it does not validate calculations or confer engineering competence.")
    warnings.append("The worked-example bank is synthetic teaching material, not an accepted fine-tuning corpus.")

    return TeachingCurriculumAudit(
        curriculum_id=curriculum_id,
        course_count=len(courses),
        lesson_count=len(lessons),
        master_topic_count=master_topic_count,
        mapped_master_topic_count=mapped_master_topic_count,
        code_dependent_lesson_count=code_count,
        prerequisite_count=prerequisite_count,
        required_lesson_coverage=present_required,
        specification_valid=not errors,
        training_ready=training_ready,
        errors=tuple(errors),
        warnings=tuple(warnings),
    )


def select_next_lesson(
    raw: Mapping[str, Any],
    mastery: Mapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Select the earliest unmastered lesson whose prerequisites have passed.

    Mastery values may be the string "passed" or an object with status="passed".
    A code-dependent lesson can be studied, but its metadata continues to block
    project code execution until its licensed source and jurisdiction binding
    are resolved.
    """
    state = mastery or {}
    lessons = raw.get("lessons", [])
    for lesson in lessons:
        if not isinstance(lesson, Mapping):
            continue
        lid = str(lesson.get("lesson_id", ""))
        current = state.get(lid)
        current_status = current if isinstance(current, str) else (
            current.get("status") if isinstance(current, Mapping) else None
        )
        if current_status == "passed":
            continue
        prerequisites = lesson.get("prerequisites", [])
        unmet = []
        for prerequisite in prerequisites:
            value = state.get(prerequisite)
            status = value if isinstance(value, str) else (
                value.get("status") if isinstance(value, Mapping) else None
            )
            if status != "passed":
                unmet.append(prerequisite)
        if unmet:
            continue
        result = dict(lesson)
        if lesson.get("standards_scope") == "code_dependent":
            result["project_code_execution_status"] = "blocked_until_licensed_edition_and_national_parameters_are_verified"
        else:
            result["project_code_execution_status"] = "not_a_code_design_lesson"
        result["selection_status"] = "next_unmastered_lesson"
        return result
    return None
