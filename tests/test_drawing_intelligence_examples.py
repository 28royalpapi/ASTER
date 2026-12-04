import json
from pathlib import Path

import pytest

from aster_core.drawing_intelligence_examples import (
    CASE_FAMILIES, SCHEMA, TOPICS, audit_jsonl, generate_records, write_jsonl,
)


def test_drawing_curriculum_has_ten_topics_and_balanced_variants():
    rows=list(generate_records(per_topic=8,seed=11))
    assert len(TOPICS)==10
    assert len(rows)==80
    assert {row["topic_id"] for row in rows}=={x["topic_id"] for x in TOPICS}
    for spec in TOPICS:
        topic_rows=[row for row in rows if row["topic_id"]==spec["topic_id"]]
        assert len(topic_rows)==8
        assert {row["case_family"] for row in topic_rows}==set(CASE_FAMILIES)
        assert all(row["provenance"]["real_project_drawing"] is False for row in topic_rows)


def test_svg_sheets_are_valid_xml_and_have_source_manifest():
    import xml.etree.ElementTree as ET
    record=next(generate_records(per_topic=8,seed=12))
    assert record["drawing_package"]["source_manifest"]
    for sheet in record["drawing_package"]["sheets"]:
        assert ET.fromstring(sheet["svg"]).tag.endswith("svg")
        assert sheet["units"]=="mm"


def test_architectural_only_feature_column_stays_unknown():
    rows=list(generate_records(per_topic=8,seed=14))
    r=next(x for x in rows if x["topic_id"]=="architectural-to-structural-scheme-and-feature-column-role"
           and x["case_family"]=="missing_input_and_abstention")
    assert r["expected_answer"]["feature_column_primary_gravity_frame_role"]=="unknown_not_inferable_from_architecture_alone"
    assert r["expected_answer"]["status"]=="not_assessable"


def test_verified_feature_column_requires_cross_referenced_structural_detail():
    rows=list(generate_records(per_topic=8,seed=15))
    r=next(x for x in rows if x["topic_id"]=="architectural-to-structural-scheme-and-feature-column-role"
           and x["expected_answer"]["feature_column_primary_gravity_frame_role"]=="confirmed_not_part_of_primary_building_gravity_frame")
    assert r["expected_answer"]["role_evidence"]["sheet"]=="S-401"
    assert r["expected_answer"]["important_limit"].find("self-weight")>=0


def test_structural_drawing_cannot_fabricate_rooms_or_openings():
    rows=list(generate_records(per_topic=8,seed=16))
    r=next(x for x in rows if x["topic_id"]=="structural-to-architectural-reconstruction-and-coordination")
    answer=r["expected_answer"]
    assert answer["status"]=="partial_structural_reconstruction_only"
    assert answer["recoverable"]["structural_grid"]
    assert "doors_and_windows" in answer["not_recoverable_without_architectural_sources"]


def test_audit_rejects_duplicate_fingerprint_and_corrupt_svg(tmp_path):
    path=tmp_path/"bad.jsonl"
    row=next(generate_records(per_topic=8,seed=17))
    duplicate=dict(row)
    duplicate["case_id"]="duplicate"
    duplicate["drawing_package"]={"sheets":[{"svg":"<svg>bad</svg>"}]}
    path.write_text(json.dumps(row)+"\n"+json.dumps(duplicate)+"\n",encoding="utf-8")
    report=audit_jsonl(path,expected_per_topic=1)
    assert report["training_ready"] is False
    assert report["errors"]


def test_writer_and_auditor_round_trip_small_balanced_dataset(tmp_path):
    path=tmp_path/"drawing-cases.jsonl"
    summary=write_jsonl(output_path=path,per_topic=40,seed=18)
    audit=audit_jsonl(path,expected_per_topic=40)
    assert summary["record_count"]==400
    assert audit["total_records"]==400
    assert audit["errors"]==[]
    assert audit["training_ready"] is False


def test_per_topic_must_be_divisible_by_eight():
    with pytest.raises(ValueError):
        list(generate_records(per_topic=7,seed=1))
