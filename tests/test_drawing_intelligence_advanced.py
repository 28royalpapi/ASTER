import json
from aster_core.drawing_intelligence_advanced import TOPICS, generate, audit

def test_eight_new_topics_and_balanced_case_families():
    rows=list(generate(8,19))
    assert len(TOPICS)==8 and len(rows)==64
    assert len({r["topic_id"] for r in rows})==8
    assert all(r["training_ready"] is False for r in rows)

def test_feature_and_wall_roles_are_not_inferred_without_evidence():
    rows=list(generate(8,20))
    for r in rows:
        if r["topic_id"] in {"structural-load-bearing-wall-evidence-and-continuity","roof-framing-facade-secondary-support-and-cladding"}:
            assert r["expected_answer"]["capacity"]=="not_calculated"
            assert r["expected_answer"]["code_compliance"]=="not_assessed"

def test_writer_auditor(tmp_path):
    from aster_core.drawing_intelligence_advanced import write
    p=tmp_path/"advanced.jsonl"
    result=write(str(p),8,21)
    report=audit(str(p),8)
    assert result["record_count"]==64
    assert report["errors"]==[]
    assert report["training_ready"] is False
