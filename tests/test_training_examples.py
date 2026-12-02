import json
from copy import deepcopy

from aster_core.training_examples import audit_example_bank, load_example_bank


def test_worked_example_bank_has_real_answer_bearing_cases():
    bank = load_example_bank()
    report = audit_example_bank(bank)
    assert report.specification_valid is True
    assert report.training_ready is False
    assert report.case_count == 51
    assert report.school_count == 5
    assert report.code_case_count == 17
    assert report.numeric_case_count == 19
    assert report.drawing_case_count == 6
    assert report.planning_4d_case_count == 8
    assert report.standards_family_count >= 14


def test_numeric_examples_preserve_expected_calculation_answers():
    bank = load_example_bank()
    by_id = {case["id"]: case for case in bank["cases"]}
    assert by_id["STR-002"]["expected_answer"]["total_load_kN"] == 72
    assert by_id["STR-002"]["expected_answer"]["max_sagging_moment_kNm"] == 54
    assert by_id["QTY-001"]["expected_answer"]["procurement_quantity"] == 118
    assert by_id["QTY-003"]["expected_answer"]["cement_kg"] == 316.8
    assert by_id["QTY-004"]["expected_answer"]["total_m3"] == 8.85
    assert by_id["QTY-005"]["expected_answer"]["total_theoretical_mass_kg"] == 64
    assert by_id["PLAN-002"]["expected_answer"]["earliest_completion_day"] == 12
    assert by_id["PLAN-003"]["expected_answer"]["finish_date"] == "2027-02-03"


def test_every_case_has_worked_steps_oracle_and_failure_variants():
    bank = load_example_bank()
    for case in bank["cases"]:
        assert len(case["worked_solution"]) >= 3
        assert len(case["independent_checks"]) >= 3
        assert len(case["negative_variants"]) >= 2
        assert case["expected_answer"]
        assert case["provenance"]["not_for_construction_use"] is True


def test_audit_rejects_generic_blueprint_without_answer_and_steps():
    bank = deepcopy(load_example_bank())
    bank["cases"][0]["worked_solution"] = []
    bank["cases"][0]["expected_answer"] = {}
    bank["cases"][0]["independent_checks"] = []
    report = audit_example_bank(bank)
    assert report.specification_valid is False
    assert any("worked reasoning steps" in error for error in report.errors)
    assert any("expected_answer" in error for error in report.errors)
    assert any("independent_checks" in error for error in report.errors)


def test_audit_rejects_unreviewed_case_claiming_construction_use():
    bank = deepcopy(load_example_bank())
    bank["cases"][0]["provenance"]["not_for_construction_use"] = False
    report = audit_example_bank(bank)
    assert report.specification_valid is False
    assert any("construction approval" in error for error in report.errors)


def test_audit_rejects_missing_code_family_case():
    bank = deepcopy(load_example_bank())
    bank["cases"] = [
        case for case in bank["cases"]
        if case["id"] != "CODE-EC2"
    ]
    report = audit_example_bank(bank)
    assert report.specification_valid is False
    assert any("BS_EN_1992" in error for error in report.errors)


def test_example_audit_cli_emits_machine_readable_report(tmp_path):
    from aster_core.training_examples_cli import main

    output = tmp_path / "reports" / "worked-example-audit.json"
    exit_code = main(["--output", str(output)])
    report = json.loads(output.read_text(encoding="utf-8"))
    assert exit_code == 0
    assert report["specification_valid"] is True
    assert report["training_ready"] is False
    assert report["case_count"] == 51


def test_code_topic_assessment_matrix_has_member_level_design_coverage():
    from pathlib import Path

    matrix_path = (
        Path(__file__).resolve().parents[1]
        / "data" / "curriculum" / "aster_code_topic_assessment_matrix.json"
    )
    matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    assert matrix["topic_count"] == 31
    assert len(matrix["topics"]) == 31
    assert matrix["record_contract"]["each_topic_requires"]
    assert matrix["critical_policy"].find("exact") >= 0
    assert all(topic["example_status"] == "not_generated" for topic in matrix["topics"])
    assert all(topic["solver_status"] == "not_claimed_implemented" for topic in matrix["topics"])
