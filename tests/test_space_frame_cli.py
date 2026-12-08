import json
from pathlib import Path

from aster_core.space_frame_cli import main


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/space_frame_cantilever_benchmark_illustrative.json"


def test_space_frame_cli_writes_analysis_result_json(tmp_path, monkeypatch, capsys):
    output = tmp_path / "frame-result.json"
    monkeypatch.setattr(
        "sys.argv",
        ["aster-space-frame", "--input", str(EXAMPLE), "--output", str(output)],
    )
    code = main()
    payload = json.loads(output.read_text(encoding="utf-8"))

    assert code == 0
    assert capsys.readouterr().out.strip() == str(output.resolve())
    assert payload["schema_id"] == "aster_space_frame_result_v1"
    assert payload["node_count"] == 2
    assert payload["element_count"] == 1
    assert payload["issue_for_construction"] is False
