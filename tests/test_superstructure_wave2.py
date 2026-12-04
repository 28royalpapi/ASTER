import json
import math
import pytest

from aster_core.superstructure_wave2 import (
    CASE_FAMILIES, TOPICS, audit_jsonl, generate_records, write_jsonl
)


def test_wave_two_has_thirteen_distinct_existing_superstructure_master_topics():
    assert len(TOPICS)==13
    assert len({t["topic_id"] for t in TOPICS})==13
    assert len({t["lesson_id"] for t in TOPICS if t["kind"]=="mechanics"})>=5


def test_small_generation_is_deterministic_and_auditable(tmp_path):
    path=tmp_path/"wave2.jsonl"
    summary=write_jsonl(output_path=path,per_topic=16,seed=77)
    audit=audit_jsonl(path,expected_per_topic=16)
    assert summary["record_count"]==13*16
    assert audit["record_count"]==13*16
    assert audit["training_ready"] is False
    assert set(audit["case_family_counts"])==set(CASE_FAMILIES)
    assert audit["code_dependent_record_count"]==7*16
    assert audit["mechanics_record_count"]==6*16


def test_same_seed_produces_identical_records():
    a=list(generate_records(per_topic=2,seed=812))
    b=list(generate_records(per_topic=2,seed=812))
    assert a==b


def test_boundary_condition_topic_marks_fixed_rotation_as_zero_and_pin_as_free():
    rows=list(generate_records(per_topic=5,seed=10))
    fixed=next(x for x in rows if x["topic_id"]=="boundary-conditions" and x["expected_answer"]["support_type"]=="fixed")
    pin=next(x for x in rows if x["topic_id"]=="boundary-conditions" and x["expected_answer"]["support_type"]=="pinned")
    assert fixed["expected_answer"]["restraints"]=={"ux":True,"uy":True,"rz":True}
    assert fixed["expected_answer"]["rotation"]=="zero_rotation"
    assert pin["expected_answer"]["restraints"]=={"ux":True,"uy":True,"rz":False}
    assert pin["expected_answer"]["rotation"]=="free_rotation"


def test_simply_supported_beam_reactions_satisfy_force_and_moment_equilibrium():
    rows=list(generate_records(per_topic=1,seed=12))
    r=next(x for x in rows if x["topic_id"]=="statics-equilibrium")
    i=r["inputs"]; a=r["expected_answer"]
    total=i["uniform_load_kn_per_m"]*i["span_mm"]/1000+i["point_load_kn"]
    moment=i["uniform_load_kn_per_m"]*i["span_mm"]/1000*(i["span_mm"]/2000)+i["point_load_kn"]*i["point_load_distance_from_left_mm"]/1000
    assert a["RA_kn"]+a["RB_kn"]==pytest.approx(total,abs=1e-6)
    assert a["RB_kn"]*i["span_mm"]/1000==pytest.approx(moment,abs=1e-6)


def test_sfd_bmd_has_zero_simple_support_end_moments():
    rows=list(generate_records(per_topic=1,seed=22))
    r=next(x for x in rows if x["topic_id"]=="analysis-envelope")
    ordinates=r["expected_answer"]["ordinates"]
    assert ordinates[0]["moment_kn_m"]==pytest.approx(0,abs=1e-8)
    assert ordinates[-1]["moment_kn_m"]==pytest.approx(0,abs=1e-6)


def test_fixed_fixed_beam_oracle_has_zero_end_rotations_and_symmetric_reactions():
    rows=list(generate_records(per_topic=1,seed=31))
    r=next(x for x in rows if x["topic_id"]=="serviceability-analysis")
    a=r["expected_answer"]
    assert a["left_end_rotation_rad"]==0
    assert a["right_end_rotation_rad"]==0
    assert a["left_reaction_kn"]==pytest.approx(a["right_reaction_kn"])
    assert a["hogging_end_moment_kn_m"]==pytest.approx(2*a["midspan_sagging_moment_kn_m"])


def test_continuous_beam_equilibrium_and_symmetry():
    rows=list(generate_records(per_topic=1,seed=44))
    r=next(x for x in rows if x["topic_id"]=="2d-frame-analysis")
    a=r["expected_answer"]; L=r["inputs"]["span_each_mm"]; w=r["inputs"]["uniform_load_each_span_kn_per_m"]
    total=2*w*L/1000
    reactions=a["left_outer_reaction_kn"]+a["internal_support_reaction_kn"]+a["right_outer_reaction_kn"]
    assert reactions==pytest.approx(total,abs=1e-6)
    assert a["left_outer_reaction_kn"]==pytest.approx(a["right_outer_reaction_kn"])
    assert a["internal_support_moment_kn_m"]<0


def test_every_code_dependent_topic_abstains_without_project_code_sources():
    rows=list(generate_records(per_topic=1,seed=55))
    for r in rows:
        if r["standards_scope"]=="code_dependent":
            assert r["expected_answer"]["status"]=="not_assessable"
            assert r["expected_answer"]["design_capacity"] is None
            assert r["code_gate_evidence"]["construction_approval"] is False
            assert r["provenance"]["not_for_construction_use"] is True


def test_duplicate_or_corrupt_record_is_rejected(tmp_path):
    path=tmp_path/"bad.jsonl"
    row=list(generate_records(per_topic=1,seed=66))[0]
    row["schema"]="wrong"
    path.write_text(json.dumps(row)+"\\n",encoding="utf-8")
    with pytest.raises(ValueError):
        audit_jsonl(path,expected_per_topic=1)



def test_project_family_split_is_exactly_eighty_ten_ten(tmp_path):
    path = tmp_path / "wave2-split-audit.json"
    rows = list(generate_records(per_topic=10, seed=101))
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    try:
        audit = audit_jsonl(path, expected_per_topic=10)
    finally:
        path.unlink(missing_ok=True)
    assert audit["split_counts"] == {"train": 104, "validation": 13, "test": 13}


def test_audit_recomputes_mechanics_answers_and_rejects_corruption(tmp_path):
    path = tmp_path / "corrupt-wave2.jsonl"
    rows = list(generate_records(per_topic=8, seed=202))
    target = next(row for row in rows if row["topic_id"] == "statics-equilibrium")
    target["expected_answer"]["RA_kn"] += 1.0
    path.write_text(
        "\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Independent mechanics oracle mismatch"):
        audit_jsonl(path, expected_per_topic=8)
