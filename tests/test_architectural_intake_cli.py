import json

from aster_core.architectural_intake_cli import main


def test_architectural_intake_cli_writes_reviewable_index(tmp_path, monkeypatch, capsys):
    source = tmp_path / "ground.dxf"
    source.write_text("not a real DXF", encoding="utf-8")
    output = tmp_path / "out" / "index.json"
    monkeypatch.setattr("sys.argv", ["aster-index-drawings", str(source), "--output", str(output)])
    assert main() == 0
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["schema_id"] == "aster_architectural_intake_v1"
    assert payload["status"] == "evidence_extraction_not_structural_design"
    assert payload["sheets"][0]["warnings"]
    assert capsys.readouterr().out.strip() == str(output.resolve())
