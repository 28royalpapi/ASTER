import pytest

from aster_core.architectural_bim import build_architectural_bim
from aster_core.pdf_wall_candidate_acceptance import (
    WallCandidateAcceptanceError,
    promote_wall_candidates,
)


def _project():
    return {
        "schema_version":"1.0.0",
        "project_id":"P1",
        "project_name":"Test building",
        "units":"mm",
        "building":{"storey_confirmation":"single_storey_confirmed","storeys":[
            {"storey_id":"GF","name":"Ground floor","elevation_mm":0,"height_mm":3000,"walls":[]}
        ]},
        "views":[],
    }


def _candidate_report():
    return {
        "status":"candidate_detection_complete",
        "calibration_status":"calibrated_validated_by_control_points",
        "source_page_number":1,
        "candidates":[{
            "candidate_id":"WALL-PAIR-001",
            "centreline_start_mm":[0,112.5],
            "centreline_end_mm":[4000,112.5],
            "estimated_separation_mm":225,
        },{
            "candidate_id":"WALL-PAIR-002",
            "centreline_start_mm":[0,4112.5],
            "centreline_end_mm":[4000,4112.5],
            "estimated_separation_mm":225,
        }],
    }


def test_accepted_wall_candidate_becomes_semantic_architectural_wall_not_structural_claim():
    decisions={"decisions":[{
        "candidate_id":"WALL-PAIR-001",
        "decision":"accept",
        "confirmed_by_user":True,
        "storey_id":"GF",
        "wall_id":"GF-W-01",
        "wall_height_mm":2800,
        "confirm_estimated_thickness":True,
        "exterior":True,
        "facade":"front",
        "material":"specified_blockwork_pending",
    }]}
    result=promote_wall_candidates(_project(),_candidate_report(),decisions)
    wall=result["project"]["building"]["storeys"][0]["walls"][0]
    assert wall["id"]=="GF-W-01"
    assert wall["thickness_mm"]==225
    assert wall["points_mm"]==[[0.0,112.5],[4000.0,112.5]]
    assert wall["load_bearing_status"]=="unknown"
    assert result["pending_candidate_ids"]==["WALL-PAIR-002"]
    assert any("load-bearing status remains unknown" in warning for warning in result["warnings"])


def test_reject_does_not_add_candidate_to_project():
    result=promote_wall_candidates(_project(),_candidate_report(),{"decisions":[{
        "candidate_id":"WALL-PAIR-001","decision":"reject"
    }]})
    assert result["project"]["building"]["storeys"][0]["walls"]==[]
    assert result["rejected_candidate_ids"]==["WALL-PAIR-001"]


def test_acceptance_requires_explicit_reviewer_confirmation():
    with pytest.raises(WallCandidateAcceptanceError,match="explicitly confirmed"):
        promote_wall_candidates(_project(),_candidate_report(),{"decisions":[{
            "candidate_id":"WALL-PAIR-001","decision":"accept","confirmed_by_user":False
        }]})


def test_acceptance_requires_thickness_and_wall_height():
    with pytest.raises(WallCandidateAcceptanceError,match="wall_thickness_mm"):
        promote_wall_candidates(_project(),_candidate_report(),{"decisions":[{
            "candidate_id":"WALL-PAIR-001","decision":"accept","confirmed_by_user":True,
            "storey_id":"GF","wall_id":"W1","wall_height_mm":2800,"exterior":False
        }]})


def test_exterior_wall_requires_explicit_facade_and_storey():
    decision={
        "candidate_id":"WALL-PAIR-001","decision":"accept","confirmed_by_user":True,
        "storey_id":"GF","wall_id":"W1","wall_height_mm":2800,
        "wall_thickness_mm":225,"exterior":True
    }
    with pytest.raises(WallCandidateAcceptanceError,match="facade"):
        promote_wall_candidates(_project(),_candidate_report(),{"decisions":[decision]})
    decision["facade"]="front"
    decision["storey_id"]="MISSING"
    with pytest.raises(WallCandidateAcceptanceError,match="known storey"):
        promote_wall_candidates(_project(),_candidate_report(),{"decisions":[decision]})


def test_architectural_candidate_cannot_self_assert_verified_load_bearing_status():
    decision={
        "candidate_id":"WALL-PAIR-001","decision":"accept","confirmed_by_user":True,
        "storey_id":"GF","wall_id":"W1","wall_height_mm":2800,
        "wall_thickness_mm":225,"exterior":False,"load_bearing_status":"verified"
    }
    with pytest.raises(WallCandidateAcceptanceError,match="cannot set load_bearing_status to verified"):
        promote_wall_candidates(_project(),_candidate_report(),{"decisions":[decision]})



def test_promoted_wall_is_consumable_by_semantic_architectural_bim_generator():
    result=promote_wall_candidates(_project(),_candidate_report(),{"decisions":[{
        "candidate_id":"WALL-PAIR-001","decision":"accept","confirmed_by_user":True,
        "storey_id":"GF","wall_id":"GF-W-01","wall_height_mm":2800,
        "wall_thickness_mm":225,"exterior":True,"facade":"front",
    }]})
    model=build_architectural_bim(result["project"])
    wall=next(item for item in model.elements if item.element_id=="GF:GF-W-01")
    assert wall.ifc_class=="IfcWall"
    assert wall.properties["load_bearing_status"]=="unknown"


def test_candidate_promotion_rejects_invalid_or_malformed_opening_data():
    decision={
        "candidate_id":"WALL-PAIR-001","decision":"accept","confirmed_by_user":True,
        "storey_id":"GF","wall_id":"W1","wall_height_mm":2800,
        "wall_thickness_mm":225,"exterior":False,
        "openings":[{"id":"D1","kind":"door","offset_mm":0,"width_mm":900}],
    }
    with pytest.raises(WallCandidateAcceptanceError,match="height_mm"):
        promote_wall_candidates(_project(),_candidate_report(),{"decisions":[decision]})



def test_zero_offset_door_opening_is_valid_and_becomes_semantic_ifc_door():
    decision={
        "candidate_id":"WALL-PAIR-001","decision":"accept","confirmed_by_user":True,
        "storey_id":"GF","wall_id":"GF-W-FRONT","wall_height_mm":2800,
        "wall_thickness_mm":225,"exterior":True,"facade":"front",
        "openings":[{"id":"D1","kind":"door","offset_mm":0,"width_mm":900,"height_mm":2100,"sill_mm":0}]
    }
    result=promote_wall_candidates(_project(),_candidate_report(),{"decisions":[decision]})
    model=build_architectural_bim(result["project"])
    door=next(item for item in model.elements if item.ifc_class=="IfcDoor")
    assert door.element_id=="GF:GF-W-FRONT:D1"
    assert door.properties["offset_mm"]==0
