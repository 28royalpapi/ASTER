from pathlib import Path

from aster_core.mesh_io import load_obj
from aster_core.mesh_toolpath import plan_mesh_for_simulation
from aster_core.profiles import load_printer_profiles


ROOT = Path(__file__).resolve().parents[1]
PROFILES = load_printer_profiles(ROOT / "data" / "printers" / "printer_profiles.json")


def test_mesh_simulation_plan_contains_time_ordered_deposition_events():
    mesh = load_obj(ROOT / "examples" / "massing_block.obj", unit_scale_to_mm=1)
    plan = plan_mesh_for_simulation(
        job_id="massing-block",
        mesh=mesh,
        printer=PROFILES["cobod-bod2-standard"],
        layer_height_mm=25,
        bead_width_mm=100,
        deposition_speed_mm_s=200,
    )
    assert plan.simulation_only is True
    assert plan.status == "needs_review"
    assert plan.layer_count > 0
    assert plan.moves
    assert plan.moves[0].start_time_seconds == 0
    assert plan.moves[-1].end_time_seconds == plan.idealised_deposition_time_seconds
    assert any(issue["code"] == "perimeter_only_no_infill" for issue in plan.issues)
    assert any(issue["code"] == "nozzle_offset_not_applied" for issue in plan.issues)


def test_mesh_simulation_blocks_deposition_speed_beyond_profile():
    mesh = load_obj(ROOT / "examples" / "massing_block.obj", unit_scale_to_mm=1)
    plan = plan_mesh_for_simulation(
        job_id="over-speed",
        mesh=mesh,
        printer=PROFILES["cobod-bod2-standard"],
        layer_height_mm=25,
        bead_width_mm=100,
        deposition_speed_mm_s=251,
    )
    assert plan.status == "blocked"
    assert any(issue["code"] == "deposition_speed_exceeded" for issue in plan.issues)


def test_mesh_preview_generates_time_ordered_infill_when_requested():
    mesh = load_obj(ROOT / "examples" / "massing_block.obj", unit_scale_to_mm=1)
    plan = plan_mesh_for_simulation(
        job_id="massing-with-infill",
        mesh=mesh,
        printer=PROFILES["cobod-bod2-standard"],
        layer_height_mm=25,
        bead_width_mm=100,
        deposition_speed_mm_s=200,
        infill_spacing_mm=250,
        infill_angle_degrees=0,
    )
    infill = [move for move in plan.moves if move.path_kind == "infill"]
    assert infill
    assert all(move.end_time_seconds > move.start_time_seconds for move in infill)
    assert any(issue["code"] == "infill_not_engineered" for issue in plan.issues)
    assert not any(issue["code"] == "perimeter_only_no_infill" for issue in plan.issues)
