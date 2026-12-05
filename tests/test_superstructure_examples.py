import json
from pathlib import Path
import pytest

from aster_core.superstructure_examples import (
    CASE_FAMILIES, TOPICS, audit_jsonl, generate_records, write_jsonl
)


def test_first_five_superstructure_topics_and_course_mapping():
    assert len(TOPICS)==5
    assert len({x["topic_id"] for x in TOPICS})==5
    assert all(x["lesson_id"].startswith("SUP-0") for x in TOPICS)


def test_small_generation_is_unique_auditable_and_split_safe(tmp_path):
    path=tmp_path/"superstructure.jsonl"
    summary=write_jsonl(output_path=path,per_topic=120,seed=42)
    audit=audit_jsonl(path,expected_per_topic=120)
    assert summary["record_count"]==600
    assert audit["record_count"]==600
    assert audit["training_ready"] is False
    assert set(audit["case_family_counts"])==set(CASE_FAMILIES)
    assert set(audit["split_counts"])=={"train","validation","test"}
    assert audit["project_family_count"]==120


def test_generator_is_deterministic_for_same_seed():
    a=list(generate_records(per_topic=2,seed=17))
    b=list(generate_records(per_topic=2,seed=17))
    assert a==b


def test_column_section_geometry_oracle():
    rows=list(generate_records(per_topic=1,seed=9))
    record=next(x for x in rows if x["topic_id"]=="rc-column-axial-biaxial")
    answer=record["expected_answer"]
    b,h=record["inputs"]["b_mm"],record["inputs"]["h_mm"]
    assert answer["gross_area_mm2"]==b*h
    assert answer["Ix_mm4"]==round(b*h**3/12,6)
    assert answer["Iy_mm4"]==round(h*b**3/12,6)
    assert answer["short_or_slender_classification"].startswith("blocked_")


def test_load_take_down_keeps_gk_and_qk_separate():
    rows=list(generate_records(per_topic=1,seed=11))
    record=next(x for x in rows if x["topic_id"]=="gravity-load-path")
    g=sum(x["floor_Gk_kn"] for x in record["inputs"]["column_floor_contributions"])
    q=sum(x["floor_Qk_kn"] for x in record["inputs"]["column_floor_contributions"])
    assert round(g,6)==record["expected_answer"]["N_Gk_kn"]
    assert round(q,6)==record["expected_answer"]["N_Qk_kn"]
    assert record["expected_answer"]["design_combination"].startswith("not_calculated")


def test_reinforcement_oracle_counts_corner_bars_once_and_does_not_claim_compliance():
    rows=list(generate_records(per_topic=1,seed=21))
    record=next(x for x in rows if x["topic_id"]=="rc-column-longitudinal-bars")
    inputs,answer=record["inputs"],record["expected_answer"]
    expected=2*inputs["bars_on_each_width_face_including_corners"]+2*inputs["bars_on_each_depth_face_including_corners"]-4
    assert answer["bar_count"]==expected
    assert answer["steel_area_mm2"]>0
    assert answer["code_detailing_status"].startswith("blocked_")


def test_missing_or_corrupt_jsonl_fails_audit(tmp_path):
    path=tmp_path/"bad.jsonl"
    path.write_text(json.dumps({"schema":"wrong"})+"\n")
    with pytest.raises(ValueError):
        audit_jsonl(path,expected_per_topic=1)
