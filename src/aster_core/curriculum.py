"""Machine-readable curriculum specification audit for ASTER's local model."""
from __future__ import annotations

import json
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping


DEFAULT_CURRICULUM_PATH = (
    Path(__file__).resolve().parents[2]
    / "data" / "curriculum" / "engineering_operator_curriculum.json"
)


@dataclass(frozen=True)
class CurriculumAudit:
    curriculum_id: str
    module_count: int
    lesson_count: int
    specification_valid: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_curriculum_registry(
    path: str | Path = DEFAULT_CURRICULUM_PATH,
) -> dict[str, Any]:
    source = Path(path)
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot load ASTER engineering curriculum: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("Curriculum root must be a JSON object")
    return raw


def audit_curriculum(raw: Mapping[str, Any]) -> CurriculumAudit:
    """Check curriculum completeness and prerequisite graph consistency.

    Passing this audit validates the curriculum *specification only*. It does
    not mean examples have been generated, independently checked, or used to
    fine-tune a model.
    """
    errors: list[str] = []
    warnings: list[str] = []
    curriculum_id = str(raw.get("curriculum_id", "")).strip()
    if not curriculum_id:
        errors.append("curriculum_id is required")
    if raw.get("schema_version") != "1.0.0":
        errors.append("schema_version must be 1.0.0")

    contract = raw.get("model_contract")
    if not isinstance(contract, dict):
        errors.append("model_contract must be an object")
        contract = {}
    if contract.get("execution_authority") != "deterministic_tools_only":
        errors.append("The model must not be the authority for engineering calculations")
    if contract.get("offline_required") is not True:
        errors.append("The curriculum must require offline-capable local inference")
    if contract.get("construction_approval_allowed") is not False:
        errors.append("The model must never grant construction approval")

    gates = raw.get("dataset_quality_gates")
    if not isinstance(gates, dict):
        errors.append("dataset_quality_gates must be an object")
        gates = {}
    required_true = (
        "native_tool_execution_evidence",
        "independent_reference_oracle",
        "negative_and_refusal_cases",
        "held_out_project_split",
        "source_and_unit_traceability",
        "no_critical_engineering_errors",
    )
    for key in required_true:
        if gates.get(key) is not True:
            errors.append(f"Dataset quality gate must be true: {key}")
    if gates.get("minimum_held_out_projects", 0) < 1:
        errors.append("At least one held-out project is required")

    modules = raw.get("modules")
    if not isinstance(modules, list) or not modules:
        errors.append("modules must be a non-empty list")
        modules = []

    module_ids: list[str] = []
    modules_by_id: dict[str, Mapping[str, Any]] = {}
    lesson_ids: set[str] = set()
    lesson_count = 0
    for module in modules:
        if not isinstance(module, dict):
            errors.append("Each curriculum module must be an object")
            continue
        module_id = str(module.get("id", "")).strip()
        if not module_id:
            errors.append("Each module requires a stable id")
            continue
        if module_id in modules_by_id:
            errors.append(f"Duplicate module id: {module_id}")
            continue
        module_ids.append(module_id)
        modules_by_id[module_id] = module
        if not str(module.get("domain", "")).strip():
            errors.append(f"Module {module_id} requires a domain")
        prerequisites = module.get("prerequisites", [])
        if not isinstance(prerequisites, list) or not all(
            isinstance(item, str) for item in prerequisites
        ):
            errors.append(f"Module {module_id} prerequisites must be a string list")
        lessons = module.get("lessons")
        if not isinstance(lessons, list) or not lessons:
            errors.append(f"Module {module_id} requires at least one lesson")
            continue
        for lesson in lessons:
            if not isinstance(lesson, dict):
                errors.append(f"Module {module_id} contains a non-object lesson")
                continue
            lesson_id = str(lesson.get("id", "")).strip()
            if not lesson_id:
                errors.append(f"Module {module_id} contains a lesson without an id")
                continue
            if lesson_id in lesson_ids:
                errors.append(f"Duplicate lesson id: {lesson_id}")
            lesson_ids.add(lesson_id)
            lesson_count += 1
            for field in ("objective", "required_tools", "success_criteria",
                          "reference_oracle", "negative_cases"):
                value = lesson.get(field)
                if not value or (isinstance(value, list) and not value):
                    errors.append(f"Lesson {lesson_id} requires {field}")
            if lesson.get("pass_threshold", 0) < 0.95:
                errors.append(f"Lesson {lesson_id} pass_threshold must be at least 0.95")
            if lesson.get("critical_error_tolerance") != 0:
                errors.append(f"Lesson {lesson_id} must tolerate zero critical errors")
            if lesson.get("held_out_project_required") is not True:
                errors.append(f"Lesson {lesson_id} must be evaluated on held-out project data")

    for module_id, module in modules_by_id.items():
        prerequisites = module.get("prerequisites", [])
        if isinstance(prerequisites, list):
            for prerequisite in prerequisites:
                if prerequisite not in modules_by_id:
                    errors.append(
                        f"Module {module_id} references unknown prerequisite {prerequisite}"
                    )
                if prerequisite == module_id:
                    errors.append(f"Module {module_id} cannot depend on itself")

    # Detect prerequisite cycles with Kahn's algorithm.
    indegree = {module_id: 0 for module_id in modules_by_id}
    children: dict[str, list[str]] = {module_id: [] for module_id in modules_by_id}
    for module_id, module in modules_by_id.items():
        prerequisites = module.get("prerequisites", [])
        if not isinstance(prerequisites, list):
            continue
        for prerequisite in prerequisites:
            if prerequisite in modules_by_id and prerequisite != module_id:
                indegree[module_id] += 1
                children[prerequisite].append(module_id)
    ready = deque(key for key, degree in indegree.items() if degree == 0)
    visited = 0
    while ready:
        current = ready.popleft()
        visited += 1
        for child in children[current]:
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
    if visited != len(modules_by_id):
        errors.append("Curriculum prerequisite graph contains a cycle")

    if not raw.get("evaluation_policy"):
        warnings.append("Evaluation policy is not yet populated.")
    if raw.get("training_data_status") != "not_generated":
        warnings.append(
            "training_data_status should remain not_generated until the examples are built and audited."
        )

    return CurriculumAudit(
        curriculum_id=curriculum_id,
        module_count=len(modules_by_id),
        lesson_count=lesson_count,
        specification_valid=not errors,
        errors=tuple(errors),
        warnings=tuple(warnings),
    )
