import json

from aster_core.curriculum_cli import main


def test_curriculum_cli_writes_a_machine_readable_master_audit_report(tmp_path):
    output = tmp_path / "audit" / "curriculum-report.json"

    result = main(["--output", str(output)])

    report = json.loads(output.read_text(encoding="utf-8"))
    assert result == 0
    assert report["specification_valid"] is True
    assert report["school_count"] == 5
    assert report["module_count"] == 29
    assert report["lesson_count"] == 58
    assert report["example_family_count"] >= 100
    assert report["example_blueprint_count"] == 145
    assert report["eurocode_family_count"] == 10
    assert report["legacy_bs_family_count"] == 4
    assert report["supporting_standard_count"] == 5
    assert report["practical_task_count"] >= 170
