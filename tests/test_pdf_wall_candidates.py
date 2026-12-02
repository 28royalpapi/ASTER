import pytest

from aster_core.pdf_wall_candidates import (
    VectorLineworkError,
    detect_wall_boundary_pairs,
)


def _calibrated(paths, status="calibrated_validated_by_control_points"):
    return {
        "schema_version":"1.0.0",
        "status":status,
        "design_use_status":"scale_validated_pending_geometry_semantics",
        "source_page_number":1,
        "source_sidecar":"page-0001-vectors.json",
        "paths":paths,
    }


def _path(path_id, points, closed=False):
    return {
        "subpath_id":path_id,
        "closed":closed,
        "points_model_mm":points,
    }


def test_parallel_wall_boundary_pair_returns_reviewable_centreline_candidate():
    calibrated=_calibrated([
        _path("WALL-EDGE-A",[[0,0],[4000,0]]),
        _path("WALL-EDGE-B",[[0,225],[4000,225]]),
    ])
    result=detect_wall_boundary_pairs(calibrated)
    assert result["candidate_count"]==1
    candidate=result["candidates"][0]
    assert candidate["estimated_separation_mm"]==225
    assert candidate["separation_variation_mm"]==0
    assert candidate["overlap_length_mm"]==4000
    assert candidate["centreline_start_mm"]==(0.0,112.5)
    assert candidate["centreline_end_mm"]==(4000.0,112.5)
    assert candidate["status"]=="candidate_requires_human_review"


def test_closed_polyline_wall_outline_can_supply_opposite_parallel_edges():
    calibrated=_calibrated([
        _path("WALL-RECT",[[0,0],[4000,0],[4000,225],[0,225],[0,0]],True),
    ])
    result=detect_wall_boundary_pairs(calibrated)
    assert result["candidate_count"]==1
    assert result["candidates"][0]["estimated_separation_mm"]==225


def test_perpendicular_and_out_of_range_pairs_are_not_wall_candidates():
    calibrated=_calibrated([
        _path("HORIZONTAL",[[0,0],[4000,0]]),
        _path("PERPENDICULAR",[[2000,0],[2000,4000]]),
        _path("TOO_FAR",[[0,1000],[4000,1000]]),
    ])
    result=detect_wall_boundary_pairs(calibrated)
    assert result["candidate_count"]==0


def test_unvalidated_or_preview_only_calibration_cannot_generate_wall_candidates():
    with pytest.raises(VectorLineworkError,match="independent control points"):
        detect_wall_boundary_pairs(_calibrated([],status="calibrated_pending_independent_check"))


def test_pair_comparison_limit_returns_explicit_partial_status():
    calibrated=_calibrated([
        _path("A",[[0,0],[4000,0]]),
        _path("B",[[0,225],[4000,225]]),
        _path("C",[[0,450],[4000,450]]),
        _path("D",[[0,675],[4000,675]]),
    ])
    result=detect_wall_boundary_pairs(calibrated,max_pair_comparisons=1)
    assert result["status"]=="candidate_detection_partial_pair_limit"
    assert result["pair_comparisons"]==1
    assert result["pair_comparison_limit"]==1


def test_thickness_range_must_be_explicitly_valid():
    with pytest.raises(VectorLineworkError,match="positive and increasing"):
        detect_wall_boundary_pairs(_calibrated([]),min_wall_thickness_mm=450,max_wall_thickness_mm=75)



def test_converging_parallelish_lines_are_not_constant_thickness_walls():
    calibrated=_calibrated([
        _path("A",[[0,0],[4000,0]]),
        _path("B",[[0,225],[4000,400]]),
    ])
    result=detect_wall_boundary_pairs(
        calibrated,
        parallel_tolerance_degrees=4.0,
        min_wall_thickness_mm=100,
        max_wall_thickness_mm=450,
    )
    assert result["candidate_count"]==0
