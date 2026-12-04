"""Evidence-led floor-level coordination of architectural and structural PDF sets.

Consumes ASTER PDF-intake manifests. It does not perform visual recognition,
structural analysis/design, code compliance, or remaining-life prediction.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping

_ORDER = {"basement": -2, "lower_ground": -1, "ground": 0, "mezzanine": 1,
          "first": 2, "second": 3, "third": 4, "roof": 99}
_ALIASES = {"lower ground": "lower_ground", "lower-ground": "lower_ground",
            "ground floor": "ground", "ground level": "ground", "gf": "ground",
            "first floor": "first", "1st floor": "first", "ff": "first",
            "second floor": "second", "2nd floor": "second", "sf": "second",
            "third floor": "third", "3rd floor": "third",
            "level 0": "ground", "level 1": "first", "level 2": "second",
            "level 3": "third", "l0": "ground", "l1": "first", "l2": "second", "l3": "third"}
_ROOF = re.compile(r"\b(?:roof plan|roof layout|roof framing|ridge|eaves|rafter|truss|purlin)\b", re.I)
_EXPECTED = re.compile(r"\b(one|two|three|four|five|six|seven|eight|nine|ten|\d+)[ -]?storey\b", re.I)
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
          "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def _pages(manifest: Mapping[str, Any], label: str) -> list[Mapping[str, Any]]:
    pages = manifest.get("pages")
    if not isinstance(pages, list):
        raise ValueError(f"{label} manifest must contain a pages array")
    seen: set[int] = set()
    for i, page in enumerate(pages):
        if not isinstance(page, Mapping):
            raise ValueError(f"{label} page {i + 1} is not an object")
        n = page.get("page_number", i + 1)
        if not isinstance(n, int) or n < 1 or n in seen:
            raise ValueError(f"{label} manifest has an invalid or duplicate page number")
        seen.add(n)
    return pages


def _text(page: Mapping[str, Any]) -> str:
    return str(page.get("extracted_text_preview", "") or "")


def _levels(page: Mapping[str, Any]) -> set[str]:
    result: set[str] = set()
    vals = page.get("floor_candidates", [])
    for value in vals if isinstance(vals, list) else []:
        key = str(value).strip().lower().replace(" ", "_")
        if key in _ORDER and key != "roof":
            result.add(key)
    text = _text(page).lower()
    for alias, canonical in _ALIASES.items():
        if re.search(r"\b" + re.escape(alias) + r"\b", text):
            result.add(canonical)
    return result


def _is_roof(page: Mapping[str, Any]) -> bool:
    views = page.get("view_candidates", [])
    return (page.get("page_type") == "roof_plan"
            or (isinstance(views, list) and "roof_plan" in views)
            or bool(_ROOF.search(_text(page)) and "plan" in _text(page).lower()))


def _is_plan(page: Mapping[str, Any]) -> bool:
    views = page.get("view_candidates", [])
    return (page.get("page_type") == "floor_plan"
            or (isinstance(views, list) and "floor_plan" in views)) and not _is_roof(page)


def _is_structural_plan(page: Mapping[str, Any]) -> bool:
    """Recognise structural framing/GA sheets even when not titled 'floor plan'."""
    views = page.get("view_candidates", [])
    is_structural = (
        page.get("page_type") == "structural_drawing"
        or (isinstance(views, list) and "structural_drawing" in views)
    )
    has_plan_word = bool(re.search(
        r"\\b(?:plan|layout|framing|general arrangement|GA)\\b", _text(page), re.I
    ))
    has_level_or_foundation = bool(_levels(page)) or bool(
        re.search(r"\\bfoundation\\b", _text(page), re.I)
    )
    return is_structural and has_plan_word and has_level_or_foundation and not _is_roof(page)


def _sort(levels: set[str]) -> list[str]:
    return sorted(levels, key=lambda x: (_ORDER.get(x, 50), x))


def _expected_storeys(pages: list[Mapping[str, Any]]) -> list[int]:
    found: set[int] = set()
    for page in pages:
        for match in _EXPECTED.finditer(_text(page)):
            token = match.group(1).lower()
            found.add(int(token) if token.isdigit() else _WORDS[token])
    return sorted(found)


def _page_ref(page: Mapping[str, Any], discipline: str) -> dict[str, Any]:
    return {
        "page_number": page.get("page_number"),
        "page_id": page.get("page_id"),
        "discipline": discipline,
        "page_type": page.get("page_type", "unknown"),
        "floor_candidates": _sort(_levels(page)),
        "sheet_number_candidates": page.get("sheet_number_candidates", []),
        "revision_candidates": page.get("revision_candidates", []),
        "preview_image": page.get("preview_image"),
        "render_status": page.get("render_status"),
        "review_flags": page.get("review_flags", []),
        "text_evidence": _text(page)[:500],
    }


def assess_drawing_packages(
    architectural_manifest: Mapping[str, Any],
    structural_manifest: Mapping[str, Any] | None = None,
    *,
    whole_building_scope_confirmed: bool | None = None,
) -> dict[str, Any]:
    """Build a floor matrix; storey candidates come only from explicit plan sheets."""
    if whole_building_scope_confirmed not in (None, True, False):
        raise ValueError("whole_building_scope_confirmed must be True, False or None")
    arch = _pages(architectural_manifest, "architectural")
    struct = _pages(structural_manifest, "structural") if structural_manifest is not None else []
    arch_plans = [p for p in arch if _is_plan(p)]
    arch_roofs = [p for p in arch if _is_roof(p)]
    struct_plans = [p for p in struct if _is_plan(p) or _is_structural_plan(p)]
    struct_roofs = [p for p in struct if _is_roof(p)]
    arch_levels = set().union(*(_levels(p) for p in arch_plans)) if arch_plans else set()
    struct_levels = set().union(*(_levels(p) for p in struct_plans)) if struct_plans else set()
    above = {x for x in arch_levels if x not in {"basement", "lower_ground"}}
    basements = arch_levels - above
    expected = _expected_storeys(arch)
    ordered = _sort(arch_levels)

    if not arch_plans or not arch_levels:
        scope_status, typology = "not_assessable_no_explicit_plan_level", "unknown"
    elif len(above) > 1:
        scope_status, typology = "multi_storey_candidate_from_plan_sheets", "multi_storey_building_candidate"
    elif whole_building_scope_confirmed is False:
        scope_status, typology = "partial_building_scope_confirmed", "partial_plan_set_not_building_typology"
    elif whole_building_scope_confirmed is None:
        scope_status, typology = "single_floor_plan_scope_confirmation_required", "single_floor_plan_scope_unconfirmed"
    elif above == {"ground"} and arch_roofs:
        scope_status, typology = "single_storey_scope_confirmed_roof_plan_found", "bungalow_candidate"
    elif above == {"ground"} and any(_ROOF.search(_text(p)) for p in arch):
        scope_status, typology = "single_storey_scope_confirmed_roof_evidence_found", "bungalow_candidate"
    elif above == {"ground"}:
        scope_status, typology = "single_storey_scope_confirmed_roof_evidence_missing", "single_storey_roof_form_unknown"
    else:
        scope_status, typology = "scope_review_required", "unknown"

    flags: list[str] = []
    if expected and above and max(expected) != len(above):
        flags.append("written_storey_description_conflicts_with_distinct_plan_levels")
        scope_status = "drawing_scope_conflict_with_written_storey_description"
    if any(p.get("render_status") != "rendered" for p in arch):
        flags.append("architectural_pages_not_all_rendered")
    if any(
        re.search(r"ocr|required_visual_review|little_or_no_extractable_text|raster_dominant",
                  " ".join(p.get("review_flags", [])), re.I)
        for p in arch
    ):
        flags.append("image_only_pages_need_ocr_or_visual_interpretation")
    if len(arch_plans) == 1:
        flags.append("only_one_architectural_floor_plan_page_found")
    missing_struct = _sort(arch_levels - struct_levels) if structural_manifest is not None else []
    struct_only = _sort(struct_levels - arch_levels) if structural_manifest is not None else []
    if structural_manifest is not None and not struct_plans:
        flags.append("no_structural_floor_or_framing_plan_classified")
    if missing_struct:
        flags.append("architectural_levels_without_matching_structural_plan")
    if struct_only:
        flags.append("structural_plan_levels_without_matching_architectural_plan")
    questions: list[str] = []
    if scope_status == "single_floor_plan_scope_confirmation_required":
        questions.append("Does this ground-floor plan represent the complete building, with no upper floor, mezzanine or basement?")
    if arch_plans and not arch_roofs:
        questions.append("Please supply the roof plan or confirm the roof form from a coordinated elevation/section.")
    if missing_struct:
        questions.append("Please identify or supply structural framing/general-arrangement sheets for the unmatched architectural levels.")
    if structural_manifest is None:
        questions.append("No separate structural drawing package was supplied. ASTER must not assume member locations from architectural appearance alone.")

    floor_matrix = []
    for level in ordered:
        ap = [p for p in arch_plans if level in _levels(p)]
        sp = [p for p in struct_plans if level in _levels(p)]
        floor_matrix.append({
            "level_id": level,
            "architectural_page_numbers": [p.get("page_number") for p in ap],
            "architectural_preview_images": [p.get("preview_image") for p in ap if p.get("preview_image")],
            "structural_page_numbers": [p.get("page_number") for p in sp],
            "structural_preview_images": [p.get("preview_image") for p in sp if p.get("preview_image")],
        })

    roof_pages = [p.get("page_number") for p in arch if _is_roof(p)]
    return {
        "schema_version": "1.0.0",
        "assessment_type": "evidence_led_drawing_package_coordination",
        "architectural_source_sha256": architectural_manifest.get("source_sha256"),
        "structural_source_sha256": structural_manifest.get("source_sha256") if structural_manifest else None,
        "architectural_page_count": len(arch),
        "structural_page_count": len(struct),
        "architectural_floor_plan_page_numbers": [p.get("page_number") for p in arch_plans],
        "architectural_roof_plan_page_numbers": roof_pages,
        "structural_plan_page_numbers": [p.get("page_number") for p in struct_plans],
        "structural_roof_plan_page_numbers": [p.get("page_number") for p in struct_roofs],
        "architectural_storey_candidates": ordered,
        "structural_storey_candidates": _sort(struct_levels),
        "above_grade_storey_count_candidate": len(above) if above else None,
        "basement_level_candidates": _sort(basements),
        "written_storey_count_candidates": expected,
        "storey_scope_status": scope_status,
        "building_typology_candidate": typology,
        "whole_building_scope_confirmed_by_user": whole_building_scope_confirmed,
        "floor_matrix": floor_matrix,
        "page_inventory": {
            "architectural": [_page_ref(p, "architectural") for p in arch],
            "structural": [_page_ref(p, "structural") for p in struct],
        },
        "structural_coordination": {
            "status": "not_supplied" if structural_manifest is None else
                ("review_required" if flags else "candidate_levels_aligned_review_required"),
            "architectural_levels_without_structural_plan": missing_struct,
            "structural_levels_without_architectural_plan": struct_only,
        },
        "coordination_flags": flags,
        "confirmation_questions": questions,
        "structural_design_status": "not_designed_not_checked_not_for_construction",
        "design_working_life_status": "not_assessable_until_project_requirements_code_basis_exposure_and_durability_inputs_are_verified",
        "remaining_service_life_status": "not_assessable_from_drawings_alone_requires_condition_inspection_tests_and_maintenance_history",
        "required_engineering_evidence": [
            "project jurisdiction and adopted code edition, amendments and National Annex",
            "building use, occupancy, importance category and project design working-life requirement",
            "site investigation, groundwater and geotechnical design parameters",
            "dead, imposed, wind, seismic, accidental and construction actions as applicable",
            "verified material specifications and strength evidence",
            "exposure, moisture, chemical and environmental durability conditions",
            "structural system, support restraints, connections, stability and robustness evidence",
            "independent calculations and qualified structural engineer review",
            "for existing buildings: condition survey, defects, alterations, tests and maintenance history",
        ],
        "limitations": [
            "This report groups PDF-intake evidence; it is not a visual recognition model.",
            "Only levels on explicit architectural floor-plan sheets contribute to the storey count; elevation/section labels are not counted as floor plans.",
            "A single floor plan is not proof of a bungalow; complete building scope and roof evidence are required.",
            "No structural design or compliance determination is made.",
            "Remaining service life cannot be estimated from drawings alone.",
        ],
    }


def assess_drawing_package_files(
    architectural_manifest_path: str | Path,
    output_path: str | Path,
    *,
    structural_manifest_path: str | Path | None = None,
    whole_building_scope_confirmed: bool | None = None,
) -> dict[str, Any]:
    architectural = json.loads(Path(architectural_manifest_path).read_text(encoding="utf-8"))
    structural = json.loads(Path(structural_manifest_path).read_text(encoding="utf-8")) if structural_manifest_path else None
    if not isinstance(architectural, Mapping) or (structural_manifest_path and not isinstance(structural, Mapping)):
        raise ValueError("Drawing manifests must have JSON object roots")
    result = assess_drawing_packages(
        architectural, structural, whole_building_scope_confirmed=whole_building_scope_confirmed
    )
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result
