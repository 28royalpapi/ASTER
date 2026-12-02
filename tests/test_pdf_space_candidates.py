import pytest

from aster_core.pdf_space_candidates import (
    SpaceBoundaryError,
    detect_space_boundary_candidates,
)


def _calibrated(paths,status="calibrated_validated_by_control_points"):
    return {
        "status":status,
        "design_use_status":"scale_validated_pending_geometry_semantics",
        "source_page_number":1,
        "source_sidecar":"page-0001-vectors.json",
        "paths":paths,
    }


def _path(path_id,points,closed=True):
    return {"subpath_id":path_id,"closed":closed,"points_model_mm":points}


def test_closed_rectangular_floor_plan_loop_generates_room_candidate_area_and_perimeter():
    result=detect_space_boundary_candidates(_calibrated([
        _path("ROOM-OUTLINE",[[0,0],[4000,0],[4000,3000],[0,3000],[0,0]])
    ]))
    assert result["candidate_count"]==1
    candidate=result["candidates"][0]
    assert candidate["area_m2"]==12
    assert candidate["perimeter_m"]==14
    assert candidate["vertex_count"]==4
    assert candidate["status"]=="candidate_requires_human_room_review"


def test_open_paths_and_self_intersecting_loops_are_rejected():
    result=detect_space_boundary_candidates(_calibrated([
        _path("OPEN",[[0,0],[4000,0],[4000,3000]],False),
        _path("BOWTIE",[[0,0],[4000,3000],[0,3000],[4000,0],[0,0]])
    ]))
    assert result["candidate_count"]==0
    assert result["rejection_counts"]["open_path"]==1
    assert result["rejection_counts"]["self_intersection"]==1


def test_room_detector_requires_independently_validated_scale():
    with pytest.raises(SpaceBoundaryError,match="independent controls"):
        detect_space_boundary_candidates(_calibrated([],status="calibrated_pending_independent_check"))


def test_small_and_huge_closed_graphics_are_not_room_candidates():
    result=detect_space_boundary_candidates(_calibrated([
        _path("TINY",[[0,0],[100,0],[100,100],[0,100],[0,0]]),
        _path("TITLEBLOCK",[[0,0],[100000,0],[100000,50000],[0,50000],[0,0]])
    ]))
    assert result["candidate_count"]==0
    assert result["rejection_counts"]["outside_area_range"]==2
