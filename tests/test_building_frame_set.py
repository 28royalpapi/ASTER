import json
from pathlib import Path

import pytest

from aster_core.building_frame_set import (
    BuildingFrameSetError,
    analyse_building_frame_set,
)


ROOT=Path(__file__).resolve().parents[1]


def _inputs():
    project=json.loads((ROOT/"examples"/"frame2d_builder_architectural_project.json").read_text(encoding="utf-8"))
    base=json.loads((ROOT/"examples"/"frame2d_builder_scheme.json").read_text(encoding="utf-8"))
    # Test-only reviewer metadata: this synthetic fixture is never a real project approval.
    base["base_support_definition"]["basis"].update({
        "verification_status":"verified",
        "verified_by":"automated-test-fixture-only",
        "verified_at":"2026-12-04"
    })
    base["member_connection_definition"]["basis"].update({
        "verification_status":"verified",
        "verified_by":"automated-test-fixture-only",
        "verified_at":"2026-12-04"
    })
    frames=[
        {"frame_axis":"x","grid_line_index":0},
        {"frame_axis":"x","grid_line_index":1},
        {"frame_axis":"y","grid_line_index":0},
        {"frame_axis":"y","grid_line_index":1},
        {"frame_axis":"y","grid_line_index":2},
    ]
    scheme={
        "schema_version":"1.0.0",
        "base_support_definition":base["base_support_definition"],
        "member_connection_definition":base["member_connection_definition"],
        "column_section":base["column_section"],
        "beam_section":base["beam_section"],
        "load_cases":base["load_cases"],
        "load_combinations":base["load_combinations"],
        "frame_lines":frames,
    }
    return project,scheme


def test_building_frame_set_covers_all_x_and_y_grid_lines_and_runs_each_plane():
    project,scheme=_inputs()
    report=analyse_building_frame_set(project,scheme)
    assert report["status"]=="building_frame_set_analysis_complete"
    assert report["engineering_use_status"].startswith("independent_2d_plane_frames_only")
    assert report["selected_frame_count"]==5
    assert all(item["status"]=="selected_for_2d_analysis" for item in report["grid_line_coverage"])
    assert all(frame["analysis"]["status"]=="analysis_complete" for frame in report["frames"])
    assert {frame["frame_axis"] for frame in report["frames"]}=={"x","y"}


def test_every_grid_line_must_be_selected_or_explicitly_excluded_with_reason():
    project,scheme=_inputs()
    scheme["frame_lines"].pop()
    with pytest.raises(BuildingFrameSetError,match="neither selected nor explicitly excluded"):
        analyse_building_frame_set(project,scheme)
    scheme["excluded_grid_lines"]=[{"frame_axis":"y","grid_line_index":2,"reason":"No frame on this axis in the approved structural scheme."}]
    report=analyse_building_frame_set(project,scheme)
    assert report["excluded_grid_line_count"]==1


def test_grid_line_cannot_be_selected_and_excluded_and_duplicates_are_rejected():
    project,scheme=_inputs()
    scheme["excluded_grid_lines"]=[{"frame_axis":"x","grid_line_index":0,"reason":"contradiction"}]
    with pytest.raises(BuildingFrameSetError,match="both selected and excluded"):
        analyse_building_frame_set(project,scheme)
    project,scheme=_inputs()
    scheme["frame_lines"].append({"frame_axis":"x","grid_line_index":0})
    with pytest.raises(BuildingFrameSetError,match="Duplicate selected grid frame"):
        analyse_building_frame_set(project,scheme)


def test_independent_frame_reports_mark_frames_without_explicit_loads():
    project,scheme=_inputs()
    report=analyse_building_frame_set(project,scheme)
    assert all(frame["load_input_status"]=="no_explicit_loads_supplied" for frame in report["frames"])


def test_frame_set_rejects_unknown_grid_line_index():
    project,scheme=_inputs()
    scheme["frame_lines"][0]["grid_line_index"]=99
    with pytest.raises(BuildingFrameSetError,match="outside the structural grid"):
        analyse_building_frame_set(project,scheme)
