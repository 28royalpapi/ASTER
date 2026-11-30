import json
from pathlib import Path

import pytest

from aster_core.cli import main as cli_main
from aster_core.engine import PlanRequest, PlanningError, WallPath, plan_print
from aster_core.profiles import load_printer_profiles


ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "data" / "printers" / "printer_profiles.json"


@pytest.fixture
def profiles():
    return load_printer_profiles(CATALOGUE)


def sample_request(**overrides):
    values = {
        "job_id": "demo-wall",
        "wall_paths": (WallPath(((0, 0), (4000, 0), (4000, 200), (0, 200), (0, 0)), 3000),),
        "layer_height_mm": 25,
        "bead_width_mm": 100,
        "requested_speed_mm_s": 200,
        "floor_count": 1,
    }
    values.update(overrides)
    return PlanRequest(**values)


def test_catalogue_contains_machine_specific_profiles(profiles):
    assert "cobod-bod2-standard" in profiles
    assert "icon-titan-current" in profiles
    assert profiles["icon-titan-current"].max_stories.value is None
    assert "cobod-bod3" in profiles
    assert "cobod-bod-xl-standard" in profiles


def test_basic_layer_plan_is_deterministic(profiles):
    printer = profiles["cobod-bod2-standard"]
    request = sample_request()
    first = plan_print(request, printer)
    second = plan_print(request, printer)

    assert first == second
    assert first.status == "simulation_candidate"
    assert first.layer_count == 120
    assert len(first.moves) == 120
    assert first.total_path_length_mm > 0
    assert first.estimated_material_m3 > 0
    assert first.moves[0].start_time_seconds == 0
    assert first.moves[0].end_time_seconds > first.moves[0].start_time_seconds
    assert first.moves[1].start_time_seconds == pytest.approx(first.moves[0].end_time_seconds)
    assert first.moves[-1].end_time_seconds == pytest.approx(first.estimated_motion_time_seconds)


def test_story_limit_is_enforced_when_source_backed(profiles):
    request = sample_request(floor_count=4)
    plan = plan_print(request, profiles["cobod-bod2-standard"])

    assert plan.status == "blocked"
    assert any(issue.code == "story_capacity_exceeded" for issue in plan.issues)


def test_unknown_story_count_is_not_guessed(profiles):
    plan = plan_print(sample_request(), profiles["icon-titan-current"])

    assert plan.status == "needs_review"
    issue = next(issue for issue in plan.issues if issue.code == "story_capacity_unknown")
    assert "must not be converted" in issue.message


def test_speed_above_published_limit_blocks_plan(profiles):
    request = sample_request(requested_speed_mm_s=501)
    plan = plan_print(request, profiles["cobod-bod2-standard"])

    assert plan.status == "blocked"
    assert any(issue.code == "deposition_speed_exceeded" for issue in plan.issues)


def test_invalid_empty_geometry_is_rejected(profiles):
    with pytest.raises(PlanningError):
        plan_print(sample_request(wall_paths=()), profiles["cobod-bod2-standard"])


def test_catalogue_rejects_duplicate_ids(tmp_path):
    raw = [
        {"profile_id": "same", "manufacturer": "A", "model": "one", "machine_type": "gantry", "capabilities": {}},
        {"profile_id": "same", "manufacturer": "B", "model": "two", "machine_type": "arm", "capabilities": {}},
    ]
    path = tmp_path / "duplicate.json"
    path.write_text(json.dumps(raw), encoding="utf-8")

    with pytest.raises(ValueError, match="Duplicate printer profile id"):
        load_printer_profiles(path)


def test_cli_emits_timestamped_plan(capsys):
    code = cli_main(["--job", str(ROOT / "examples" / "demo_wall.json"), "--catalogue", str(CATALOGUE)])
    output = json.loads(capsys.readouterr().out)
    assert code == 0
    assert output["status"] == "simulation_candidate"
    assert output["moves"][0]["start_time_seconds"] == 0
    assert output["moves"][-1]["end_time_seconds"] == pytest.approx(output["estimated_motion_time_seconds"])
