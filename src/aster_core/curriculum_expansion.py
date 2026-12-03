"""Auditable topic-linked student lesson compiler and 500k corpus gate.

This module compiles authored curriculum metadata into a structured study pack.
It does not invent code clauses, factors, standards text, solver answers or data.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[2]
MASTER_PATH = ROOT / "data/curriculum/aster_structural_engineering_master_v1.json"
TEACHING_PATH = ROOT / "data/curriculum/aster_structural_design_teaching_path_v1.json"
EXPANSION_PATH = ROOT / "data/curriculum/aster_structural_curriculum_expansion_v2.json"
FOUNDATIONAL_BANK_PATH = ROOT / "data/training/aster_foundational_worked_examples_v1.json"
STRUCTURAL_CASES_PATH = ROOT / "data/training/aster_structural_core_teaching_cases_v1.json"
CONVENTIONAL_CURRICULUM_PATH = ROOT / "data/curriculum/aster_master_conventional_building_curriculum.json"

@dataclass(frozen=True)
class CurriculumExpansionAudit:
    topic_count: int
    lesson_count: int
    domain_count: int
    code_dependent_lesson_count: int
    dataset_target: int
    per_topic_quota_total: int
    generated_example_count: int
    example_blueprint_count: int
    specification_valid: bool
    training_ready: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _read(path: str | Path) -> dict[str, Any]:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read curriculum file {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Expected an object in curriculum file {path}")
    return value


def load_curriculum_sources(*, master_path: str | Path = MASTER_PATH,
                            teaching_path: str | Path = TEACHING_PATH,
                            expansion_path: str | Path = EXPANSION_PATH) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    return _read(master_path), _read(teaching_path), _read(expansion_path)


def audit_curriculum_expansion(master: Mapping[str, Any], teaching: Mapping[str, Any],
                               expansion: Mapping[str, Any], *,
                               foundational_bank: Mapping[str, Any] | None = None,
                               structural_cases: Mapping[str, Any] | None = None,
                               conventional_curriculum: Mapping[str, Any] | None = None) -> CurriculumExpansionAudit:
    errors: list[str] = []
    warnings: list[str] = []
    master_topics = [topic for domain in master.get("curriculum_domains", [])
                     for topic in domain.get("topics", [])]
    topic_ids = [str(x.get("id", "")) for x in master_topics]
    lessons = teaching.get("lessons", [])
    lesson_ids = [str(x.get("lesson_id", "")) for x in lessons]
    expansion_topics = expansion.get("topics", [])
    expansion_ids = [str(x.get("topic_id", "")) for x in expansion_topics]
    if len(topic_ids) != len(set(topic_ids)):
        errors.append("Master curriculum topic IDs are not unique")
    if len(lesson_ids) != len(set(lesson_ids)):
        errors.append("Teaching-path lesson IDs are not unique")
    if len(expansion_ids) != len(set(expansion_ids)):
        errors.append("Expansion topic IDs are not unique")
    if set(topic_ids) != set(expansion_ids):
        errors.append("Expansion specification must cover every master topic exactly once")
    if master.get("topic_count") != len(topic_ids):
        errors.append("Master topic_count does not match the actual domain topic records")
    if teaching.get("lesson_count") != len(lessons):
        errors.append("Teaching-path lesson_count does not match lesson records")
    if teaching.get("courses_count") != len(teaching.get("courses", [])):
        errors.append("Teaching-path courses_count does not match course records")

    lesson_topics: dict[str, list[str]] = {}
    for lesson in lessons:
        for topic_id in lesson.get("linked_master_topic_ids", []):
            lesson_topics.setdefault(str(topic_id), []).append(str(lesson.get("lesson_id")))
    for topic_id in topic_ids:
        if not lesson_topics.get(topic_id):
            errors.append(f"Master topic {topic_id} has no linked student lesson")

    target = int(expansion.get("dataset_target", 0))
    quota_sum = sum(int(x.get("example_record_target", 0)) for x in expansion_topics)
    if target < 500000:
        errors.append("Dataset target must be at least 500,000 unique records")
    if expansion.get("topic_example_quotas_sum") != quota_sum or quota_sum != target:
        errors.append("Per-topic example quotas must sum exactly to the dataset target")
    domain_alloc = expansion.get("domain_allocation", [])
    domain_totals = Counter()
    for row in domain_alloc:
        domain_totals[str(row.get("domain"))] += int(row.get("target_records", 0))
    if sum(domain_totals.values()) != target:
        errors.append("Domain dataset allocation must sum exactly to the dataset target")
    if set(domain_totals) != {str(x.get("id")) for x in master.get("curriculum_domains", [])}:
        errors.append("Every master curriculum domain must have a dataset allocation")
    if any(int(x.get("example_record_target", 0)) <= 0 for x in expansion_topics):
        errors.append("Every curriculum topic must receive a positive example target")
    for row in expansion_topics:
        if len(row.get("required_case_families", [])) < 8:
            errors.append(f"Topic {row.get('topic_id')} needs at least eight distinct case families")
        if not row.get("oracle_requirements"):
            errors.append(f"Topic {row.get('topic_id')} requires an explicit oracle strategy")

    code_lessons = [x for x in lessons if x.get("standards_scope") == "code_dependent"]
    for lesson in code_lessons:
        source = lesson.get("code_source", {})
        if not source.get("standard_family") or not source.get("edition"):
            errors.append(f"Code-dependent lesson {lesson.get('lesson_id')} lacks source family/edition metadata")
        if source.get("licensed_source_required") is not True or source.get("status") not in {
            "project_specific_source_pending",
            "legacy_training_only_secondary_text_reference_pending_licensed_copy",
        }:
            errors.append(f"Code-dependent lesson {lesson.get('lesson_id')} must remain source-gated")
        if str(source.get("standard_family", "")).startswith("BS_EN_199") and source.get("national_annex_required") is not True:
            errors.append(f"Eurocode lesson {lesson.get('lesson_id')} must require applicable National Annex resolution")

    actual_count = 0
    if foundational_bank is not None:
        actual_count += len(foundational_bank.get("cases", []))
    if structural_cases is not None:
        actual_count += len(structural_cases.get("cases", []))
    if expansion.get("generated_example_count") != actual_count:
        errors.append("Expansion generated_example_count does not match the loaded example banks")
    blueprint_count = sum(
        len(module.get("example_blueprints", []))
        for module in (conventional_curriculum or {}).get("modules", [])
    )
    warnings.append("Example blueprints are plans, not worked examples or accepted training records.")
    warnings.append("Generated examples are not accepted for training until independently checked and, where safety-critical, qualified-engineer reviewed.")
    warnings.append("The model has not been fine-tuned by this curriculum audit.")
    if actual_count < target:
        warnings.append(f"Only {actual_count} actual example/case records are present in the audited banks against a {target:,} record target.")
    training_ready = False
    return CurriculumExpansionAudit(
        topic_count=len(topic_ids), lesson_count=len(lessons),
        domain_count=len(master.get("curriculum_domains", [])),
        code_dependent_lesson_count=len(code_lessons), dataset_target=target,
        per_topic_quota_total=quota_sum, generated_example_count=actual_count,
        example_blueprint_count=blueprint_count, specification_valid=not errors,
        training_ready=training_ready, errors=tuple(errors), warnings=tuple(warnings)
    )


def _topic_index(master: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(topic["id"]): {**topic, "domain_id": domain["id"], "domain_title": domain["title"]}
            for domain in master.get("curriculum_domains", []) for topic in domain.get("topics", [])}


def build_student_lesson(*, lesson_id: str, master: Mapping[str, Any],
                         teaching: Mapping[str, Any], expansion: Mapping[str, Any]) -> dict[str, Any]:
    lessons = {str(x.get("lesson_id")): x for x in teaching.get("lessons", [])}
    lesson = lessons.get(lesson_id)
    if lesson is None:
        raise ValueError(f"Unknown ASTER lesson ID: {lesson_id}")
    topics = _topic_index(master)
    topic_specs = {str(x.get("topic_id")): x for x in expansion.get("topics", [])}
    linked = []
    for topic_id in lesson.get("linked_master_topic_ids", []):
        if topic_id not in topics:
            raise ValueError(f"Lesson {lesson_id} links unknown master topic {topic_id}")
        topic = topics[topic_id]
        spec = topic_specs.get(topic_id, {})
        linked.append({
            "topic_id": topic_id,
            "domain_id": topic["domain_id"],
            "domain": topic["domain_title"],
            "title": topic.get("title"),
            "competency": topic.get("competency"),
            "engineering_reason": topic.get("engineering_reason"),
            "required_inputs": topic.get("required_inputs"),
            "expected_outputs": topic.get("explainable_outputs"),
            "failure_modes": topic.get("critical_failure_modes", []),
            "example_record_target": spec.get("example_record_target"),
            "required_case_families": spec.get("required_case_families", []),
            "oracle_requirements": spec.get("oracle_requirements"),
        })
    code_source = dict(lesson.get("code_source", {}))
    code_dependent = lesson.get("standards_scope") == "code_dependent"
    if code_dependent:
        code_gate = {
            "status": "blocked_pending_exact_source_and_project_adoption",
            "standard_family": code_source.get("standard_family"),
            "edition": code_source.get("edition"),
            "licensed_source_required": True,
            "national_annex_required": code_source.get("national_annex_required", False),
            "allowed_teaching": "Explain concepts, terminology and method scope without asserting unsourced clauses/factors/limits.",
            "blocked_claims": ["current-code-compliant", "clause-specific factor/value", "project design approval"],
        }
    else:
        code_gate = {
            "status": "mechanics_or_document_scope",
            "allowed_teaching": "Teach the stated mechanics/document competency; any later code-dependent project check requires separate source binding.",
            "blocked_claims": ["project approval without evidence and qualified review"],
        }
    sequence = [
        "Read the competency and explain the engineering purpose in plain language.",
        "List each required input, its unit, source, revision and confidence; identify missing information.",
        "Sketch the geometry, load path, material system or document relationship before calculations.",
        "State assumptions and boundary conditions; identify which are supplied and which require confirmation.",
        "Work through the method with visible intermediate steps and dimensional checks.",
        "Compare the result with an independent check or evidence source.",
        "Run the specified negative cases and explain when the correct answer is to stop or abstain.",
        "Summarise limitations, review requirements and the exact evidence needed to proceed."
    ]
    return {
        "schema": "aster.student-lesson.v1",
        "lesson": {
            "lesson_id": lesson_id, "course_id": lesson.get("course_id"),
            "title": lesson.get("title"), "competency": lesson.get("competency"),
            "teaching_content": lesson.get("teaching_content", ""),
            "learning_outcomes": lesson.get("learning_outcomes", []),
            "prerequisites": lesson.get("prerequisites", []),
            "status": lesson.get("status"),
            "mastery_gate": lesson.get("mastery_gate", {}),
        },
        "topics": linked,
        "teaching_sequence": sequence,
        "code_gate": code_gate,
        "worked_example_contract": {
            "status": "topic_example_specification_only",
            "no_example_generated_by_lesson_compiler": True,
            "required_case_families": sorted({family for x in linked for family in x["required_case_families"]}),
            "oracle_requirements": sorted({x["oracle_requirements"] for x in linked if x.get("oracle_requirements")}),
            "minimum_independent_checks": 3,
            "minimum_negative_variants": 2,
            "require_source_and_units": True,
        },
        "student_tutor_instruction": (
            "Teach this lesson from the supplied authored content and topic evidence. Explain every technical term, "
            "symbol and unit. Do not invent code clauses, factors, material limits or test results. Ask the learner to "
            "predict the next step, then reveal and explain the worked method. Use a fresh practice case only when its "
            "expected answer has an independent oracle. Correct misconceptions by explaining the physical reason. "
            "When evidence or a code source is missing, teach the limitation and abstain from a design/compliance claim."
        ),
        "training_status": "instructional_material_not_finetuning_data",
        "engineering_approval": "not_provided",
    }


def write_student_lesson(package: Mapping[str, Any], output_path: str | Path) -> Path:
    destination = Path(output_path).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(package, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return destination
