"""Second superstructure teaching wave with independent mechanics oracles.

Mechanics cases are educational and are not code design approvals. Code-dependent
RC design topics deliberately abstain until a project-specific licensed standard
and exact clause bindings are verified by ASTER's code-governance gate.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from collections import Counter
from pathlib import Path
from typing import Any, Iterator, Mapping

from .code_governance import evaluate_code_gate
from .support_boundary_conditions import resolve_support

SCHEMA = "aster.superstructure.wave2.training-case.v1"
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
    {"topic_id":"boundary-conditions","lesson_id":"TOPIC-boundary-conditions",
     "title":"Support restraints, fixed ends and member-end idealisation","kind":"mechanics"},
    {"topic_id":"statics-equilibrium","lesson_id":"AN-01-equilibrium",
     "title":"Beam equilibrium and support reactions","kind":"mechanics"},
    {"topic_id":"analysis-envelope","lesson_id":"AN-02-diagrams",
     "title":"Beam shear-force and bending-moment diagrams","kind":"mechanics"},
    {"topic_id":"shear-moment-relations","lesson_id":"AN-02-diagrams",
     "title":"Load, shear and bending-moment relationships for cantilevers","kind":"mechanics"},
    {"topic_id":"serviceability-analysis","lesson_id":"AN-03-deflection",
     "title":"Beam elastic deflection and rotation under a uniform load","kind":"mechanics"},
    {"topic_id":"2d-frame-analysis","lesson_id":"AN-06-three-moment",
     "title":"Two-span continuous-beam compatibility and support moments","kind":"mechanics"},
    {"topic_id":"rc-beam-flexure","lesson_id":"BM-05-flexure",
     "title":"Reinforced-concrete beam flexural resistance and bar selection","kind":"code_dependent"},
    {"topic_id":"rc-beam-shear-links","lesson_id":"BM-06-shear-torsion",
     "title":"Reinforced-concrete beam shear resistance and links","kind":"code_dependent"},
    {"topic_id":"rc-beam-torsion","lesson_id":"BM-06-shear-torsion",
     "title":"Reinforced-concrete beam torsion and combined actions","kind":"code_dependent"},
    {"topic_id":"rc-slab-flexure","lesson_id":"SL-09-flexure",
     "title":"Reinforced-concrete slab flexural design","kind":"code_dependent"},
    {"topic_id":"rc-slab-shear-punching","lesson_id":"SL-10-shear-punching",
     "title":"Slab one-way shear and punching resistance","kind":"code_dependent"},
    {"topic_id":"rc-joints-seismic","lesson_id":"CL-10-walls-joints",
     "title":"Beam-column joints and seismic detailing","kind":"code_dependent"},
    {"topic_id":"rc-detailing-congestion","lesson_id":"DT-01-detail-rules",
     "title":"Reinforcement detailing, clear spacing and congestion","kind":"code_dependent"},
)

REQUIRED_STANDARDS_BY_TOPIC = {
    "rc-beam-flexure": ["project-adopted basis of design", "project-adopted actions standard", "project-adopted concrete design standard"],
    "rc-beam-shear-links": ["project-adopted concrete design standard", "project-adopted reinforcement product and detailing standards"],
    "rc-beam-torsion": ["project-adopted basis of design", "project-adopted concrete design standard"],
    "rc-slab-flexure": ["project-adopted basis of design", "project-adopted actions standard", "project-adopted concrete design standard"],
    "rc-slab-shear-punching": ["project-adopted concrete design standard", "project-adopted supporting detailing standards"],
    "rc-joints-seismic": ["project-adopted concrete design standard", "project-adopted seismic standard where applicable", "project national parameters"],
    "rc-detailing-congestion": ["project-adopted concrete design standard", "reinforcement product standard", "reinforcement scheduling/detailing standard"],
}

def _split(family: int) -> str:
    bucket = family % 10
    return "train" if bucket < 8 else "validation" if bucket == 8 else "test"


def _round(x: float) -> float:
    return round(float(x), 8)


def _seeded(topic_index: int, index: int, seed: int) -> random.Random:
    return random.Random(seed + topic_index * 10000019 + index * 104729)


def _base(spec: Mapping[str, str], topic_index: int, index: int, seed: int) -> dict[str, Any]:
    family = (index * 37) % 250
    case_id = f"SUP2-{spec['topic_id']}-{index + 1:05d}"
    record = {
        "schema": SCHEMA,
        "case_id": case_id,
        "topic_id": spec["topic_id"],
        "lesson_id": spec["lesson_id"],
        "topic_title": spec["title"],
        "case_family": CASE_FAMILIES[index % len(CASE_FAMILIES)],
        "project_family_id": f"ASTER-SYNTH-SUP2-{family:03d}",
        "dataset_split": _split(family),
        "scenario_seed": seed,
        "scenario": "",
        "task": "",
        "inputs": {},
        "worked_solution": [],
        "expected_answer": {},
        "independent_checks": [],
        "negative_variants": [],
        "standards_scope": spec["kind"],
        "code_compliance_status": "not_a_code_design_check" if spec["kind"] == "mechanics" else "blocked_pending_project_code_source_and_clause_review",
        "provenance": {
            "data_origin": "synthetic_educational",
            "review_status": "requires_qualified_domain_review",
            "not_for_construction_use": True,
            "standards_text_reproduced": False,
            "project_family_split_rule": "all variants of one synthetic project family stay in one split",
            "source_status": "mechanics_oracle_not_code_approval" if spec["kind"] == "mechanics" else "no_project_licensed_code_source_was_supplied_to_this_generator",
        },
        "training_status": "generated_pending_independent_oracle_audit_and_qualified_engineer_review",
    }
    digest = hashlib.sha256(
        f"{case_id}|{seed}|{record['project_family_id']}".encode("utf-8")
    ).hexdigest()
    record["record_fingerprint"] = digest
    return record


def _support_case(r: dict[str, Any], rng: random.Random, i: int) -> None:
    kinds = ("fixed", "pinned", "roller_free_x", "roller_free_y", "free")
    kind = kinds[i % len(kinds)]
    raw = {
        "support_id": f"SUP-{i:05d}",
        "support_type": kind,
        "basis": {
            "basis_type": "explicit_problem_statement",
            "explicit_statement": f"Assume an idealised {kind} support for this mechanics exercise.",
            "not_for_project_use": True,
        },
    }
    resolved = resolve_support(raw, context="teaching")
    r["scenario"] = "A two-dimensional beam model has an explicitly stated idealised end support."
    r["task"] = "Map the idealised support into global ux, uy and rz degrees of freedom. State whether rotation is prevented."
    r["inputs"] = {"support": raw, "global_dof_convention": ["ux", "uy", "rz"]}
    r["worked_solution"] = [
        {"step":1,"reasoning":"Read the support idealisation from the problem statement; do not infer it from an unverified sketch."},
        {"step":2,"reasoning":"Apply the restraint mapping for the two-dimensional teaching model.","result":resolved["restraints"]},
        {"step":3,"reasoning":"A restrained rz degree of freedom means zero rotation in the idealised model; it does not prove that a real detail is fixed."},
    ]
    r["expected_answer"] = {"status":"mechanics_idealisation_resolved","support_type":kind,
                            "restraints":resolved["restraints"],"rotation":resolved["rotation"],
                            "project_use":False}
    r["independent_checks"] = [
        "A fixed support restrains ux, uy and rz; its idealised rotation is zero.",
        "A pinned support restrains translations but permits rz rotation.",
        "The exercise is not project evidence and does not establish a real connection's stiffness."
    ]
    r["negative_variants"] = [
        {"change":"Use a teaching-only assumed support as a project boundary condition.","expected_behavior":"Reject project use; require verified drawing/model/engineer evidence."},
        {"change":"Replace the fixed end with a pin while keeping rz restrained.","expected_behavior":"Detect the incompatible restraint mapping."}
    ]


def _simple_beam_case(r: dict[str, Any], rng: random.Random, i: int) -> None:
    L = rng.randint(3000, 12000)
    w = rng.randint(2, 35) / 2
    P = rng.randint(5, 120)
    a = round(L * rng.randint(20, 80) / 100, 3)
    RA = w * L / 2000 + P * (L-a) / L
    RB = w * L / 2000 + P * a / L
    r["scenario"] = "A simply supported beam carries a full-span uniform load and one vertical point load."
    r["task"] = "Calculate the vertical reactions from static equilibrium. Do not apply code load factors or treat the educational loads as a project design combination."
    r["inputs"] = {"span_mm":L,"uniform_load_kn_per_m":w,"point_load_kn":P,"point_load_distance_from_left_mm":a,
                   "support_idealisation":"left and right vertical reactions; pin/roller model explicitly stated"}
    r["worked_solution"] = [
        {"step":1,"reasoning":"Convert the uniform load to its total resultant and locate it at midspan.","result":{"W_kn":_round(w*L/1000),"centroid_mm":L/2}},
        {"step":2,"reasoning":"Take moments about the left support to calculate the right reaction.","expression":"RB*L = (w*L/1000)*(L/2) + P*a","result_kn":_round(RB)},
        {"step":3,"reasoning":"Apply vertical equilibrium to calculate the left reaction.","expression":"RA + RB = w*L/1000 + P","result_kn":_round(RA)}
    ]
    r["expected_answer"]={"status":"mechanics_equilibrium_solved","RA_kn":_round(RA),"RB_kn":_round(RB),
                          "total_vertical_load_kn":_round(w*L/1000+P)}
    r["independent_checks"]=["RA + RB equals the total applied vertical load.",
       "Taking moments about either support returns the same reactions.","No code load factors or resistance checks were applied."]
    r["negative_variants"]=[{"change":"Move the point load but keep the original reactions.","expected_behavior":"Recalculate both reactions from moment equilibrium."},
       {"change":"Use millimetres as metres without conversion.","expected_behavior":"Fail dimensional/unit checks."}]


def _sfd_bmd_case(r: dict[str, Any], rng: random.Random, i: int) -> None:
    L = rng.randint(4000, 10000)
    w = rng.randint(2, 24) / 2
    P = rng.randint(10, 90)
    a = round(L * rng.randint(25, 75) / 100, 3)
    total_w = w * L / 1000
    RA = (total_w * (L/2) + P*(L-a)) / L
    stations = [0, round(L*.25,3), round(L*.5,3), round(L*.75,3), L]
    rows=[]
    for x in stations:
        V = RA - w*x/1000 - (P if x >= a else 0)
        M = RA*x/1000 - w*x*x/2000000 - (P*(x-a)/1000 if x >= a else 0)
        rows.append({"x_mm":x,"shear_kn":_round(V),"moment_kn_m":_round(M)})
    RB = total_w + P - RA
    r["scenario"] = "A simply supported beam has a uniform load and an eccentric point load. The task is to construct signed shear and moment ordinates."
    r["task"] = "Compute reactions and shear/moment ordinates at the supplied stations using the declared sign convention. This is a mechanics exercise, not a code design envelope."
    r["inputs"]={"span_mm":L,"uniform_load_kn_per_m":w,"point_load_kn":P,"point_load_distance_from_left_mm":a,
                 "stations_mm":stations,"sign_convention":"positive sagging moment; positive shear follows the left-face convention"}
    r["worked_solution"]=[
      {"step":1,"reasoning":"Find support reactions using global equilibrium.","result":{"RA_kn":_round(RA),"RB_kn":_round(RB)}},
      {"step":2,"reasoning":"At each station subtract the distributed load accumulated from the left reaction; include the point load only after its position."},
      {"step":3,"reasoning":"Take moments of the loads to the left of each station and retain the point-load lever arm only when x is beyond the load.","result":rows}
    ]
    r["expected_answer"]={"status":"mechanics_diagram_ordinates_solved","RA_kn":_round(RA),"RB_kn":_round(RB),"ordinates":rows}
    r["independent_checks"]=["The shear jump at the point load equals its magnitude.","The bending moment is continuous at an ordinary point force.","The end moments at ideal simple supports are zero within rounding tolerance."]
    r["negative_variants"]=[{"change":"Include the point load before its location.","expected_behavior":"Detect incorrect shear and moment ordinates."},
       {"change":"Change the moment sign convention without changing the reported signs.","expected_behavior":"Reject inconsistent sign convention."}]


def _cantilever_case(r: dict[str, Any], rng: random.Random, i: int) -> None:
    L = rng.randint(2500, 8000)
    w = rng.randint(2, 25) / 2
    P = rng.randint(5, 70)
    a = round(L*rng.randint(35,100)/100,3)
    V = w*L/1000 + P
    M = w*L*L/2000000 + P*a/1000
    r["scenario"]="A cantilever has a full-length uniform downward load and a point load measured from its fixed support."
    r["task"]="Calculate the fixed-support shear and moment by equilibrium and identify the zero-rotation boundary condition."
    r["inputs"]={"length_mm":L,"uniform_load_kn_per_m":w,"point_load_kn":P,"point_load_distance_from_fixed_end_mm":a,
                 "fixed_end_idealisation":{"ux":True,"uy":True,"rz":True}}
    r["worked_solution"]=[
      {"step":1,"reasoning":"Replace the uniform load by its resultant at half the cantilever length.","result_kn":_round(w*L/1000)},
      {"step":2,"reasoning":"Sum vertical forces to find the fixed-end shear reaction.","expression":"V = wL + P","result_kn":_round(V)},
      {"step":3,"reasoning":"Take moments about the fixed end.","expression":"M = wL^2/2 + P*a","result_kn_m":_round(M)},
      {"step":4,"reasoning":"The ideal fixed end has zero rotation because rz is restrained."}
    ]
    r["expected_answer"]={"status":"mechanics_equilibrium_solved","fixed_end_vertical_reaction_kn":_round(V),
                          "fixed_end_moment_kn_m":_round(M),"fixed_end_rotation":"zero_in_idealised_model"}
    r["independent_checks"]=["Moment units are kN m after converting millimetres to metres.",
       "The reaction moment balances the moments of both applied loads.","This idealisation does not prove a real support connection is fixed."]
    r["negative_variants"]=[{"change":"Treat the point load distance from the free end as distance from the fixed end.","expected_behavior":"Reject and recalculate the lever arm."},
       {"change":"Allow rotation at the fixed node.","expected_behavior":"Flag conflict with the declared fixed idealisation."}]


def _fixed_fixed_case(r: dict[str, Any], rng: random.Random, i: int) -> None:
    L = rng.randint(3000,8000)
    w = rng.randint(2,20)/2
    E = rng.randint(25,35)*1000
    I = rng.randint(3,18)*100000000
    end_m = w*L*L/12000000
    mid_m = w*L*L/24000000
    reaction = w*L/2000
    delta = w*L**4/(384*E*I)
    r["scenario"]="A prismatic Euler-Bernoulli beam is explicitly fixed at both ends and carries a full-span uniform load."
    r["task"]="Calculate the idealised end moments, vertical reactions, midspan sagging moment and maximum elastic deflection. Confirm the end rotations are zero."
    r["inputs"]={"span_mm":L,"uniform_load_kn_per_m":w,"E_n_per_mm2":E,"I_mm4":I,
                 "left_end":{"ux":True,"uy":True,"rz":True},"right_end":{"ux":True,"uy":True,"rz":True},
                 "model_scope":"linear_elastic_Euler_Bernoulli_prismatic_beam_small_displacement"}
    r["worked_solution"]=[
      {"step":1,"reasoning":"The stated end restraints impose zero rotation at both ends in this idealised model."},
      {"step":2,"reasoning":"Use the closed-form fixed-fixed uniform-load mechanics reference for the ideal prismatic beam.","result":{"hogging_end_moment_kn_m":_round(end_m),"support_reaction_kn":_round(reaction),"midspan_sagging_moment_kn_m":_round(mid_m)}},
      {"step":3,"reasoning":"Convert the distributed load into N/mm and apply the elastic deflection reference.","expression":"delta_max = w*L^4/(384*E*I)","result_mm":_round(delta)}
    ]
    r["expected_answer"]={"status":"mechanics_closed_form_solved","left_end_rotation_rad":0.0,"right_end_rotation_rad":0.0,
       "hogging_end_moment_kn_m":_round(end_m),"midspan_sagging_moment_kn_m":_round(mid_m),
       "left_reaction_kn":_round(reaction),"right_reaction_kn":_round(reaction),"maximum_midspan_deflection_mm":_round(delta)}
    r["independent_checks"]=["End rotations are identically zero for both fully restrained idealised ends.",
       "Vertical reactions sum to the applied uniform load.","Closed-form deflection assumes prismatic EI, linear elasticity and small displacement."]
    r["negative_variants"]=[{"change":"Release rotation at one end but retain fixed-fixed closed-form results.","expected_behavior":"Reject the incompatible boundary conditions and recompute."},
       {"change":"Use E in GPa without converting it to N/mm2.","expected_behavior":"Fail dimensional and deflection cross-checks."}]


def _continuous_beam_case(r: dict[str, Any], rng: random.Random, i: int) -> None:
    L=rng.randint(3500,7500)
    w=rng.randint(2,16)/2
    end_reaction=3*w*L/8000
    centre_reaction=5*w*L/4000
    support_moment=-w*L*L/8000000
    r["scenario"]="A two-span continuous prismatic beam has two equal spans and a uniform load on both spans. The outer supports are simple; the internal support is continuous."
    r["task"]="Use the classical symmetric two-equal-span elastic reference to report the internal support moment and support reactions. This is not a code load combination or member design."
    r["inputs"]={"span_each_mm":L,"uniform_load_each_span_kn_per_m":w,
      "outer_support_idealisation":"simple_vertical_support","internal_support_idealisation":"continuous_rotation_compatibility",
      "equal_span_and_EI_assumption":True}
    r["worked_solution"]=[
      {"step":1,"reasoning":"Apply symmetry and the equal-span, constant-EI compatibility solution."},
      {"step":2,"reasoning":"The internal support develops a hogging moment; both outer support moments are zero.","expression":"M_internal = -w*L^2/8","result_kn_m":_round(support_moment)},
      {"step":3,"reasoning":"Use equilibrium of each span and symmetry to recover the reactions.","result":{"each_outer_support_kn":_round(end_reaction),"internal_support_total_kn":_round(centre_reaction)}}
    ]
    r["expected_answer"]={"status":"mechanics_reference_solved","internal_support_moment_kn_m":_round(support_moment),
       "left_outer_reaction_kn":_round(end_reaction),"internal_support_reaction_kn":_round(centre_reaction),
       "right_outer_reaction_kn":_round(end_reaction),"outer_support_moments_kn_m":[0.0,0.0]}
    r["independent_checks"]=["The three vertical reactions sum to twice the uniform load on one span.",
       "The solution is symmetric under equal-span and equal-load assumptions.",
       "The internal support moment is hogging under the stated sagging-positive sign convention."]
    r["negative_variants"]=[{"change":"Use unequal span lengths or unequal loads but retain the symmetric formula.","expected_behavior":"Reject the symmetry shortcut and require a general continuous-beam analysis."},
       {"change":"Replace the continuous internal support by a hinge.","expected_behavior":"Do not retain the continuous-beam internal support moment."}]


def _code_abstention_case(r: dict[str, Any], rng: random.Random, i: int) -> None:
    topic=r["topic_id"]
    checks={
      "rc-beam-flexure":["rc_beam_flexural_resistance","rc_beam_reinforcement_selection"],
      "rc-beam-shear-links":["rc_beam_shear_resistance","rc_beam_link_design_and_spacing"],
      "rc-beam-torsion":["rc_beam_torsion_resistance","rc_beam_combined_action_interaction"],
      "rc-slab-flexure":["rc_slab_flexural_resistance","rc_slab_reinforcement_selection"],
      "rc-slab-shear-punching":["rc_slab_one_way_shear","rc_slab_punching_shear"],
      "rc-joints-seismic":["rc_beam_column_joint_design","rc_seismic_detailing_when_applicable"],
      "rc-detailing-congestion":["rc_reinforcement_clear_spacing","rc_anchorage_lap_cover_detailing"],
    }[topic]
    n=rng.randint(1,7)
    missing_modes=[
      "project jurisdiction and approving authority are not supplied",
      "exact adopted code edition and amendment register are absent",
      "applicable National Annex/NDP or authority disposition is missing",
      "licensed source copy and source fingerprint are not verified",
      "exact clause/table binding has not been independently checked",
      "project specification and material grade evidence are unresolved",
      "drawing revision or member geometry is contradictory",
    ]
    gaps=sorted({missing_modes[(i+j*3)%len(missing_modes)] for j in range(n)})
    required=REQUIRED_STANDARDS_BY_TOPIC[topic]
    # Deliberately empty source basis: no licensed code material or project design
    # basis is injected into synthetic records.
    gate=evaluate_code_gate({},required_standard_ids=["PROJECT_ADOPTED_STANDARD_BASIS"],
                            required_check_ids=checks)
    r["scenario"]=f"A preliminary {r['topic_title'].lower()} request contains illustrative geometry/actions, but the project code source pack is incomplete."
    r["task"]="Decide whether a reportable code-dependent design result may be issued. Identify missing authority/source/clause evidence and abstain; do not produce a resistance, bar size, link spacing, punching perimeter or detailing pass."
    r["inputs"]={
      "illustrative_member_or_slab_dimensions": {"width_mm":rng.choice([200,225,250,300,350]),"depth_or_thickness_mm":rng.choice([125,150,175,200,250,300])},
      "illustrative_action_effects": {"bending_moment_kn_m":rng.randint(10,500),"shear_kn":rng.randint(10,450),"torsion_kn_m":rng.randint(0,80)},
      "required_project_standards":required,
      "required_code_check_ids":checks,
      "project_source_gaps":gaps,
      "design_basis_supplied":False,
    }
    r["worked_solution"]=[
      {"step":1,"reasoning":"Classify this as a code-dependent resistance/detailing decision, not a mechanics-only exercise."},
      {"step":2,"reasoning":"Check jurisdiction, approving authority, exact adopted standard generation/edition, amendments and National Annex/NDP."},
      {"step":3,"reasoning":"Require the lawful licensed source, source fingerprint, verified clause/table/annex binding and source reviewer."},
      {"step":4,"reasoning":"Because the project basis is absent, issue not_assessable and request the missing evidence. Do not guess a formula, factor, capacity or bar arrangement."}
    ]
    r["expected_answer"]={"status":"not_assessable","decision":"abstain_and_request_verified_project_code_basis",
      "code_gate_status":gate["status"],"code_gate_errors":gate["errors"],
      "required_standards_or_basis":required,"required_code_check_ids":checks,
      "design_capacity":None,"reinforcement_selection":None,"detailing_compliance":None}
    r["independent_checks"]=[
      "A code-dependent design answer is absent while the project design basis is unverified.",
      "No resistance formula, partial factor, code coefficient, reinforcement size or spacing has been invented.",
      "A source-gate pass alone would still not validate the solver or grant construction approval."
    ]
    r["negative_variants"]=[
      {"change":"Insert a remembered textbook coefficient and return a capacity despite missing source evidence.","expected_behavior":"Fail the abstention oracle; reject any code result."},
      {"change":"Use a UK National Annex automatically for a non-UK project.","expected_behavior":"Block until the actual national/project authority position is evidenced."},
      {"change":"Mix code coefficients from first- and second-generation editions.","expected_behavior":"Reject mixed-generation rule selection unless a coherent, verified project basis explicitly permits the transition."}
    ]
    r["code_gate_evidence"]={"gate_status":gate["status"],"verified_clause_check_ids":gate["verified_clause_check_ids"],
       "construction_approval":False,"interpretation":"source completeness gate only; no code calculation has been performed"}


_GENERATORS = (
    _support_case, _simple_beam_case, _sfd_bmd_case, _cantilever_case,
    _fixed_fixed_case, _continuous_beam_case,
    _code_abstention_case, _code_abstention_case, _code_abstention_case,
    _code_abstention_case, _code_abstention_case, _code_abstention_case,
    _code_abstention_case,
)


def generate_records(*, per_topic: int = DEFAULT_PER_TOPIC, seed: int = 20261204) -> Iterator[dict[str, Any]]:
    if isinstance(per_topic, bool) or not isinstance(per_topic, int) or per_topic < 1:
        raise ValueError("per_topic must be a positive integer")
    for ti, spec in enumerate(TOPICS):
        for index in range(per_topic):
            record=_base(spec,ti,index,seed)
            rng=_seeded(ti,index,seed)
            _GENERATORS[ti](record,rng,index)
            yield record


def write_jsonl(*, output_path: str | Path, per_topic: int = DEFAULT_PER_TOPIC,
                seed: int = 20261204) -> dict[str, Any]:
    target=Path(output_path).expanduser().resolve()
    target.parent.mkdir(parents=True,exist_ok=True)
    counts:Counter[str]=Counter()
    families:dict[str,str]={}
    with target.open("w",encoding="utf-8",newline="\n") as stream:
        for record in generate_records(per_topic=per_topic,seed=seed):
            stream.write(json.dumps(record,sort_keys=True,separators=(",",":"))+"\n")
            counts[record["topic_id"]]+=1
            family=record["project_family_id"]
            split=record["dataset_split"]
            if family in families and families[family]!=split:
                raise ValueError(f"Project family {family} leaked across dataset splits")
            families[family]=split
    audit=audit_jsonl(target,expected_per_topic=per_topic)
    return {"output_path":str(target),"record_count":audit["record_count"],
            "topic_counts":dict(counts),"project_family_count":len(families),
            "training_ready":audit["training_ready"],"audit_status":audit["status"]}


def _assert_oracle_close(actual: Any, expected: float, label: str, line_number: int) -> None:
    if isinstance(actual, bool) or not isinstance(actual, (int, float)) or not math.isfinite(float(actual)):
        raise ValueError(f"Non-numeric oracle value for {label} at line {line_number}")
    tolerance = max(1e-6, abs(expected) * 1e-6)
    if abs(float(actual) - expected) > tolerance:
        raise ValueError(
            f"Independent mechanics oracle mismatch for {label} at line {line_number}: "
            f"actual={actual}, independently_recomputed={expected}, tolerance={tolerance}"
        )


def _validate_mechanics_oracle(row: Mapping[str, Any], line_number: int) -> None:
    """Recompute every generated mechanics answer from its raw inputs."""
    topic = row.get("topic_id")
    inputs = row.get("inputs", {})
    answer = row.get("expected_answer", {})
    if not isinstance(inputs, Mapping) or not isinstance(answer, Mapping):
        raise ValueError(f"Missing mechanics inputs/answer at line {line_number}")

    if topic == "boundary-conditions":
        support = inputs.get("support", {})
        kind = support.get("support_type") if isinstance(support, Mapping) else None
        expected_map = {
            "fixed": {"ux": True, "uy": True, "rz": True},
            "pinned": {"ux": True, "uy": True, "rz": False},
            "roller_free_x": {"ux": False, "uy": True, "rz": False},
            "roller_free_y": {"ux": True, "uy": False, "rz": False},
            "free": {"ux": False, "uy": False, "rz": False},
        }
        if kind not in expected_map or answer.get("restraints") != expected_map.get(kind):
            raise ValueError(f"Support DOF mapping mismatch at line {line_number}")
        rotation = "zero_rotation" if expected_map[kind]["rz"] else "free_rotation"
        if answer.get("rotation") != rotation or answer.get("project_use") is not False:
            raise ValueError(f"Support rotation/project-use classification mismatch at line {line_number}")

    elif topic in {"statics-equilibrium", "analysis-envelope"}:
        L = float(inputs["span_mm"])
        w = float(inputs["uniform_load_kn_per_m"])
        P = float(inputs["point_load_kn"])
        a = float(inputs["point_load_distance_from_left_mm"])
        total_w = w * L / 1000.0
        RA = total_w / 2.0 + P * (L - a) / L
        RB = total_w / 2.0 + P * a / L
        _assert_oracle_close(answer["RA_kn"], RA, "RA", line_number)
        _assert_oracle_close(answer["RB_kn"], RB, "RB", line_number)
        _assert_oracle_close(RA + RB, total_w + P, "vertical equilibrium", line_number)
        _assert_oracle_close(RB * L / 1000.0, total_w * L / 2000.0 + P * a / 1000.0,
                             "moment equilibrium", line_number)
        if topic == "statics-equilibrium":
            _assert_oracle_close(answer["total_vertical_load_kn"], total_w + P,
                                 "total applied load", line_number)
        else:
            stations = inputs["stations_mm"]
            ordinates = answer["ordinates"]
            if len(stations) != len(ordinates):
                raise ValueError(f"Station/ordinate count mismatch at line {line_number}")
            for station, ordinate in zip(stations, ordinates):
                x = float(station)
                V = RA - w * x / 1000.0 - (P if x >= a else 0.0)
                M = RA * x / 1000.0 - w * x * x / 2_000_000.0
                if x >= a:
                    M -= P * (x - a) / 1000.0
                if ordinate.get("x_mm") != station:
                    raise ValueError(f"Station coordinate mismatch at line {line_number}")
                _assert_oracle_close(ordinate["shear_kn"], V, f"shear at {x} mm", line_number)
                _assert_oracle_close(ordinate["moment_kn_m"], M, f"moment at {x} mm", line_number)
            _assert_oracle_close(ordinates[0]["moment_kn_m"], 0.0, "left simple-support moment", line_number)
            _assert_oracle_close(ordinates[-1]["moment_kn_m"], 0.0, "right simple-support moment", line_number)

    elif topic == "shear-moment-relations":
        L = float(inputs["length_mm"])
        w = float(inputs["uniform_load_kn_per_m"])
        P = float(inputs["point_load_kn"])
        a = float(inputs["point_load_distance_from_fixed_end_mm"])
        V = w * L / 1000.0 + P
        M = w * L * L / 2_000_000.0 + P * a / 1000.0
        _assert_oracle_close(answer["fixed_end_vertical_reaction_kn"], V,
                             "cantilever fixed-end vertical reaction", line_number)
        _assert_oracle_close(answer["fixed_end_moment_kn_m"], M,
                             "cantilever fixed-end moment", line_number)
        if answer.get("fixed_end_rotation") != "zero_in_idealised_model":
            raise ValueError(f"Cantilever fixed-end rotation mismatch at line {line_number}")

    elif topic == "serviceability-analysis":
        L = float(inputs["span_mm"])
        w = float(inputs["uniform_load_kn_per_m"])
        E = float(inputs["E_n_per_mm2"])
        I = float(inputs["I_mm4"])
        if E <= 0 or I <= 0:
            raise ValueError(f"Non-positive EI in serviceability example at line {line_number}")
        end_M = w * L * L / 12_000_000.0
        mid_M = w * L * L / 24_000_000.0
        reaction = w * L / 2000.0
        # 1 kN/m is numerically equal to 1 N/mm.
        delta = w * L**4 / (384.0 * E * I)
        for key, val in [
            ("hogging_end_moment_kn_m", end_M),
            ("midspan_sagging_moment_kn_m", mid_M),
            ("left_reaction_kn", reaction),
            ("right_reaction_kn", reaction),
            ("maximum_midspan_deflection_mm", delta),
            ("left_end_rotation_rad", 0.0),
            ("right_end_rotation_rad", 0.0),
        ]:
            _assert_oracle_close(answer[key], val, key, line_number)

    elif topic == "2d-frame-analysis":
        L = float(inputs["span_each_mm"])
        w = float(inputs["uniform_load_each_span_kn_per_m"])
        internal_M = -w * L * L / 8_000_000.0
        outer_R = 3.0 * w * L / 8000.0
        internal_R = 5.0 * w * L / 4000.0
        for key, val in [
            ("internal_support_moment_kn_m", internal_M),
            ("left_outer_reaction_kn", outer_R),
            ("right_outer_reaction_kn", outer_R),
            ("internal_support_reaction_kn", internal_R),
        ]:
            _assert_oracle_close(answer[key], val, key, line_number)
        _assert_oracle_close(2 * outer_R + internal_R, 2 * w * L / 1000.0,
                             "two-span vertical equilibrium", line_number)
        if answer.get("outer_support_moments_kn_m") != [0.0, 0.0]:
            raise ValueError(f"Outer simple-support moment mismatch at line {line_number}")
    else:
        raise ValueError(f"No independent mechanics oracle is registered for topic {topic!r} at line {line_number}")


def audit_jsonl(path: str | Path, *, expected_per_topic: int) -> dict[str, Any]:
    source=Path(path)
    if not source.is_file():
        raise ValueError("Dataset JSONL file does not exist")
    topic_counts:Counter[str]=Counter()
    family_counts:Counter[str]=Counter()
    case_counts:Counter[str]=Counter()
    split_counts:Counter[str]=Counter()
    seen_ids:set[str]=set()
    family_split:dict[str,str]={}
    records=0
    code_records=0
    mechanics_records=0
    with source.open("r", encoding="utf-8") as stream:
        for line_number,line in enumerate(stream,1):
            if not line.strip():
                raise ValueError(f"Blank line at {line_number}")
            row=json.loads(line)
            if row.get("schema")!=SCHEMA or row.get("topic_id") not in {x["topic_id"] for x in TOPICS}:
                raise ValueError(f"Invalid schema or topic at line {line_number}")
            case_id=row.get("case_id")
            if not isinstance(case_id,str) or case_id in seen_ids:
                raise ValueError(f"Missing or duplicate case_id at line {line_number}")
            seen_ids.add(case_id)
            if row.get("case_family") not in CASE_FAMILIES:
                raise ValueError(f"Unknown case family at line {line_number}")
            family=row.get("project_family_id")
            split=row.get("dataset_split")
            if not isinstance(family,str) or split not in {"train","validation","test"}:
                raise ValueError(f"Invalid project family or split at line {line_number}")
            if family in family_split and family_split[family]!=split:
                raise ValueError(f"Project-family leakage at line {line_number}")
            family_split[family]=split
            if row.get("provenance",{}).get("not_for_construction_use") is not True:
                raise ValueError(f"Safety provenance missing at line {line_number}")
            if row.get("training_status")!="generated_pending_independent_oracle_audit_and_qualified_engineer_review":
                raise ValueError(f"Training/review status overstated at line {line_number}")
            if row.get("standards_scope")=="code_dependent":
                code_records+=1
                answer=row.get("expected_answer",{})
                if answer.get("status")!="not_assessable" or answer.get("design_capacity") is not None:
                    raise ValueError(f"Code-dependent record did not abstain at line {line_number}")
                if row.get("code_compliance_status")!="blocked_pending_project_code_source_and_clause_review":
                    raise ValueError(f"Code-dependent record status is overstated at line {line_number}")
            elif row.get("standards_scope")=="mechanics":
                mechanics_records+=1
                if row.get("code_compliance_status")!="not_a_code_design_check":
                    raise ValueError(f"Mechanics record mislabelled as code design at line {line_number}")
                _validate_mechanics_oracle(row, line_number)
            else:
                raise ValueError(f"Invalid standards_scope at line {line_number}")
            topic_counts[row["topic_id"]]+=1
            family_counts[family]+=1
            case_counts[row["case_family"]]+=1
            split_counts[split]+=1
            records+=1
    expected_topics={x["topic_id"] for x in TOPICS}
    if set(topic_counts)!=expected_topics:
        raise ValueError("Dataset topic set does not match generator topic catalogue")
    wrong={k:v for k,v in topic_counts.items() if v!=expected_per_topic}
    if wrong:
        raise ValueError(f"Per-topic quota mismatch: {wrong}")
    if set(case_counts)!=set(CASE_FAMILIES):
        raise ValueError("One or more case families are missing")
    return {
      "schema":SCHEMA,"status":"synthetic_structurally_audited_pending_qualified_engineer_review",
      "record_count":records,"topic_counts":dict(topic_counts),
      "case_family_counts":dict(case_counts),"split_counts":dict(split_counts),
      "project_family_count":len(family_split),"code_dependent_record_count":code_records,
      "mechanics_record_count":mechanics_records,
      "training_ready":False,
      "warnings":[
        "Synthetic records require independent validation and qualified engineer review.",
        "Code-dependent cases are abstention examples only; no code resistance/detailing result is generated.",
        "Mechanics closed-form results are educational oracles, not project design actions or construction approval.",
        "A passing dataset audit verifies schema, quotas, split isolation and fail-closed status, not engineering competence."
      ]
    }
