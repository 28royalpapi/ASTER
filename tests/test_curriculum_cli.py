import json
from pathlib import Path

from aster_core.curriculum_cli import main


def test_curriculum_cli_writes_a_machine_readable_audit_report(tmp_path):
    output = tmp_path / "audit" / "curriculum-report.json"

    result = main(["--output", str(output)])

    report = json.loads(output.read_text(encoding="utf-8"))
    assert result == 0
    assert report["specification_valid"] is True
    assert report["lesson_count"] == 22
