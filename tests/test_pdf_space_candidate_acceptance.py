import pytest

from aster_core.architectural_bim import build_architectural_bim
from aster_core.pdf_space_candidate_acceptance import (
    SpaceCandidateAcceptanceError,
    accept_space_candidates,
)


def _project():
    return {
        "schema_version":"1.0.0","project_id":"P1","project_name":"Test building","units":"mm",
        "building":{"storey_confirmation":"single_storey_confirmed","storeys":[
            {"storey_id":"GF","name":"Ground floor","elevation_mm":0,"height_mm":3000,"walls":[]}
        ]},
        "views":[],
    }


def _candidates():
    return {
        "status":"space_candidate_detection_complete",
        "calibration_status":"calibrated_validated_by_control_points",
        "source_page_number":1,
        "candidates":[{
            "candidate_id":"SPACE-BOUNDARY-001",
            "polygon_mm":[[0,0],[4000,0],[4000,3000],[0,3000]],
            "area_m2":12,
            "perimeter_m":14,
        },{
            "candidate_id":"SPACE-BOUNDARY-002",
            "polygon_mm":[[4500,0],[8000,0],[8000,3000],[4500,3000]],
            "area_m2":10.5,
            "perimeter_m":13,
        }],
    }


def test_accepted_space_candidate_becomes_semantic_ifc_space_and_calculated_quantities():
    result=accept_space_candidates(_project(),_candidates(),{"decisions":[{
        "candidate_id":"SPACE-BOUNDARY-001","decision":"accept","confirmed_by_user":True,
        "storey_id":"GF","space_id":"GF-ROOM-01","name":"Living room",
        "room_use":"living_room","height_mm":2850,
    }]})
    model=build_architectural_bim(result["project"])
    room=next(item for item in model.elements if item.element_id=="GF:GF-ROOM-01")
    assert room.ifc_class=="IfcSpace"
    assert room.properties["floor_area_m2"]==12
    assert room.properties["volume_m3"]==34.2
    assert room.properties["room_use"]=="living_room"
    assert result["pending_candidate_ids"]==["SPACE-BOUNDARY-002"]


def test_room_use_requires_explicit_classification():
    with pytest.raises(SpaceCandidateAcceptanceError,match="room_use"):
        accept_space_candidates(_project(),_candidates(),{"decisions":[{
            "candidate_id":"SPACE-BOUNDARY-001","decision":"accept","confirmed_by_user":True,
            "storey_id":"GF","space_id":"R1","height_mm":2850,
        }]})


def test_space_promotion_requires_control_validated_pdf_scale():
    candidates=_candidates()
    candidates["calibration_status"]="calibrated_pending_independent_check"
    with pytest.raises(SpaceCandidateAcceptanceError,match="independent controls"):
        accept_space_candidates(_project(),candidates,{"decisions":[]})


def test_rejected_room_candidate_is_not_added_to_bim():
    result=accept_space_candidates(_project(),_candidates(),{"decisions":[{
        "candidate_id":"SPACE-BOUNDARY-001","decision":"reject"
    }]})
    assert result["project"]["building"]["storeys"][0]["spaces"]==[]
    assert result["rejected_candidate_ids"]==["SPACE-BOUNDARY-001"]


def test_invalid_reviewed_room_polygon_is_rejected():
    with pytest.raises(SpaceCandidateAcceptanceError,match="three vertices"):
        accept_space_candidates(_project(),_candidates(),{"decisions":[{
            "candidate_id":"SPACE-BOUNDARY-001","decision":"accept","confirmed_by_user":True,
            "storey_id":"GF","space_id":"R1","room_use":"living_room","height_mm":2850,
            "polygon_mm":[[0,0],[1,1]],
        }]})
