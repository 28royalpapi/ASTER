import json

from aster_core.architecture_drawing_cli import main


def test_cli_analyses_five_sheet_teaching_project(tmp_path, monkeypatch, capsys):
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    manifest = root / "data/curriculum/aster_architectural_floorplan_teaching_set_v1.json"
    output = tmp_path / "architectural-project.json"
    monkeypatch.setattr(
        "sys.argv",
        [
            "aster-inspect-architecture",
            "--manifest", str(manifest),
            "--output", str(output),
        ],
    )

    code = main()
    payload = json.loads(output.read_text(encoding="utf-8"))

    assert code == 0
    assert capsys.readouterr().out.strip() == str(output.resolve())
    assert payload["source_sheet_count"] == 5
    assert payload["above_ground_floor_levels_detected"] == ["ground", "first"]
    assert payload["above_ground_storey_count_candidate"] == 2
    assert any(item["marker"] == "ridge" for item in payload["elevation_conflicts"])
    assert payload["structural_readiness"]["status"].startswith(
        "architectural_interpretation_only"
    )
