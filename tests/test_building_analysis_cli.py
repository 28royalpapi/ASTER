import json
from pathlib import Path

from aster_core.building_analysis_cli import main


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/building_analysis_six_columns_two_storeys_illustrative.json"


def test_building_analysis_cli_writes_json_output(tmp_path, monkeypatch, capsys):
    output = tmp_path / "results" / "building-analysis.json"
    monkeypatch.setattr(
        "sys.argv",
        ["aster-building-analysis", "--input", str(EXAMPLE), "--output", str(output)],
    )

    exit_code = main()
    printed = capsys.readouterr().out.strip()
    payload = json.loads(output.read_text(encoding="utf-8"))

    assert exit_code == 0
    assert printed == str(output.resolve())
    assert payload["column_segment_count"] == 12
    assert payload["unique_column_stack_count"] == 6
    assert payload["issue_for_construction"] is False


def test_building_analysis_cli_writes_stdout_when_output_is_omitted(
    monkeypatch, capsys
):
    monkeypatch.setattr(
        "sys.argv", ["aster-building-analysis", "--input", str(EXAMPLE)]
    )
    exit_code = main()
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert output["schema_id"] == "aster_building_analysis_result_v1"
    assert len(output["column_results"]) == 12
