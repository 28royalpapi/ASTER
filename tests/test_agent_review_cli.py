import json

from aster_core.agent_review import REVIEW_ROLES, canonical_artifact_sha256
from aster_core.agent_review_cli import main


def _packet(role, digest):
    return {
        "agent_id": f"agent-{role}",
        "run_id": f"run-{role}",
        "role": role,
        "model_id": "local-test-model",
        "artifact_sha256": digest,
        "reviewed_evidence_refs": ["project:test", "model:test-revision"],
        "disposition": "clear",
        "findings": [],
    }


def test_review_cli_returns_human_review_ready_without_approving_construction(tmp_path, capsys):
    artifact = {"project_id": "cli-test", "revision": 1}
    digest = canonical_artifact_sha256(artifact)
    artifact_path = tmp_path / "artifact.json"
    packets_path = tmp_path / "packets.json"
    output_path = tmp_path / "report.json"
    artifact_path.write_text(json.dumps(artifact), encoding="utf-8")
    packets_path.write_text(
        json.dumps([_packet(role, digest) for role in REVIEW_ROLES]),
        encoding="utf-8",
    )

    code = main([
        "--artifact", str(artifact_path),
        "--packets", str(packets_path),
        "--output", str(output_path),
    ])

    report = json.loads(output_path.read_text(encoding="utf-8"))
    assert code == 0
    assert report["status"] == "ready_for_human_review"
    assert report["human_review_required"] is True
    assert report["construction_approval_granted"] is False
    assert json.loads(capsys.readouterr().out)["status"] == report["status"]


def test_review_cli_returns_hold_when_mandatory_reviewers_are_missing(tmp_path):
    artifact = {"project_id": "cli-hold", "revision": 2}
    digest = canonical_artifact_sha256(artifact)
    artifact_path = tmp_path / "artifact.json"
    packets_path = tmp_path / "packets.json"
    artifact_path.write_text(json.dumps(artifact), encoding="utf-8")
    packets_path.write_text(
        json.dumps([_packet("structural_reviewer", digest)]),
        encoding="utf-8",
    )

    code = main([
        "--artifact", str(artifact_path),
        "--packets", str(packets_path),
    ])

    assert code == 2


def test_review_cli_fails_closed_on_malformed_artifact_json(tmp_path):
    artifact_path = tmp_path / "broken.json"
    packets_path = tmp_path / "packets.json"
    artifact_path.write_text("{broken", encoding="utf-8")
    packets_path.write_text("[]", encoding="utf-8")

    code = main(["--artifact", str(artifact_path), "--packets", str(packets_path)])

    assert code == 2
