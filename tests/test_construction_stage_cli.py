import json

from aster_core.construction_stage_cli import main
from aster_core.construction_stages import load_superstructure_construction_curriculum


def _stage_input(stage_id, *, include_evidence=True):
    curriculum = load_superstructure_construction_curriculum()
    stages = []
    for pathway_key in ("multi_storey_pathway", "bungalow_pathway"):
        stages.extend(curriculum[pathway_key]["stages"])
    stage = next(item for item in stages if item["id"] == stage_id)
    evidence = {}
    if include_evidence:
        for evidence_id in stage["required_evidence_ids"]:
            evidence[evidence_id] = {
                "evidence_id": evidence_id,
                "status": "verified",
                "reference": f"record://{stage_id}/{evidence_id}",
                "reviewer_role": "inspection_or_test_record",
            }
    return {
        "stage_id": stage_id,
        "completed_stage_ids": [],
        "evidence": evidence,
    }


def test_stage_check_cli_reports_blocked_when_required_evidence_is_missing(
    tmp_path, monkeypatch, capsys
):
    source = tmp_path / "input.json"
    source.write_text(
        json.dumps(_stage_input("ms-01-column-starter-bars-and-kickers",
                                include_evidence=False)),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "sys.argv", ["aster-stage-check", "--input", str(source)]
    )

    exit_code = main()
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 2
    assert output["status"] == "blocked_missing_or_pending_evidence"
    assert output["ready_for_professional_signoff"] is False
    assert output["released"] is False


def test_stage_check_cli_never_claims_release_when_evidence_is_complete(
    tmp_path, monkeypatch, capsys
):
    source = tmp_path / "input.json"
    source.write_text(
        json.dumps(_stage_input("ms-01-column-starter-bars-and-kickers")),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "sys.argv", ["aster-stage-check", "--input", str(source)]
    )

    exit_code = main()
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert output["status"] == "ready_for_professional_signoff"
    assert output["ready_for_professional_signoff"] is True
    assert output["released"] is False
    assert "responsible professional" in " ".join(output["issues"]).lower()
