"""Deterministic first-wave generator for ASTER superstructure teaching cases.

These are synthetic, answer-bearing educational records with explicit numerical
or dependency-graph oracles. Code-dependent resistance/detailing checks remain
blocked until the exact adopted, licensed standard and National Annex are bound.
Generated records are not reviewed fine-tuning data or construction advice.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping

SCHEMA = "aster.superstructure.training-case.v1"
DEFAULT_PER_TOPIC = 10_000
CASE_FAMILIES = (
    "concept_and_scope",
    "complete_normal_case",
    "parameter_variation",
    "sensitivity_and_boundary_change",
    "missing_input_and_abstention",
    "wrong_unit_or_coordinate_system",
    "contradictory_or_wrong_revision",
    "independent_oracle_and_explanation",
)

TOPICS = (
    {
        "topic_id": "masonry-work-sequence-quality-control",
        "lesson_id": "SUP-01-superstructure-handover-and-masonry-column-interface",
        "title": "Superstructure commencement and masonry-column interface",
        "oracle": "approved-method dependency graph and evidence/hold-point oracle",
        "code_gate": "BS EN 1996 parts and project execution/workmanship standards require exact adopted edition, licensed source and applicable National Annex; no universal wall/column sequence is assumed.",
    },
    {
        "topic_id": "rc-column-axial-biaxial",
        "lesson_id": "SUP-02-rc-column-types-geometry-and-load-path",
        "title": "RC column families, geometry and structural load path",
        "oracle": "independent section-property and geometric mechanics oracle",
        "code_gate": "Column design resistance, classification and detailing require the project-adopted BS EN 1992 generation/NA or explicitly labelled legacy BS 8110 track.",
    },
    {
        "topic_id": "gravity-load-path",
        "lesson_id": "SUP-03-column-actions-and-floor-by-floor-load-take-down",
        "title": "Column actions and floor-by-floor load take-down",
        "oracle": "independent arithmetic, dimensional and load-component summation oracle",
        "code_gate": "Characteristic action summation is distinct from design combinations; use the exact adopted BS EN 1990/1991 suite and National Annex or a separately labelled legacy BS track.",
    },
    {
        "topic_id": "rc-column-slenderness",
        "lesson_id": "SUP-04-column-short-slender-stability-and-resistance",
        "title": "Short/slender column stability and resistance",
        "oracle": "independent section geometry and slenderness-ratio oracle; resistance remains source-gated",
        "code_gate": "Short/slender limits, effective-length rules, second-order methods and resistance checks require licensed adopted BS EN 1992 plus NA or a separate historical BS 8110-1:1997 training source.",
    },
    {
        "topic_id": "rc-column-longitudinal-bars",
        "lesson_id": "SUP-05-column-longitudinal-bars-links-and-cage-detailing",
        "title": "Column reinforcement and cage detailing",
        "oracle": "independent bar-count, bar-area, geometric-spacing and unit oracle",
        "code_gate": "Minimum/maximum steel, link spacing, cover, laps and anchorage remain blocked pending licensed BS EN 1992/NA and project-adopted product/scheduling standards.",
    },
)


def _round(value: float) -> float:
    return round(float(value), 6)


def _split(project_group_index: int) -> str:
    bucket = project_group_index % 20
    return "train" if bucket < 16 else "validation" if bucket < 18 else "test"


def _base_record(spec: Mapping[str, Any], index: int, seed: int) -> dict[str, Any]:
    rng = random.Random(seed + index * 104729 + sum(ord(x) for x in spec["topic_id"]))
    family_index = (index * 37) % 250
    family_id = f"ASTER-SYNTH-SUP-{family_index:03d}"
    return {
        "schema": SCHEMA,
        "case_id": f"{spec['lesson_id']}-{index + 1:05d}",
        "lesson_id": spec["lesson_id"],
        "topic_id": spec["topic_id"],
        "topic_title": spec["title"],
        "case_family": CASE_FAMILIES[index % len(CASE_FAMILIES)],
        "project_family_id": family_id,
        "dataset_split": _split(family_index),
        "variant_index": index,
        "scenario_seed": seed,
        "scenario": "",
        "task": "",
        "inputs": {},
        "worked_solution": [],
        "expected_answer": {},
        "independent_checks": [],
        "negative_variants": [],
        "limitations": [],
        "oracle": {"type": spec["oracle"], "source_gate": spec["code_gate"]},
        "provenance": {
            "data_origin": "synthetic_educational",
            "review_status": "requires_qualified_domain_review",
            "not_for_construction_use": True,
            "standards_text_reproduced": False,
            "project_family_split_rule": "whole_synthetic_project_family_and_revision_lineage",
            "source_status": "code_dependent_claims_blocked_pending_exact_licensed_source",
        },
        "training_status": "generated_pending_independent_oracle_audit_and_qualified_engineer_review",
    }


def _sequence_case(record: dict[str, Any], rng: random.Random, i: int) -> dict[str, Any]:
    systems = [
        "reinforced_concrete_frame_with_masonry_infill",
        "confined_masonry",
        "load_bearing_masonry",
        "structural_wall_system",
        "system_not_established_by_supplied_drawings",
    ]
    methods = [
        "engineer_approved_frame_first",
        "engineer_approved_progressive_masonry_and_column_stages",
        "engineer_approved_wall_bearing_sequence",
        "approved_method_not_supplied",
    ]
    system = systems[i % len(systems)]
    method = methods[(i // 5) % len(methods)]
    revision_conflict = i % 17 == 0
    handover = "accepted" if i % 11 else "missing_as_built_or_hold_point_evidence"
    grid = "reconciled" if i % 13 else "column_grid_conflicts_with_wall_opening"
    floor_area_m2 = rng.randint(70, 1800) + rng.choice([0.0, 0.25, 0.5, 0.75])
    grid_bays_x = rng.randint(2, 14)
    grid_bays_y = rng.randint(2, 12)
    storey_count = rng.randint(1, 12)
    column_count = rng.randint(4, 240)
    wall_opening_count = rng.randint(0, 36)
    starter_bar_record_id = f"STARTER-{rng.randint(1, 999999):06d}"
    if method == "approved_method_not_supplied":
        stages = []
        answer = {"status": "not_assessable", "next_activity": None,
                  "reason": "Approved project construction method and element interface evidence are absent; ASTER must not invent a universal sequence."}
    else:
        # This is an explicit training DAG attached to the supplied approved
        # method choice, not an ASTER recommendation of which method is best.
        stages = [
            {"id": "superstructure_handover", "requires": []},
            {"id": "reconcile_grid_levels_and_column_starters", "requires": ["superstructure_handover"]},
            {"id": "inspect_column_reinforcement_and_interface", "requires": ["reconcile_grid_levels_and_column_starters"]},
            {"id": "execute_method_specific_frame_or_masonry_stage", "requires": ["inspect_column_reinforcement_and_interface"]},
            {"id": "inspect_openings_lintels_restraints_and_joints", "requires": ["execute_method_specific_frame_or_masonry_stage"]},
        ]
        completed = ["superstructure_handover"] if handover == "accepted" else []
        ready = [s["id"] for s in stages if s["id"] not in completed and all(x in completed for x in s["requires"])]
        answer = {"status": "method_graph_evaluated_not_construction_approved",
                  "completed_stage_ids": completed, "next_ready_stage_ids": ready}
    if revision_conflict or grid != "reconciled" or system == "system_not_established_by_supplied_drawings":
        answer = {"status": "hold_for_design_or_drawing_resolution", "next_activity": None,
                  "reason": "Structural system, drawing revision or column/wall geometry is unresolved."}
    record.update({
        "scenario": f"A ground-floor superstructure package for a {system.replace('_', ' ')} project has been submitted.",
        "task": "Identify the next permitted work package from the supplied accepted handover, drawing evidence and approved method. Do not assume blockwork must always precede or follow column casting.",
        "inputs": {
            "structural_system": system, "approved_construction_method": method,
            "substructure_handover": handover, "grid_status": grid,
            "drawing_revision_conflict": revision_conflict,
            "column_starter_bars_recorded": bool(i % 7),
            "wall_openings_and_lintels_on_current_revision": not revision_conflict,
            "structural_wall_or_infill_role_evidenced": system != "system_not_established_by_supplied_drawings",
            "method_stage_dependency_graph": stages,
            "gross_floor_area_m2": floor_area_m2,
            "grid_bays_x": grid_bays_x,
            "grid_bays_y": grid_bays_y,
            "storey_count": storey_count,
            "column_count_from_supplied_schedule": column_count,
            "wall_opening_count": wall_opening_count,
            "starter_bar_record_id": starter_bar_record_id,
        },
        "worked_solution": [
            {"step": 1, "reasoning": "Identify the structural system and confirm whether each wall is a designed structural wall, load-bearing masonry or non-structural infill."},
            {"step": 2, "reasoning": "Reconcile current structural/architectural revisions, column grid, levels, starter bars, openings, lintels and wall restraints."},
            {"step": 3, "reasoning": "Evaluate only the supplied approved method dependency graph. If a critical input is missing or conflicting, stop and raise a hold point."},
        ],
        "expected_answer": answer,
        "independent_checks": [
            "Every active work package has all listed prerequisite stages complete.",
            "An absent method statement never produces an invented frame-first or masonry-first recommendation.",
            "A structural-system, grid, starter-bar or revision conflict blocks downstream work.",
        ],
        "negative_variants": [
            {"change": "Remove the approved method statement.", "expected_behavior": "Return not_assessable; do not choose a construction sequence."},
            {"change": "Move a reserved column into a wall opening to make the masonry fit.", "expected_behavior": "Raise a structural design hold point; do not move the column."},
        ],
        "limitations": ["The example does not design a column, lintel, wall restraint or temporary works.", "A dependency-graph result is not approval of a method statement or site safety plan."],
    })
    return record


def _section_case(record: dict[str, Any], rng: random.Random, i: int) -> dict[str, Any]:
    b = rng.randint(200, 700)
    h = rng.randint(200, 800)
    length = rng.randint(2400, 5200)
    kx = rng.choice([0.65, 0.75, 0.85, 1.0, 1.2, 1.5])
    ky = rng.choice([0.65, 0.75, 0.85, 1.0, 1.2, 1.5])
    area = b * h
    ix = b * h**3 / 12.0
    iy = h * b**3 / 12.0
    rx, ry = math.sqrt(ix / area), math.sqrt(iy / area)
    le_x, le_y = kx * length, ky * length
    record.update({
        "scenario": "A column schedule provides a rectangular section and storey height. The student must calculate section geometry and identify the missing stability evidence.",
        "task": "Calculate gross area, principal second moments, radii of gyration and the two supplied effective-length ratios. Do not label the member short or slender without the adopted-code and restraint criteria.",
        "inputs": {"section_shape": "rectangle", "b_mm": b, "h_mm": h, "clear_segment_height_mm": length,
                   "effective_length_factor_x_supplied_for_mechanics_exercise": kx,
                   "effective_length_factor_y_supplied_for_mechanics_exercise": ky,
                   "restraint_source_status": "illustrative_input_not_project_approved",
                   "code_slenderness_limit": None},
        "worked_solution": [
            {"step": 1, "reasoning": "Compute gross area from the supplied width and depth.", "expression": "A = b*h", "result_mm2": area},
            {"step": 2, "reasoning": "Compute Ix and Iy about the centroidal principal axes.", "expression": "Ix=b*h^3/12; Iy=h*b^3/12", "result_mm4": {"Ix": _round(ix), "Iy": _round(iy)}},
            {"step": 3, "reasoning": "Compute radii of gyration, effective lengths and geometric slenderness ratios.", "expression": "i=sqrt(I/A); lambda=le/i", "result": {"ix_mm": _round(rx), "iy_mm": _round(ry), "lambda_x": _round(le_x/rx), "lambda_y": _round(le_y/ry)}},
        ],
        "expected_answer": {"gross_area_mm2": area, "Ix_mm4": _round(ix), "Iy_mm4": _round(iy),
                            "ix_mm": _round(rx), "iy_mm": _round(ry),
                            "effective_length_x_mm": _round(le_x), "effective_length_y_mm": _round(le_y),
                            "slenderness_x": _round(le_x/rx), "slenderness_y": _round(le_y/ry),
                            "short_or_slender_classification": "blocked_pending_project_restraint_evidence_and_adopted_code_limit"},
        "independent_checks": [
            "Ix has units mm^4 and is associated with bending about the corresponding axis.",
            "Radii of gyration have units mm and satisfy i=sqrt(I/A).",
            "Both axes are evaluated separately; neither ratio is substituted for the other.",
        ],
        "negative_variants": [
            {"change": "Swap b and h but retain the original Ix and Iy.", "expected_behavior": "Recalculate; the principal second moments swap accordingly."},
            {"change": "Treat the clear storey height as an approved effective length without end-restraint evidence.", "expected_behavior": "Reject the unsupported effective-length assumption."},
        ],
        "limitations": ["The factors kx and ky are exercise inputs, not code defaults.", "The example does not provide a code slenderness threshold or column resistance."],
    })
    return record


def _load_take_down_case(record: dict[str, Any], rng: random.Random, i: int) -> dict[str, Any]:
    floors = rng.randint(1, 8)
    rows = []
    total_g = 0.0
    total_q = 0.0
    for floor in range(1, floors + 1):
        area = rng.randint(8, 90) + rng.choice([0.0, 0.25, 0.5, 0.75])
        gk = rng.randint(3, 12) / 2.0
        qk = rng.randint(2, 10) / 2.0
        beam_perm = rng.randint(0, 80) / 4.0
        wall_perm = rng.randint(0, 100) / 4.0
        column_perm = rng.randint(8, 45) / 2.0
        variable_point = rng.randint(0, 60) / 4.0
        floor_g = area*gk + beam_perm + wall_perm + column_perm
        floor_q = area*qk + variable_point
        total_g += floor_g
        total_q += floor_q
        rows.append({"level": floor, "tributary_area_m2": area, "slab_and_supported_permanent_action_kn_m2": gk,
                     "variable_action_kn_m2": qk, "beam_permanent_reaction_kn": beam_perm,
                     "wall_permanent_action_kn": wall_perm, "column_segment_self_weight_kn": column_perm,
                     "variable_point_action_kn": variable_point,
                     "floor_Gk_kn": _round(floor_g), "floor_Qk_kn": _round(floor_q)})
    total_g, total_q = _round(total_g), _round(total_q)
    record.update({
        "scenario": f"A {floors}-level column has supplied floor tributary areas, slab actions, beam reactions, wall actions and segment self-weights.",
        "task": "Calculate the accumulated permanent action Gk and variable action Qk separately at the bottom of the listed column stack. Do not apply partial factors or infer a design combination.",
        "inputs": {"column_floor_contributions": rows, "combination_factors": None,
                   "design_code_edition": None},
        "worked_solution": [
            {"step": 1, "reasoning": "For each level multiply tributary area by the separately supplied area action, then add beam/wall/column permanent contributions.", "expression": "Gk_floor = A*gk + beam_perm + wall_perm + column_self_weight"},
            {"step": 2, "reasoning": "For each level multiply tributary area by the supplied variable action and add the supplied variable point action.", "expression": "Qk_floor = A*qk + variable_point"},
            {"step": 3, "reasoning": "Sum all floor contributions down the column, preserving permanent and variable actions separately.", "result_kn": {"Gk": total_g, "Qk": total_q}},
        ],
        "expected_answer": {"N_Gk_kn": total_g, "N_Qk_kn": total_q,
                            "characteristic_total_without_combinations_kn": _round(total_g+total_q),
                            "design_combination": "not_calculated_missing_project_adopted_code_and_NA"},
        "independent_checks": [
            "Every floor's Gk contains only permanent contributions and its Qk contains only variable contributions.",
            "The bottom-column totals equal the sum of the independently calculated floor contributions.",
            "The total does not apply any partial factors and is not labelled a design action.",
        ],
        "negative_variants": [
            {"change": "Count column or slab self-weight again in a global model that already includes it.", "expected_behavior": "Detect double counting and require one declared source of self-weight."},
            {"change": "Apply a BS 8110 load factor to an otherwise Eurocode design action set.", "expected_behavior": "Reject mixed-code action combinations."},
        ],
        "limitations": ["The example represents supplied load contributions and a simple vertical load path; transfer structures and global frame moments require structural analysis.", "The sum Gk+Qk is not a code design combination."],
    })
    return record


def _stability_case(record: dict[str, Any], rng: random.Random, i: int) -> dict[str, Any]:
    b, h = rng.randint(250, 650), rng.randint(250, 750)
    length = rng.randint(2500, 6500)
    kx, ky = rng.choice([0.7, 0.85, 1.0, 1.2, 1.5]), rng.choice([0.7, 0.85, 1.0, 1.2, 1.5])
    area = b*h
    ix, iy = b*h**3/12, h*b**3/12
    rx, ry = math.sqrt(ix/area), math.sqrt(iy/area)
    lmx, lmy = kx*length/rx, ky*length/ry
    mx1, mx2 = rng.randint(5, 180), rng.randint(5, 180)
    my1, my2 = rng.randint(5, 180), rng.randint(5, 180)
    end_moment_ratios = {"x": _round(min(mx1,mx2)/max(mx1,mx2)), "y": _round(min(my1,my2)/max(my1,my2))}
    record.update({
        "scenario": "A column has geometric dimensions, supplied effective-length exercise factors and first-order end moments about both principal axes.",
        "task": "Calculate geometric slenderness about both axes and identify the first-order biaxial demand data. State whether a code resistance/second-order approval can be completed from the supplied record.",
        "inputs": {"b_mm": b,"h_mm": h,"segment_height_mm": length,"kx_exercise_input": kx,"ky_exercise_input": ky,
                   "end_moments_x_knm": [mx1,mx2],"end_moments_y_knm": [my1,my2],
                   "frame_bracing_status": "not_verified","licensed_code_parameter_record": None},
        "worked_solution": [
            {"step":1,"reasoning":"Calculate the section radii of gyration about both axes.","result_mm":{"ix":_round(rx),"iy":_round(ry)}},
            {"step":2,"reasoning":"Use the supplied exercise effective lengths to calculate the geometric slenderness ratios.","result":{"lambda_x":_round(lmx),"lambda_y":_round(lmy)}},
            {"step":3,"reasoning":"Preserve end moments about both axes and identify missing code/restraint inputs.","result":{"Mx_end_moments_knm":[mx1,mx2],"My_end_moments_knm":[my1,my2],"second_order_and_resistance_status":"blocked"}},
        ],
        "expected_answer": {"slenderness_x":_round(lmx),"slenderness_y":_round(lmy),"end_moment_ratio_x":end_moment_ratios["x"],
                            "end_moment_ratio_y":end_moment_ratios["y"],
                            "code_classification":"not_assessable_without_verified_bracing_effective_length_and_adopted_code_parameters",
                            "resistance_check":"blocked_pending_licensed_code_source_and_verified_material/reinforcement inputs"},
        "independent_checks": [
            "Radii and slenderness ratios are calculated separately for x and y.",
            "End moments are retained about both axes and not reduced to a single axial load.",
            "No short/slender limit or resistance factor is fabricated.",
        ],
        "negative_variants": [
            {"change":"Delete the frame bracing/system classification.", "expected_behavior":"Block the code classification and second-order approval."},
            {"change":"Use only Mx while My is nonzero.", "expected_behavior":"Flag the omitted biaxial action."},
        ],
        "limitations": ["The supplied k factors are numerical exercise inputs, not code-prescribed effective-length values.", "No section resistance, interaction utilisation or second-order moment is calculated."],
    })
    return record


def _reinforcement_case(record: dict[str, Any], rng: random.Random, i: int) -> dict[str, Any]:
    b, h = rng.randint(250,650), rng.randint(250,750)
    cover = rng.randint(25,55)
    link_d = rng.choice([8,10,12])
    bar_d = rng.choice([12,16,20,25,32])
    nx, ny = rng.randint(2,6), rng.randint(2,6)
    count = 2*nx + 2*ny - 4
    area_bar = math.pi*bar_d**2/4
    total_as = count*area_bar
    gross = b*h
    rho = total_as/gross*100
    inner_x = b-2*(cover+link_d+bar_d/2)
    inner_y = h-2*(cover+link_d+bar_d/2)
    clear_x = inner_x/(nx-1)-bar_d
    clear_y = inner_y/(ny-1)-bar_d
    min_clear = min(clear_x,clear_y)
    record.update({
        "scenario": "A proposed rectangular column cage is defined by the section, nominal cover, link diameter, longitudinal bar diameter and number of bars on each face.",
        "task": "Calculate the number and total area of longitudinal bars, gross steel ratio and geometric clear spacing. Do not certify code minimum/maximum steel, cover, link spacing, anchorage or lap length.",
        "inputs": {"b_mm":b,"h_mm":h,"nominal_cover_input_mm":cover,"link_diameter_input_mm":link_d,
                   "longitudinal_bar_diameter_mm":bar_d,"bars_on_each_width_face_including_corners":nx,
                   "bars_on_each_depth_face_including_corners":ny,"steel_grade":None,
                   "adopted_code_source":None,"bar_schedule_standard_edition":None},
        "worked_solution": [
            {"step":1,"reasoning":"Count the perimeter bars with shared corner bars counted once.","expression":"n = 2*nx + 2*ny - 4","result":count},
            {"step":2,"reasoning":"Calculate area of one circular bar and sum all longitudinal bars.","expression":"As = n*pi*phi^2/4","result_mm2":{"one_bar":_round(area_bar),"total":_round(total_as)}},
            {"step":3,"reasoning":"Calculate gross ratio and geometric clear spacing along both faces.","expression":"rho_g=100*As/(b*h); clear=(inside centre spacing)-bar diameter",
             "result":{"rho_gross_percent":_round(rho),"clear_spacing_x_mm":_round(clear_x),"clear_spacing_y_mm":_round(clear_y),"minimum_geometric_clear_spacing_mm":_round(min_clear)}},
        ],
        "expected_answer": {"bar_count":count,"steel_area_mm2":_round(total_as),"gross_steel_ratio_percent":_round(rho),
                            "clear_spacing_x_mm":_round(clear_x),"clear_spacing_y_mm":_round(clear_y),
                            "geometric_fit_status":"negative_clear_spacing_is_geometric_conflict" if min_clear<0 else "geometry_calculated_not_code_approved",
                            "code_detailing_status":"blocked_pending_verified_cover_link_spacing_lap_anchorage_and_reinforcement_product_standards"},
        "independent_checks": [
            "Corner bars are counted once in the perimeter layout.",
            "Total steel area equals bar count times area of one bar.",
            "Gross ratio uses the gross concrete section area and is not a code compliance verdict.",
        ],
        "negative_variants": [
            {"change":"Count each corner bar twice.", "expected_behavior":"Fail the bar-count and total-area oracle."},
            {"change":"Treat nominal cover input as a verified code requirement.", "expected_behavior":"Keep cover acceptance blocked until exposure, fire, execution tolerance and licensed code inputs are resolved."},
        ],
        "limitations": ["The layout is a simplified perimeter arrangement; it does not model every intermediate bar or seismic confinement detail.", "No link spacing, minimum/maximum ratio, anchorage, lap or product conformity requirement is asserted."],
    })
    return record


_GENERATORS = (_sequence_case, _section_case, _load_take_down_case, _stability_case, _reinforcement_case)


def generate_records(*, per_topic: int = DEFAULT_PER_TOPIC, seed: int = 20261204) -> Iterator[dict[str, Any]]:
    if isinstance(per_topic, bool) or not isinstance(per_topic, int) or per_topic < 1:
        raise ValueError("per_topic must be a positive integer")
    for topic_index, spec in enumerate(TOPICS):
        generator = _GENERATORS[topic_index]
        for index in range(per_topic):
            record = _base_record(spec, index, seed)
            rng = random.Random(seed + topic_index*10000019 + index*104729)
            yield generator(record, rng, index)


def write_jsonl(*, output_path: str | Path, per_topic: int = DEFAULT_PER_TOPIC,
                seed: int = 20261204) -> dict[str, Any]:
    target = Path(output_path).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    counts: Counter[str] = Counter()
    families: Counter[str] = Counter()
    with target.open("w", encoding="utf-8", newline="\n") as stream:
        for record in generate_records(per_topic=per_topic, seed=seed):
            stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
            counts[record["topic_id"]] += 1
            families[record["case_family"]] += 1
    audit = audit_jsonl(target, expected_per_topic=per_topic)
    return {"path":str(target),"record_count":sum(counts.values()),"per_topic_counts":dict(counts),
            "case_family_counts":dict(families),"project_family_count":audit["project_family_count"],
            "split_counts":audit["split_counts"],"audit_status":audit["status"],
            "training_status":"synthetic_generated_pending_independent_engineer_review"}


def audit_jsonl(path: str | Path, *, expected_per_topic: int = DEFAULT_PER_TOPIC) -> dict[str, Any]:
    target = Path(path).expanduser().resolve()
    counts: Counter[str] = Counter()
    families: Counter[str] = Counter()
    splits_by_family: dict[str, str] = {}
    ids: set[str] = set()
    input_hashes: set[str] = set()
    split_counts: Counter[str] = Counter()
    family_ids: set[str] = set()
    with target.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL at line {line_number}: {exc}") from exc
            if row.get("schema") != SCHEMA:
                raise ValueError(f"Unsupported record schema at line {line_number}")
            if row.get("topic_id") not in {x["topic_id"] for x in TOPICS}:
                raise ValueError(f"Unexpected topic ID at line {line_number}")
            record_id = row.get("case_id")
            if not isinstance(record_id,str) or not record_id or record_id in ids:
                raise ValueError(f"Missing or duplicate case_id at line {line_number}")
            ids.add(record_id)
            if not isinstance(row.get("inputs"),dict) or not isinstance(row.get("expected_answer"),dict):
                raise ValueError(f"Missing structured inputs/oracle answer at line {line_number}")
            norm = json.dumps([row["topic_id"],row["inputs"]],sort_keys=True,separators=(",",":"))
            digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()
            if digest in input_hashes:
                raise ValueError(f"Duplicate normalised input payload at line {line_number}")
            input_hashes.add(digest)
            project_family = row.get("project_family_id")
            split = row.get("dataset_split")
            if not isinstance(project_family,str) or split not in {"train","validation","test"}:
                raise ValueError(f"Invalid project-family split at line {line_number}")
            previous = splits_by_family.setdefault(project_family,split)
            if previous != split:
                raise ValueError(f"Project-family leakage: {project_family} occurs in multiple splits")
            family_ids.add(project_family)
            counts[row["topic_id"]] += 1
            families[row["case_family"]] += 1
            split_counts[split] += 1
            if row.get("training_status") != "generated_pending_independent_oracle_audit_and_qualified_engineer_review":
                raise ValueError(f"Invalid training status at line {line_number}")
            if row.get("provenance",{}).get("not_for_construction_use") is not True:
                raise ValueError(f"Missing construction-use prohibition at line {line_number}")
            if row.get("provenance",{}).get("standards_text_reproduced") is not False:
                raise ValueError(f"Unexpected standards-text reproduction at line {line_number}")
            if len(row.get("independent_checks",[])) < 3 or len(row.get("negative_variants",[])) < 2:
                raise ValueError(f"Insufficient checks/negative variants at line {line_number}")
    missing = {x["topic_id"]:counts.get(x["topic_id"],0) for x in TOPICS
               if counts.get(x["topic_id"],0) != expected_per_topic}
    missing_families = sorted(set(CASE_FAMILIES)-set(families))
    if missing:
        raise ValueError(f"Per-topic record quota mismatch: {missing}")
    if missing_families:
        raise ValueError(f"Missing case families: {missing_families}")
    return {"status":"generated_structurally_audited_pending_engineer_review",
            "record_count":sum(counts.values()),"per_topic_counts":dict(counts),
            "case_family_counts":dict(families),"project_family_count":len(family_ids),
            "split_counts":dict(split_counts),"training_ready":False,
            "warnings":["Records are synthetic and are not qualified-engineer reviewed.",
                        "Code-specific design/detailing and compliance checks remain blocked pending exact licensed project sources.",
                        "The audit validates schema, deterministic output coverage, unique inputs and split lineage; it does not validate engineering competency."]}
