import pytest

from aster_core.construction_stages import (
    StageEvidence,
    evaluate_construction_stage_release,
    load_superstructure_construction_curriculum,
)


CURRICULUM = load_superstructure_construction_curriculum()


def _stage(stage_id):
    for pathway_key in ("multi_storey_pathway", "bungalow_pathway"):
        for stage in CURRICULUM[pathway_key]["stages"]:
            if stage["id"] == stage_id:
                return stage
    raise AssertionError(stage_id)


def _verified_evidence(stage_id):
    stage = _stage(stage_id)
    return {
        evidence_id: StageEvidence(
            evidence_id=evidence_id,
            status="verified",
            reference=f"evidence://{stage_id}/{evidence_id}",
            reviewer_role="registered_inspector_or_test_reviewer",
            reviewer_registration="REG-EVIDENCE-REVIEWER",
        )
        for evidence_id in stage["required_evidence_ids"]
    }


def _professional_signoffs(stage_id):
    stage = _stage(stage_id)
    return {
        dependency: {
            "stage_id": dependency,
            "status": "released_by_responsible_professional",
            "reference": f"stage-release://{dependency}",
            "reviewer_role": "registered_structural_engineer",
            "reviewer_registration": "REG-STRUCTURAL-ENGINEER",
        }
        for dependency in stage["depends_on_stage_ids"]
    }


def test_loader_finds_all_multi_storey_and_bungalow_stages():
    stages = []
    for key in ("multi_storey_pathway", "bungalow_pathway"):
        stages.extend(CURRICULUM[key]["stages"])
    assert len(stages) == 19
    assert len({stage["id"] for stage in stages}) == 19
    assert all(stage["required_evidence_ids"] for stage in stages)


def test_missing_predecessor_professional_signoff_blocks_next_stage():
    stage_id = "ms-02-ground-floor-column-lift"
    result = evaluate_construction_stage_release(
        stage_id=stage_id,
        evidence=_verified_evidence(stage_id),
        completed_stage_signoffs={},
        curriculum=CURRICULUM,
    )
    assert result.status == "blocked_dependency"
    assert result.missing_dependency_stage_ids == (
        "ms-01-column-starter-bars-and-kickers",
    )
    assert result.dependency_signoff_issues
    assert result.released is False


def test_predecessor_id_without_professional_release_record_does_not_count():
    stage_id = "ms-02-ground-floor-column-lift"
    signoffs = {
        "ms-01-column-starter-bars-and-kickers": {
            "stage_id": "ms-01-column-starter-bars-and-kickers",
            "status": "pending",
            "reference": "stage-review://pending",
        }
    }
    result = evaluate_construction_stage_release(
        stage_id=stage_id,
        evidence=_verified_evidence(stage_id),
        completed_stage_signoffs=signoffs,
        curriculum=CURRICULUM,
    )
    assert result.status == "blocked_dependency"
    assert result.missing_dependency_stage_ids == (
        "ms-01-column-starter-bars-and-kickers",
    )
    assert "not professionally released" in result.dependency_signoff_issues[0]


def test_predecessor_signoff_requires_reference_and_reviewer_registration():
    stage_id = "ms-02-ground-floor-column-lift"
    signoffs = {
        "ms-01-column-starter-bars-and-kickers": {
            "stage_id": "ms-01-column-starter-bars-and-kickers",
            "status": "released_by_responsible_professional",
            "reference": "stage-release://starter-bars",
            "reviewer_role": "registered_structural_engineer",
        }
    }
    result = evaluate_construction_stage_release(
        stage_id=stage_id,
        evidence=_verified_evidence(stage_id),
        completed_stage_signoffs=signoffs,
        curriculum=CURRICULUM,
    )
    assert result.status == "blocked_dependency"
    assert "reviewer_registration" in result.dependency_signoff_issues[0]


def test_missing_evidence_blocks_first_column_starter_stage():
    stage_id = "ms-01-column-starter-bars-and-kickers"
    result = evaluate_construction_stage_release(
        stage_id=stage_id,
        evidence={},
        curriculum=CURRICULUM,
    )
    assert result.status == "blocked_missing_or_pending_evidence"
    assert set(result.missing_evidence_ids) == set(_stage(stage_id)["required_evidence_ids"])
    assert result.ready_for_professional_signoff is False
    assert result.released is False


def test_complete_evidence_only_makes_stage_ready_for_professional_signoff():
    stage_id = "ms-01-column-starter-bars-and-kickers"
    result = evaluate_construction_stage_release(
        stage_id=stage_id,
        evidence=_verified_evidence(stage_id),
        curriculum=CURRICULUM,
    )
    assert result.status == "ready_for_professional_signoff"
    assert result.ready_for_professional_signoff is True
    assert result.missing_evidence_ids == ()
    assert result.pending_evidence_ids == ()
    assert result.rejected_evidence_ids == ()
    assert result.released is False


def test_rejected_evidence_blocks_stage_even_when_dependencies_are_signed_off():
    stage_id = "ms-02-ground-floor-column-lift"
    evidence = _verified_evidence(stage_id)
    rejected_id = _stage(stage_id)["required_evidence_ids"][0]
    evidence[rejected_id] = StageEvidence(
        evidence_id=rejected_id,
        status="rejected",
        reference="inspection://failed",
        reviewer_role="registered_inspector",
        reviewer_registration="REG-INSPECTOR",
    )
    result = evaluate_construction_stage_release(
        stage_id=stage_id,
        evidence=evidence,
        completed_stage_signoffs=_professional_signoffs(stage_id),
        curriculum=CURRICULUM,
    )
    assert result.status == "blocked_rejected_evidence"
    assert result.rejected_evidence_ids == (rejected_id,)
    assert result.released is False


def test_pending_evidence_blocks_falsework_or_decking_stage():
    stage_id = "ms-03-first-floor-falsework-and-decking"
    evidence = _verified_evidence(stage_id)
    pending_id = _stage(stage_id)["required_evidence_ids"][1]
    evidence[pending_id] = StageEvidence(
        evidence_id=pending_id,
        status="pending",
        reference="temporary-works://awaiting-check",
    )
    result = evaluate_construction_stage_release(
        stage_id=stage_id,
        evidence=evidence,
        completed_stage_signoffs=_professional_signoffs(stage_id),
        curriculum=CURRICULUM,
    )
    assert result.status == "blocked_missing_or_pending_evidence"
    assert result.pending_evidence_ids == (pending_id,)
    assert result.released is False


def test_verified_evidence_requires_reviewer_role_and_registration():
    stage_id = "ms-01-column-starter-bars-and-kickers"
    evidence = _verified_evidence(stage_id)
    evidence_id = _stage(stage_id)["required_evidence_ids"][0]
    evidence[evidence_id] = StageEvidence(
        evidence_id=evidence_id,
        status="verified",
        reference="inspection://checked",
        reviewer_role="registered_inspector",
    )
    with pytest.raises(ValueError, match="reviewer_role and reviewer_registration"):
        evaluate_construction_stage_release(
            stage_id=stage_id, evidence=evidence, curriculum=CURRICULUM
        )


def test_professional_acceptance_requires_reviewer_role_and_registration():
    stage_id = "bg-04-bungalow-lintels-and-columns"
    evidence = _verified_evidence(stage_id)
    item_id = _stage(stage_id)["required_evidence_ids"][0]
    evidence[item_id] = StageEvidence(
        evidence_id=item_id,
        status="accepted_by_responsible_professional",
        reference="design-review://record-1",
        reviewer_role="registered_structural_engineer",
    )
    with pytest.raises(ValueError, match="reviewer_role and reviewer_registration"):
        evaluate_construction_stage_release(
            stage_id=stage_id,
            evidence=evidence,
            completed_stage_signoffs=_professional_signoffs(stage_id),
            curriculum=CURRICULUM,
        )


def test_approved_not_applicable_requires_traceable_professional_decision():
    stage_id = "bg-07-bungalow-roof-carpentry-and-covering"
    evidence = _verified_evidence(stage_id)
    item_id = _stage(stage_id)["required_evidence_ids"][0]
    evidence[item_id] = StageEvidence(
        evidence_id=item_id,
        status="not_applicable_approved",
        reference="approval://not-applicable",
        reviewer_role="registered_structural_engineer",
        reviewer_registration="REG-STRUCTURAL-ENGINEER",
    )
    result = evaluate_construction_stage_release(
        stage_id=stage_id,
        evidence=evidence,
        completed_stage_signoffs=_professional_signoffs(stage_id),
        curriculum=CURRICULUM,
    )
    assert result.ready_for_professional_signoff is True
    assert result.released is False


def test_evidence_status_and_stage_id_are_validated():
    stage_id = "ms-01-column-starter-bars-and-kickers"
    stage = _stage(stage_id)
    evidence_id = stage["required_evidence_ids"][0]
    with pytest.raises(ValueError, match="unsupported status"):
        evaluate_construction_stage_release(
            stage_id=stage_id,
            evidence={evidence_id: {"evidence_id": evidence_id, "status": "approved_by_ai"}},
            curriculum=CURRICULUM,
        )
    with pytest.raises(KeyError, match="Unknown ASTER construction stage"):
        evaluate_construction_stage_release(
            stage_id="not-a-real-stage",
            evidence={},
            curriculum=CURRICULUM,
        )
