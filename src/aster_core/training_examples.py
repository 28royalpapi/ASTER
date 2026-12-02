"""Quality audit for ASTER's answer-bearing worked-example bank.

A passing audit validates pedagogical structure and coverage only. It does not
approve engineering answers, verify code compliance, create training records,
or establish model competence.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping


DEFAULT_EXAMPLE_BANK_PATH = (
    Path(__file__).resolve().parents[2]
    / "data" / "training" / "aster_foundational_worked_examples_v1.json"
)

REQUIRED_SCHOOLS = {
    "document-building-intelligence",
    "engineering-code-intelligence",
    "structural-bim-materials-quantities",
    "construction-planning",
    "four-d-construction-intelligence",
}
REQUIRED_EUROCODES = {f"BS_EN_{year}" for year in range(1990, 2000)}
REQUIRED_LEGACY_BS = {"BS_8110", "BS_5950", "BS_5628", "BS_5268"}


@dataclass(frozen=True)
class ExampleBankAudit:
    bank_id: str
    case_count: int
    school_count: int
    case_type_counts: dict[str, int]
    code_case_count: int
    numeric_case_count: int
    drawing_case_count: int
    planning_4d_case_count: int
    standards_family_count: int
    specification_valid: bool
    training_ready: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_example_bank(path: str | Path = DEFAULT_EXAMPLE_BANK_PATH) -> dict[str, Any]:
    source = Path(path)
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot load ASTER worked-example bank: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("Worked-example bank root must be a JSON object")
    return raw


def _nonempty(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, dict)):
        return bool(value)
    return value is not None


def _case_input(case: Mapping[str, Any], name: str) -> Any:
    for item in case.get("inputs", []):
        if isinstance(item, dict) and item.get("name") == name:
            return item.get("value")
    return None


def audit_example_bank(raw: Mapping[str, Any]) -> ExampleBankAudit:
    errors: list[str] = []
    warnings: list[str] = []
    bank_id = str(raw.get("bank_id", "")).strip()
    if not bank_id:
        errors.append("bank_id is required")
    if raw.get("schema_version") != "1.0.0":
        errors.append("schema_version must be 1.0.0")
    if not _nonempty(raw.get("training_notice")):
        errors.append("A visible training-scope and safety notice is required")

    cases = raw.get("cases")
    if not isinstance(cases, list):
        cases = []
        errors.append("cases must be a list")
    if len(cases) < 40:
        errors.append("At least 40 substantive answer-bearing cases are required")

    ids: set[str] = set()
    schools: set[str] = set()
    types: Counter[str] = Counter()
    family_refs: set[str] = set()
    code_count = numeric_count = drawing_count = planning_count = 0

    for index, case in enumerate(cases):
        prefix = f"case[{index}]"
        if not isinstance(case, dict):
            errors.append(f"{prefix} must be an object")
            continue
        case_id = str(case.get("id", "")).strip()
        if not case_id:
            errors.append(f"{prefix} requires id")
        elif case_id in ids:
            errors.append(f"Duplicate worked-example id: {case_id}")
        ids.add(case_id)

        school = str(case.get("school", "")).strip()
        if not school:
            errors.append(f"{case_id or prefix} requires school")
        schools.add(school)
        case_type = str(case.get("case_type", "")).strip()
        types[case_type] += 1

        for field in ("topic", "title", "scenario", "task", "expected_answer"):
            if not _nonempty(case.get(field)):
                errors.append(f"{case_id or prefix} requires non-empty {field}")
        inputs = case.get("inputs")
        if not isinstance(inputs, list) or len(inputs) < 2:
            errors.append(f"{case_id or prefix} requires at least two declared inputs")
        elif any(not isinstance(item, dict) or not _nonempty(item.get("name"))
                 or "value" not in item for item in inputs):
            errors.append(f"{case_id or prefix} has an invalid input declaration")

        steps = case.get("worked_solution")
        if not isinstance(steps, list) or len(steps) < 3:
            errors.append(f"{case_id or prefix} requires at least three worked reasoning steps")
        elif any(not isinstance(item, dict) or not _nonempty(item.get("reasoning"))
                 for item in steps):
            errors.append(f"{case_id or prefix} has an invalid worked-solution step")

        for field, minimum in (("independent_checks", 3), ("negative_variants", 2),
                               ("limitations", 1)):
            value = case.get(field)
            if not isinstance(value, list) or len(value) < minimum:
                errors.append(f"{case_id or prefix} requires at least {minimum} {field}")

        provenance = case.get("provenance")
        if not isinstance(provenance, dict):
            errors.append(f"{case_id or prefix} requires provenance")
        else:
            if provenance.get("data_origin") != "synthetic_educational":
                errors.append(f"{case_id or prefix} must identify synthetic educational origin")
            if provenance.get("review_status") != "requires_qualified_domain_review":
                errors.append(f"{case_id or prefix} cannot claim review without evidence")
            if provenance.get("not_for_construction_use") is not True:
                errors.append(f"{case_id or prefix} must not be represented as construction approval")
            if provenance.get("standards_text_reproduced") is True:
                errors.append(f"{case_id or prefix} must not bundle unauthorised standards text")

        if case_type == "code_application":
            code_count += 1
            ref = _case_input(case, "standard_family")
            if isinstance(ref, str):
                family_refs.add(ref)
            source_status = str(provenance.get("source_status", "")) if isinstance(provenance, dict) else ""
            if not source_status.startswith("requires_"):
                errors.append(f"{case_id} must remain source-gated until exact standards sources are verified")
        if case_type == "numerical_worked":
            numeric_count += 1
            answer = case.get("expected_answer")
            if not isinstance(answer, dict) or not answer:
                errors.append(f"{case_id} numeric example requires a structured answer")
        if case_type in {"drawing_interpretation", "document_processing"}:
            drawing_count += 1
        if school in {"construction-planning", "four-d-construction-intelligence"}:
            planning_count += 1

    missing_schools = REQUIRED_SCHOOLS - schools
    if missing_schools:
        errors.append("Missing learning schools: " + ", ".join(sorted(missing_schools)))
    missing_eurocodes = REQUIRED_EUROCODES - family_refs
    if missing_eurocodes:
        errors.append("Missing source-gated Eurocode learning cases: " + ", ".join(sorted(missing_eurocodes)))
    missing_legacy = REQUIRED_LEGACY_BS - family_refs
    if missing_legacy:
        errors.append("Missing source-gated legacy BS cases: " + ", ".join(sorted(missing_legacy)))

    policy = raw.get("data_policy", {})
    if policy.get("all_cases_require_review") is not True:
        errors.append("All cases must require qualified review")
    if policy.get("no_construction_approval") is not True:
        errors.append("Worked-example bank must prohibit construction approval")
    if policy.get("split_unit") != "whole_project_and_revision_lineage":
        errors.append("Dataset partitioning must use whole projects and revision lineage")

    if raw.get("status") != "illustrative_cases_pending_engineer_review":
        warnings.append("Bank status should remain illustrative pending engineer review")
    warnings.append("Synthetic examples are not production training records until references, labels and review are attached.")
    warnings.append("Code cases are learning workflows; no standards clauses or code factors are supplied by this bank.")

    return ExampleBankAudit(
        bank_id=bank_id,
        case_count=len(cases),
        school_count=len(schools),
        case_type_counts=dict(sorted(types.items())),
        code_case_count=code_count,
        numeric_case_count=numeric_count,
        drawing_case_count=drawing_count,
        planning_4d_case_count=planning_count,
        standards_family_count=len(family_refs),
        specification_valid=not errors,
        training_ready=False,
        errors=tuple(errors),
        warnings=tuple(warnings),
    )
