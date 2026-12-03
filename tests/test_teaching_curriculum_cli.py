import json

from aster_core.teaching_curriculum_cli import main


def test_teaching_cli_prints_a_lesson(capsys):
    result = main(["--lesson", "CL-05-bs-formulas"])
    output = json.loads(capsys.readouterr().out)
    assert result == 0
    assert output["lesson_id"] == "CL-05-bs-formulas"
    assert "Equation 38" in output["teaching_content"]
    assert output["project_code_execution_status"].startswith("blocked_until_licensed")


def test_teaching_cli_selects_first_lesson_by_default_mastery(capsys):
    result = main(["--next"])
    output = json.loads(capsys.readouterr().out)
    assert result == 0
    assert output["lesson_id"] == "DB-01-jurisdiction"


def test_teaching_cli_audit_reports_course_and_lesson_counts(capsys):
    result = main(["--audit"])
    output = json.loads(capsys.readouterr().out)
    assert result == 0
    assert output["specification_valid"] is True
    assert output["course_count"] == 12
    assert output["lesson_count"] == 92


def test_teaching_cli_uses_passed_prerequisites(tmp_path, capsys):
    mastery = tmp_path / "mastery.json"
    mastery.write_text(json.dumps({"DB-01-jurisdiction": "passed"}), encoding="utf-8")
    result = main(["--next", "--mastery", str(mastery)])
    output = json.loads(capsys.readouterr().out)
    assert result == 0
    assert output["lesson_id"] == "DB-02-edition"
