"""Machine-readable audit for ASTER's master conventional-building curriculum."""
from __future__ import annotations

import json
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping


DEFAULT_CURRICULUM_PATH = (
    Path(__file__).resolve().parents[2]
    / "data" / "curriculum" / "aster_master_conventional_building_curriculum.json"
)


@dataclass(frozen=True)
class CurriculumAudit:
    curriculum_id: str
    school_count: int
    module_count: int
    lesson_count: int
    example_family_count: int
    example_blueprint_count: int
    eurocode_family_count: int
    legacy_bs_family_count: int
    supporting_standard_count: int
    practical_task_count: int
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
        raise ValueError(f"Cannot load ASTER master curriculum: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("Curriculum root must be a JSON object")
    return raw


def _nonempty_string_list(value: Any, minimum: int = 1) -> bool:
    return (
        isinstance(value, list)
        and len(value) >= minimum
        and all(isinstance(item, str) and item.strip() for item in value)
    )


def audit_curriculum(raw: Mapping[str, Any]) -> CurriculumAudit:
    """Validate master-curriculum coverage and dependency integrity.

    A passing audit validates the specification, not generated data, model
    competence, engineering correctness or fine-tuning readiness.
    """
    errors: list[str] = []
    warnings: list[str] = []
    curriculum_id = str(raw.get("curriculum_id", "")).strip()
    if not curriculum_id:
        errors.append("curriculum_id is required")
    if raw.get("schema_version") != "2.0.0":
        errors.append("schema_version must be 2.0.0")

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
    if not _nonempty_string_list(contract.get("dual_capability_required"), 2):
        errors.append("Both engineering reasoning and native-tool execution capabilities are required")
    chat = contract.get("contextual_chat")
    if not isinstance(chat, dict) or chat.get("required") is not True:
        errors.append("A contextual project assistant must be specified")
    elif chat.get("must_not_be_an_isolated_generic_chatbot") is not True:
        errors.append("Contextual chat must not be an isolated generic chatbot; it must remain bound to the project workspace")

    for key in ("project_intake_contract", "design_basis_dialogue",
                "editable_assumptions", "existing_structural_assessment"):
        if not isinstance(raw.get(key), dict):
            errors.append(f"{key} must be a populated object")

    intake = raw.get("project_intake_contract", {})
    if not _nonempty_string_list(intake.get("mandatory_behaviour"), 6):
        errors.append("Project intake must specify full-package processing and evidence behaviour")
    accepted = intake.get("accepted_input_families", [])
    accepted_types = {item.get("type") for item in accepted if isinstance(item, dict)}
    if not {"PDF", "DOCX", "image"}.issubset(accepted_types):
        errors.append("PDF, DOCX and image intake must all be specified")

    design = raw.get("design_basis_dialogue", {})
    mandatory_fields = design.get("mandatory_fields", [])
    for expected in ("Project jurisdiction and authority", "Structural code family",
                     "Exact code part and edition", "Applicable National Annex and NDPs"):
        if expected not in mandatory_fields:
            errors.append(f"Design-basis dialogue is missing mandatory field: {expected}")
    if not _nonempty_string_list(design.get("selection_rules"), 5):
        errors.append("Code selection must include jurisdiction, edition and National Annex safeguards")
    conditional_questions = design.get("conditional_questions", [])
    if not isinstance(conditional_questions, list) or len(conditional_questions) < 4:
        errors.append("Conditional intake questions for concrete, blocks, roof and resources are required")
    else:
        for question in conditional_questions:
            if not isinstance(question, dict) or not all(
                question.get(key) for key in ("id", "trigger", "ask", "rule")
            ):
                errors.append("Every conditional intake question needs trigger, prompts and safety rule")

    standards = raw.get("standards_catalogue")
    if not isinstance(standards, dict):
        errors.append("standards_catalogue must be a populated object")
        standards = {}
    eurocodes = standards.get("eurocode_families", [])
    legacy_bs = standards.get("legacy_bs_families", [])
    supporting = standards.get("supporting_material_and_execution_standards", [])
    required_eurocodes = {f"BS_EN_{year}" for year in range(1990, 2000)}
    actual_eurocodes = {item.get("id") for item in eurocodes if isinstance(item, dict)}
    if not required_eurocodes.issubset(actual_eurocodes):
        errors.append("Standards catalogue must map Eurocode families EN 1990 through EN 1999")
    if not any(isinstance(item, dict) and item.get("id") == "BS_8110"
               and item.get("new_design_default") is False for item in legacy_bs):
        errors.append("BS 8110 must be identified as legacy, not the default for new design")
    if len(legacy_bs) < 4 or len(supporting) < 4:
        errors.append("Legacy BS and supporting material/execution standards need explicit coverage")
    if any(not isinstance(item, dict) or not item.get("topics")
           for item in eurocodes + legacy_bs + supporting):
        errors.append("Every standards family must include its learning topic map")

    assumptions = raw.get("editable_assumptions", {})
    workforce = assumptions.get("workforce", {})
    if not _nonempty_string_list(workforce.get("recalculate"), 4):
        errors.append("Workforce edits must recalculate resource and schedule effects")
    if not _nonempty_string_list(workforce.get("must_not_silently_change"), 3):
        errors.append("Workforce edits must not silently change engineering design or geometric quantities")
    mix = assumptions.get("concrete_mix", {})
    if not _nonempty_string_list(mix.get("safeguards"), 3):
        errors.append("Concrete mix changes require explicit specification and QA safeguards")
    mix_safeguards = " ".join(mix.get("safeguards", [])).lower()
    if "unqualified" not in mix_safeguards or "strength" not in mix_safeguards:
        errors.append("Concrete mix safeguards must prevent unqualified mixes being treated as structurally compliant")
    workforce_policy = str(workforce.get("policy", "")).lower()
    if "proportionally" not in workforce_policy:
        errors.append("Workforce policy must explain non-linear productivity limits")
    if not _nonempty_string_list(assumptions.get("impact_report_required"), 5):
        errors.append("Editable assumptions require a downstream impact report")
    block = assumptions.get("block_dimensions", {})
    if not {"length", "height", "thickness", "unit"}.issubset(set(block.get("required", []))):
        errors.append("Blockwork must require length, height, thickness and units")
    roof = assumptions.get("roof_choice", {})
    if roof.get("still_requires_structural_and_drainage_checks") is not True:
        errors.append("Roof choices must retain structural and drainage checks")

    lifespan = raw.get("existing_structural_assessment", {}).get("lifespan", {})
    if not lifespan.get("design_working_life") or not lifespan.get("actual_service_life"):
        errors.append("Design working life and actual service life must be distinguished")
    remaining_life_rule = str(lifespan.get("remaining_life", "")).lower()
    if "drawings alone" not in remaining_life_rule or not any(
        phrase in remaining_life_rule for phrase in ("must not", "cannot", "not reliably")
    ):
        errors.append("Remaining service life must not be inferred from drawings alone")
    if not _nonempty_string_list(lifespan.get("required_evidence"), 5):
        errors.append("Structural lifespan assessment requires condition evidence inputs")
    assessment = raw.get("existing_structural_assessment", {})
    if not _nonempty_string_list(assessment.get("assessment_chat_outputs"), 6):
        errors.append("Existing-structure assessment requires an evidence-linked conversation/report output")

    schools = raw.get("learning_schools")
    if not isinstance(schools, list) or len(schools) < 5:
        errors.append("At least five learning schools are required")
        schools = []
    school_ids: set[str] = set()
    referenced_modules: list[str] = []
    for school in schools:
        if not isinstance(school, dict):
            errors.append("Each learning school must be an object")
            continue
        sid = str(school.get("id", "")).strip()
        if not sid or sid in school_ids:
            errors.append(f"Missing or duplicate learning-school id: {sid}")
            continue
        school_ids.add(sid)
        if not _nonempty_string_list(school.get("module_ids"), 1):
            errors.append(f"Learning school {sid} requires module_ids")
        else:
            referenced_modules.extend(school["module_ids"])
        if not _nonempty_string_list(school.get("exit_gate"), 3):
            errors.append(f"Learning school {sid} requires exit gates")

    gates = raw.get("dataset_quality_gates")
    if not isinstance(gates, dict):
        errors.append("dataset_quality_gates must be an object")
        gates = {}
    for key in ("native_tool_execution_evidence", "independent_reference_oracle",
                "negative_and_refusal_cases", "held_out_project_split",
                "source_and_unit_traceability", "no_critical_engineering_errors",
                "synthetic_data_must_be_labelled", "human_review_required_for_reference_labels",
                "source_license_audit_required"):
        if gates.get(key) is not True:
            errors.append(f"Dataset quality gate must be true: {key}")
    if gates.get("minimum_held_out_projects", 0) < 3:
        errors.append("At least three whole held-out projects are required")

    modules = raw.get("modules")
    if not isinstance(modules, list) or not modules:
        errors.append("modules must be a non-empty list")
        modules = []
    modules_by_id: dict[str, Mapping[str, Any]] = {}
    lesson_ids: set[str] = set()
    lesson_count = 0
    example_family_count = 0
    example_blueprint_count = 0
    eurocode_family_count = len(eurocodes)
    legacy_bs_family_count = len(legacy_bs)
    supporting_standard_count = len(supporting)
    practical_task_count = 0
    for module in modules:
        if not isinstance(module, dict):
            errors.append("Each module must be an object")
            continue
        mid = str(module.get("id", "")).strip()
        if not mid or mid in modules_by_id:
            errors.append(f"Missing or duplicate module id: {mid}")
            continue
        modules_by_id[mid] = module
        if not str(module.get("domain", "")).strip():
            errors.append(f"Module {mid} requires a domain")
        if module.get("phase") != "phase_1_conventional_building":
            errors.append(f"Module {mid} is not marked as phase-one conventional-building content")
        if not _nonempty_string_list(module.get("subtopics"), 5):
            errors.append(f"Module {mid} requires at least five detailed subtopics")
        examples = module.get("worked_example_families")
        if not _nonempty_string_list(examples, 4):
            errors.append(f"Module {mid} requires at least four worked-example families")
        else:
            example_family_count += len(examples)
        blueprints = module.get("example_blueprints")
        if not isinstance(blueprints, list) or len(blueprints) < 4:
            errors.append(f"Module {mid} requires at least four structured example blueprints")
        else:
            example_blueprint_count += len(blueprints)
            for blueprint in blueprints:
                if not isinstance(blueprint, dict):
                    errors.append(f"Module {mid} contains an invalid example blueprint")
                    continue
                for field in ("id", "scenario", "required_inputs", "expected_evidence",
                              "expected_outputs", "failure_traps", "review_method"):
                    value = blueprint.get(field)
                    if not value or (isinstance(value, list) and not value):
                        errors.append(f"Module {mid} example blueprint requires {field}")
                if blueprint.get("status") != "blueprint_not_generated":
                    errors.append(f"Module {mid} example blueprint must remain marked not generated")
        lessons = module.get("lessons")
        if not isinstance(lessons, list) or len(lessons) < 2:
            errors.append(f"Module {mid} requires at least two lessons")
            continue
        for lesson in lessons:
            if not isinstance(lesson, dict):
                errors.append(f"Module {mid} contains a non-object lesson")
                continue
            lid = str(lesson.get("id", "")).strip()
            if not lid or lid in lesson_ids:
                errors.append(f"Missing or duplicate lesson id: {lid}")
                continue
            lesson_ids.add(lid)
            lesson_count += 1
            for field in ("objective", "required_tools", "success_criteria",
                          "reference_oracle", "negative_cases", "assessment_rubric"):
                value = lesson.get(field)
                if not value or (isinstance(value, list) and not value):
                    errors.append(f"Lesson {lid} requires {field}")
            if not _nonempty_string_list(lesson.get("practical_tasks"), 3):
                errors.append(f"Lesson {lid} requires at least three practical tasks")
            else:
                practical_task_count += len(lesson["practical_tasks"])
            if not _nonempty_string_list(lesson.get("expected_artifacts"), 2):
                errors.append(f"Lesson {lid} requires expected artifacts")
            if lesson.get("pass_threshold", 0) < 0.95:
                errors.append(f"Lesson {lid} pass_threshold must be at least 0.95")
            if lesson.get("critical_error_tolerance") != 0:
                errors.append(f"Lesson {lid} must tolerate zero critical errors")
            if lesson.get("held_out_project_required") is not True:
                errors.append(f"Lesson {lid} must be evaluated on held-out project data")

    if set(referenced_modules) != set(modules_by_id):
        errors.append("Learning schools must reference every module exactly once")
    if len(referenced_modules) != len(set(referenced_modules)):
        errors.append("A module may belong to only one learning school")

    # Validate prerequisites and detect cycles with Kahn's algorithm.
    indegree = {mid: 0 for mid in modules_by_id}
    children: dict[str, list[str]] = {mid: [] for mid in modules_by_id}
    for mid, module in modules_by_id.items():
        prerequisites = module.get("prerequisites", [])
        if not isinstance(prerequisites, list) or not all(isinstance(x, str) for x in prerequisites):
            errors.append(f"Module {mid} prerequisites must be a string list")
            continue
        for predecessor in prerequisites:
            if predecessor not in modules_by_id:
                errors.append(f"Module {mid} references unknown prerequisite {predecessor}")
            elif predecessor == mid:
                errors.append(f"Module {mid} cannot depend on itself")
            else:
                indegree[mid] += 1
                children[predecessor].append(mid)
    ready = deque(mid for mid, degree in indegree.items() if degree == 0)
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

    scope = raw.get("scope", {})
    deferred = " ".join(scope.get("deferred", [])) if isinstance(scope, dict) else ""
    if "3D concrete printing" not in deferred:
        errors.append("3D concrete printing must remain deferred from phase one")
    if raw.get("training_data_status") != "not_generated":
        warnings.append("training_data_status must remain not_generated until examples are generated and audited")
    if raw.get("tool_coverage_status") != "complete":
        warnings.append("Tool coverage is partial; the curriculum is not a claim that every required native tool exists.")
    if not raw.get("release_gates"):
        warnings.append("No release gates are listed.")

    return CurriculumAudit(
        curriculum_id=curriculum_id,
        school_count=len(school_ids),
        module_count=len(modules_by_id),
        lesson_count=lesson_count,
        example_family_count=example_family_count,
        example_blueprint_count=example_blueprint_count,
        eurocode_family_count=eurocode_family_count,
        legacy_bs_family_count=legacy_bs_family_count,
        supporting_standard_count=supporting_standard_count,
        practical_task_count=practical_task_count,
        specification_valid=not errors,
        errors=tuple(errors),
        warnings=tuple(warnings),
    )
