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
    evidence=r["expected_answer"]["role_evidence"]
    assert evidence["sheet"]=="S-401"
    detail=next(sheet for sheet in r["drawing_package"]["sheets"] if sheet["sheet_id"]=="S-401")
    support=next(entity for entity in detail["entities"] if entity["id"]=="FS-F01")
    feature_sheet=next(sheet for sheet in r["drawing_package"]["sheets"] if sheet["discipline"]=="architectural")
    feature=next(entity for entity in feature_sheet["entities"] if entity["id"]=="AC-F01")
    ga=next(sheet for sheet in r["drawing_package"]["sheets"] if sheet["view_type"]=="structural_general_arrangement")
    primary_positions={tuple(entity["position_mm"]) for entity in ga["entities"] if entity["kind"]=="structural_column"}
    assert support["refers_to_element_id"]=="AC-F01"
    assert tuple(support["position_mm"])==tuple(feature["position_mm"])
    assert tuple(support["position_mm"]) not in primary_positions
    assert support["carries_self_weight"] is True
    assert support["facade_actions_require_design"] is True
    assert any("separate secondary facade support" in entity.get("text","") for entity in detail["entities"])
    assert "self-weight" in r["expected_answer"]["important_limit"]


def test_structural_drawing_cannot_fabricate_rooms_or_openings():
    rows=list(generate_records(per_topic=8,seed=16))
    r=next(x for x in rows if x["topic_id"]=="structural-to-architectural-reconstruction-and-coordination")
    answer=r["expected_answer"]
    assert answer["status"]=="partial_structural_reconstruction_only"
    assert answer["recoverable"]["structural_grid"]
    assert "doors_and_windows" in answer["not_recoverable_without_architectural_sources"]


def test_project_family_shares_geometry_across_topics_and_all_case_variants():
    rows=list(generate_records(per_topic=8,seed=19))
    family_rows=[row for row in rows if row["project_family_id"]=="ASTER-SYNTH-DRAW-0000"]
    assert len(family_rows)==len(TOPICS)*len(CASE_FAMILIES)
    assert len({row["drawing_package"]["project_geometry_sha256"] for row in family_rows})==1
    for spec in TOPICS:
        topic_rows=[row for row in family_rows if row["topic_id"]==spec["topic_id"]]
        assert {row["case_family"] for row in topic_rows}==set(CASE_FAMILIES)
        assert len({row["dataset_split"] for row in topic_rows})==1


def test_audit_rejects_geometry_mismatch_inside_one_project_family(tmp_path):
    path=tmp_path/"geometry-leak.jsonl"
    rows=list(generate_records(per_topic=8,seed=20))
    target=next(row for row in rows if row["project_family_id"]=="ASTER-SYNTH-DRAW-0000")
    target["drawing_package"]["project_geometry_sha256"]="0"*64
    path.write_text("\n".join(json.dumps(row) for row in rows)+"\n",encoding="utf-8")
    report=audit_jsonl(path,expected_per_topic=8)
    assert any("project-family geometry changed" in error for error in report["errors"])

def test_wrong_unit_cases_block_geometry_and_feature_role_promotion():
    rows=list(generate_records(per_topic=8,seed=22))
    wrong_unit_rows=[row for row in rows if row["case_family"]=="wrong_unit_or_coordinate_system"]
    assert len(wrong_unit_rows)==len(TOPICS)
    for row in wrong_unit_rows:
        assert row["input_gate"]["status"]=="blocked"
        assert row["expected_answer"]["status"] in {"not_assessable","hold_for_resolution"}
        if row["topic_id"]=="architectural-to-structural-scheme-and-feature-column-role":
            assert row["expected_answer"]["feature_column_primary_gravity_frame_role"]=="unknown_not_inferable_from_architecture_alone"
        if row["topic_id"]=="structural-to-architectural-reconstruction-and-coordination":
            assert row["expected_answer"]["recoverable"] is None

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
