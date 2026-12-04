"""Structural-engineering curriculum and readiness audit for ASTER.

A passing audit validates specification structure and declared safeguards only.
It does not validate code calculations, train a model, or certify engineering work.
"""
from __future__ import annotations

import json
from collections import Counter, deque
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping

DEFAULT_CURRICULUM_PATH = (
    Path(__file__).resolve().parents[2]
    / "data" / "curriculum" / "aster_structural_engineering_master_v1.json"
)
EXPECTED_PLATFORMS = ("Windows", "Linux", "macOS")
MINIMUM_DATASET_TOTAL = 500_000


@dataclass(frozen=True)
class StructuralIntelligenceAudit:
    curriculum_id: str
    domain_count: int
    topic_count: int
    target_example_count: int
    platform_targets: tuple[str, ...]
    llm_model_selected: bool
    specification_valid: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_structural_intelligence(
    path: str | Path = DEFAULT_CURRICULUM_PATH,
) -> dict[str, Any]:
    source = Path(path)
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot load structural-intelligence curriculum: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("Structural-intelligence curriculum root must be an object")
    return raw


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _cycle_exists(graph: Mapping[str, list[str]]) -> bool:
    indegree = {node: 0 for node in graph}
    for children in graph.values():
        for child in children:
            if child in indegree:
                indegree[child] += 1
    queue = deque(node for node, degree in indegree.items() if degree == 0)
    visited = 0
    while queue:
        node = queue.popleft()
        visited += 1
        for child in graph[node]:
            if child in indegree:
                indegree[child] -= 1
                if indegree[child] == 0:
                    queue.append(child)
    return visited != len(graph)


def audit_structural_intelligence(raw: Mapping[str, Any]) -> StructuralIntelligenceAudit:
    errors: list[str] = []
    warnings: list[str] = []
    curriculum_id = str(raw.get("curriculum_id", "")).strip()

    if not curriculum_id:
        errors.append("curriculum_id is required")
    if raw.get("schema_version") != "1.0.0":
        errors.append("schema_version must be 1.0.0")

    platforms = raw.get("platforms", {})
    supported = tuple(platforms.get("supported", ())) if isinstance(platforms, dict) else ()
    excluded = set(platforms.get("excluded", ())) if isinstance(platforms, dict) else set()
    if supported != EXPECTED_PLATFORMS:
        errors.append("Supported platforms must be exactly Windows, Linux and macOS in that order")
    if not {"Android", "iOS", "iPadOS", "mobile phones", "tablets"}.issubset(excluded):
        errors.append("Mobile platforms and devices must be explicitly excluded")
    if not isinstance(platforms, dict) or platforms.get("desktop_only") is not True:
        errors.append("ASTER must be explicitly desktop-only")
    if not isinstance(platforms, dict) or platforms.get("offline_required") is not True:
        errors.append("ASTER must require offline operation")

    authority = raw.get("engineering_authority", {})
    if not isinstance(authority, dict):
        errors.append("engineering_authority must be an object")
        authority = {}
    if authority.get("numerical_authority") != (
        "Versioned deterministic engineering calculation engines with independent reference checks."
    ):
        errors.append("Numerical authority must remain with deterministic engines and independent checks")
    if authority.get("approval", "").find("cannot certify or approve construction") < 0:
        errors.append("ASTER must not certify or approve construction")
    if authority.get("zero_tolerance_critical_errors") is not True:
        errors.append("Critical engineering errors must have zero tolerance")

    learner = raw.get("learner_and_local_ai", {})
    if not isinstance(learner, dict):
        errors.append("learner_and_local_ai must be an object")
        learner = {}
    selection = learner.get("model_selection", {})
    if not isinstance(selection, dict):
        errors.append("model_selection must be an object")
        selection = {}
    if selection.get("status") != "not_selected":
        errors.append("The local model must remain unselected until benchmarking")
    if selection.get("candidate") != (
        "Qwen3-0.6B may be included as a low-resource baseline candidate, not presumed sufficient or selected."
    ):
        errors.append("Qwen3-0.6B must be labelled a baseline candidate, not an approved model")
    if learner.get("llm_required_for_every_calculation") is not False:
        errors.append("An LLM must never be required to execute deterministic calculations")
    if not _has_text(learner.get("learner_definition")):
        errors.append("The learner/student architecture must be explicitly defined")
    if not _has_text(learner.get("retrieval_role")) or not _has_text(learner.get("vision_role")):
        errors.append("Local retrieval and drawing-perception roles must be specified")
    if len(selection.get("acceptance_tests", [])) < 8:
        errors.append("Model selection requires ASTER-specific held-out acceptance tests")

    building = raw.get("building_understanding_contract", {})
    if not isinstance(building, dict):
        errors.append("building_understanding_contract must be an object")
        building = {}
    if "never silently skip a sheet" not in building.get("page_policy", ""):
        errors.append("Every drawing page must be processed or explicitly reported failed")
    if "Do not assume that a rear elevation is a ground-floor view" not in building.get("floor_policy", ""):
        errors.append("Drawing floor/view scope must not be guessed")
    if building.get("architecture_is_not_structure", "").find("not proof") < 0:
        errors.append("Architectural evidence must not be mistaken for verified structural elements")
    if len(building.get("drawing_outputs", [])) < 8:
        errors.append("Drawing interpretation outputs are incomplete")

    reinforcement = raw.get("reinforcement_explanation_contract", {})
    if not isinstance(reinforcement, dict):
        errors.append("reinforcement_explanation_contract must be an object")
        reinforcement = {}
    if len(reinforcement.get("required_trace", [])) < 12:
        errors.append("Reinforcement explanation must include full design and detailing traceability")
    if "not be treated as a universal" not in reinforcement.get("notation_policy", ""):
        errors.append("Reinforcement notation must be interpreted using project drawing conventions")
    if "must not assign a generic" not in reinforcement.get("stirrup_policy", ""):
        errors.append("Column link/tie sizes and spacing must not be generic defaults")

    soil = raw.get("soil_and_foundation_requirements", {})
    if not isinstance(soil, dict):
        errors.append("soil_and_foundation_requirements must be an object")
        soil = {}
    if soil.get("phase") != "core structural-design dependency, not a deferred optional extra":
        errors.append("Geotechnical and foundation understanding must be part of core structural design")
    if len(soil.get("evidence_inputs", [])) < 8 or len(soil.get("foundation_options", [])) < 5:
        errors.append("Ground investigation evidence and foundation alternatives are incomplete")
    if not any("column axial load alone" in item for item in soil.get("fail_closed_rules", [])):
        errors.append("Foundation sizing must reject column-load-only assumptions")

    lifespan = raw.get("service_life_contract", {})
    if not isinstance(lifespan, dict):
        errors.append("service_life_contract must be an object")
        lifespan = {}
    if not {"design_working_life", "observed_condition_at_assessment_date",
            "estimated_remaining_service_life_with_method_and_uncertainty"}.issubset(
                set(lifespan.get("must_distinguish", []))
            ):
        errors.append("Design working life, observed condition and estimated remaining life must be distinct")
    service_life_rule = str(lifespan.get("output_rule", "")).lower()
    if not any(phrase in service_life_rule for phrase in ("must not promise", "do not promise", "cannot guarantee")):
        errors.append("Service-life output must not promise a guaranteed actual lifespan")
    if "Do not report a fabricated number of extra years" not in lifespan.get("foundation_comparison_rule", ""):
        errors.append("Foundation comparisons must not fabricate extra years of building life")

    manual = raw.get("manual_calculation_output", {})
    if not isinstance(manual, dict) or len(manual.get("required_for_each_check", [])) < 12:
        errors.append("Manual calculation books must expose reproducible inputs, equations, steps and independent checks")

    domains = raw.get("curriculum_domains", [])
    topic_ids: set[str] = set()
    topic_count = 0
    if not isinstance(domains, list) or not domains:
        errors.append("At least one curriculum domain is required")
        domains = []
    for domain in domains:
        if not isinstance(domain, dict):
            errors.append("Each curriculum domain must be an object")
            continue
        if not _has_text(domain.get("id")) or not _has_text(domain.get("title")):
            errors.append("Every curriculum domain requires an id and title")
        topics = domain.get("topics", [])
        if not isinstance(topics, list) or not topics:
            errors.append(f"Domain {domain.get('id', '<unknown>')} requires topics")
            continue
        for topic in topics:
            topic_count += 1
            if not isinstance(topic, dict):
                errors.append("Every topic must be an object")
                continue
            topic_id = topic.get("id")
            if not _has_text(topic_id):
                errors.append("Every topic requires a stable id")
            elif topic_id in topic_ids:
                errors.append(f"Duplicate topic id: {topic_id}")
            else:
                topic_ids.add(topic_id)
            for field in ("title", "competency", "engineering_reason", "required_inputs",
                          "explainable_outputs", "assessment_and_oracle"):
                if not _has_text(topic.get(field)):
                    errors.append(f"Topic {topic_id or '<unknown>'} requires {field}")
            if not isinstance(topic.get("critical_failure_modes"), list) or len(topic["critical_failure_modes"]) < 2:
                errors.append(f"Topic {topic_id or '<unknown>'} needs at least two critical failure modes")
            engine_status = topic.get("deterministic_engine_status")
            allowed_engine_statuses = {
                "not_claimed_implemented",
                "implemented_initial_2d_linear_elastic_scope_pending_latest_ci_and_independent_external_benchmark",
                "implemented_initial_fibre_section_response_pending_latest_ci_and_mesh_convergence_validation",
                "implemented_initial_inverse_section_equilibrium_pending_latest_ci_and_independent_benchmark",
                "implemented_initial_mesh_refinement_audit_pending_latest_ci_and_validation",
                "implemented_initial_independent_plane_frame_set_pending_latest_ci_and_coupled_3d_solver",
                "implemented_initial_legend_driven_notation_parser_pending_latest_ci_and_drawing_asset_benchmarks",
            }
            if engine_status not in allowed_engine_statuses:
                errors.append(f"Topic {topic_id or '<unknown>'} has an unrecognised or overstated solver status")
            if topic.get("worked_examples_status") != "not_generated":
                errors.append(f"Topic {topic_id or '<unknown>'} must accurately report training examples as not generated")
    if raw.get("topic_count") != topic_count:
        errors.append(f"topic_count mismatch: declared {raw.get('topic_count')}, found {topic_count}")
    if topic_count < 100:
        errors.append("Structural curriculum must contain at least 100 granular topics")

    dataset = raw.get("dataset_scale_plan", {})
    if not isinstance(dataset, dict):
        errors.append("dataset_scale_plan must be an object")
        dataset = {}
    allocations = dataset.get("allocation", [])
    allocated = sum(
        item.get("target_records", 0) for item in allocations if isinstance(item, dict)
    )
    target = dataset.get("target_total_examples")
    minimum_target = dataset.get("minimum_total_examples", MINIMUM_DATASET_TOTAL)
    per_topic_target = dataset.get("per_topic_target")
    expected_from_topics = topic_count * per_topic_target if isinstance(per_topic_target, int) else None
    if (not isinstance(target, int) or target < MINIMUM_DATASET_TOTAL
            or minimum_target < MINIMUM_DATASET_TOTAL or allocated != target
            or expected_from_topics != target):
        errors.append("Dataset target must be at least 500,000 and equal per-topic quota and domain allocations")
    if dataset.get("status") != "target_only_not_generated":
        errors.append("Dataset target must be reported as a target, not generated data")
    if len(dataset.get("quality_requirements", [])) < 8:
        errors.append("Dataset provenance, checks and project-level split gates are incomplete")

    if len(raw.get("design_to_drawing_workflow", [])) < 12:
        errors.append("Structural design-to-drawing workflow is incomplete")
    if len(raw.get("evaluation_gates", [])) < 8:
        errors.append("Model and engineering evaluation gates are incomplete")
    if not raw.get("non_claims"):
        errors.append("Explicit non-claims are required")
    else:
        warnings.extend(raw["non_claims"])

    return StructuralIntelligenceAudit(
        curriculum_id=curriculum_id,
        domain_count=len(domains),
        topic_count=topic_count,
        target_example_count=target if isinstance(target, int) else 0,
        platform_targets=supported,
        llm_model_selected=selection.get("status") == "selected",
        specification_valid=not errors,
        errors=tuple(errors),
        warnings=tuple(warnings),
    )
