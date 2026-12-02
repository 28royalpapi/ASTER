"""Human-reviewed promotion of calibrated PDF room-boundary candidates into BIM."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping


class SpaceCandidateAcceptanceError(ValueError):
    """Raised when room/space boundary review is incomplete or inconsistent."""


def _load(path: str|Path, description: str)->dict[str,Any]:
    try:
        raw=json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError,json.JSONDecodeError) as exc:
        raise SpaceCandidateAcceptanceError(f"Cannot read {description}: {exc}") from exc
    if not isinstance(raw,dict):
        raise SpaceCandidateAcceptanceError(f"{description} root must be an object")
    return raw


def _positive(value:Any,field:str)->float:
    try:
        result=float(value)
    except (TypeError,ValueError) as exc:
        raise SpaceCandidateAcceptanceError(f"{field} must be numeric") from exc
    if not math.isfinite(result) or result<=0:
        raise SpaceCandidateAcceptanceError(f"{field} must be positive and finite")
    return result


def accept_space_candidates(
    project:Mapping[str,Any],
    candidate_report:Mapping[str,Any],
    decisions:Mapping[str,Any],
)->dict[str,Any]:
    if project.get("schema_version")!="1.0.0" or project.get("units")!="mm":
        raise SpaceCandidateAcceptanceError("Project must use ASTER architectural BIM schema 1.0.0 and millimetres")
    if candidate_report.get("status")!="space_candidate_detection_complete":
        raise SpaceCandidateAcceptanceError("Only a complete space-candidate report may be promoted")
    if candidate_report.get("calibration_status")!="calibrated_validated_by_control_points":
        raise SpaceCandidateAcceptanceError("Room candidates require scale calibration with passing independent controls")

    output_project=json.loads(json.dumps(project))
    building=output_project.get("building")
    if not isinstance(building,dict) or not isinstance(building.get("storeys"),list):
        raise SpaceCandidateAcceptanceError("Project building.storeys is required")
    storeys={str(item.get("storey_id")):item for item in building["storeys"] if isinstance(item,dict)}
    for storey in storeys.values():
        storey.setdefault("spaces",[])
    raw_candidates=candidate_report.get("candidates",[])
    if not isinstance(raw_candidates,list):
        raise SpaceCandidateAcceptanceError("candidate_report.candidates must be a list")
    by_id={}
    for item in raw_candidates:
        if not isinstance(item,Mapping):
            continue
        cid=str(item.get("candidate_id","")).strip()
        if not cid or cid in by_id:
            raise SpaceCandidateAcceptanceError("Candidate IDs must be non-empty and unique")
        by_id[cid]=item

    raw_decisions=decisions.get("decisions",[])
    if not isinstance(raw_decisions,list):
        raise SpaceCandidateAcceptanceError("decisions must be a list")
    decision_ids=set()
    accepted=[]
    rejected=[]
    pending=[]
    warnings=[]
    for index,decision in enumerate(raw_decisions):
        if not isinstance(decision,Mapping):
            raise SpaceCandidateAcceptanceError(f"decisions[{index}] must be an object")
        cid=str(decision.get("candidate_id","")).strip()
        if not cid or cid in decision_ids:
            raise SpaceCandidateAcceptanceError("Decision candidate IDs must be non-empty and unique")
        decision_ids.add(cid)
        candidate=by_id.get(cid)
        if candidate is None:
            raise SpaceCandidateAcceptanceError(f"Decision references unknown candidate {cid}")
        action=decision.get("decision")
        if action=="reject":
            rejected.append(cid)
            continue
        if action!="accept":
            raise SpaceCandidateAcceptanceError(f"{cid}: decision must be accept or reject")
        if decision.get("confirmed_by_user") is not True:
            raise SpaceCandidateAcceptanceError(f"{cid}: room boundary acceptance requires explicit user/reviewer confirmation")
        storey_id=str(decision.get("storey_id","")).strip()
        if storey_id not in storeys:
            raise SpaceCandidateAcceptanceError(f"{cid}: accepted room requires a known storey_id")
        space_id=str(decision.get("space_id","")).strip()
        if not space_id:
            raise SpaceCandidateAcceptanceError(f"{cid}: space_id is required")
        name=str(decision.get("name","")).strip() or space_id
        room_use=str(decision.get("room_use","")).strip()
        if not room_use:
            raise SpaceCandidateAcceptanceError(f"{cid}: room_use must be explicitly assigned")
        height=_positive(decision.get("height_mm"),f"{cid}.height_mm")
        offset=float(decision.get("base_offset_mm",0))
        if not math.isfinite(offset) or offset<0:
            raise SpaceCandidateAcceptanceError(f"{cid}.base_offset_mm must be non-negative and finite")
        polygon_raw=decision.get("polygon_mm",candidate.get("polygon_mm"))
        if not isinstance(polygon_raw,list) or len(polygon_raw)<3:
            raise SpaceCandidateAcceptanceError(f"{cid}: a polygon with at least three vertices is required")
        polygon=[]
        for point_index,point in enumerate(polygon_raw):
            if not isinstance(point,(list,tuple)) or len(point)!=2:
                raise SpaceCandidateAcceptanceError(f"{cid}: polygon vertex {point_index} is invalid")
            xy=[float(point[0]),float(point[1])]
            if not all(math.isfinite(value) for value in xy):
                raise SpaceCandidateAcceptanceError(f"{cid}: polygon vertex {point_index} is non-finite")
            polygon.append(xy)
        if len({(round(x,5),round(y,5)) for x,y in polygon})<3:
            raise SpaceCandidateAcceptanceError(f"{cid}: polygon requires three distinct vertices")
        storey=storeys[storey_id]
        storey.setdefault("spaces",[])
        if any(str(existing.get("id"))==space_id for existing in storey["spaces"] if isinstance(existing,Mapping)):
            raise SpaceCandidateAcceptanceError(f"{storey_id}: space ID {space_id} already exists")
        space={
            "id":space_id,
            "name":name,
            "room_use":room_use,
            "polygon_mm":polygon,
            "base_offset_mm":offset,
            "height_mm":height,
            "source_reference":(
                f"PDF page {candidate_report.get('source_page_number')}; "
                f"vector candidate {cid}; reviewer-confirmed"
            ),
            "source_candidate_id":cid,
        }
        storey["spaces"].append(space)
        accepted.append({"candidate_id":cid,"storey_id":storey_id,"space_id":space_id,"room_use":room_use})
    pending=sorted(set(by_id)-decision_ids)
    if pending:
        warnings.append(f"{len(pending)} room boundary candidates remain unreviewed and were not added to BIM.")
    return {
        "schema_version":"1.0.0",
        "status":"space_candidate_review_applied",
        "project":output_project,
        "accepted_spaces":accepted,
        "rejected_candidate_ids":sorted(rejected),
        "pending_candidate_ids":pending,
        "warnings":warnings,
        "limitations":[
            "Accepted spaces are architectural room-volume candidates, not verified occupancy, fire compartments or structural load areas.",
            "Floor area/perimeter/volume are calculated from the accepted polygon and height; they remain dependent on boundary interpretation and wall-face convention.",
            "No occupancy loads, fire classifications or structural design actions are inferred.",
        ],
    }


def accept_space_candidates_file(
    project_path:str|Path,
    candidate_path:str|Path,
    decisions_path:str|Path,
    output_path:str|Path,
)->dict[str,Any]:
    project=_load(project_path,"architectural project")
    candidates=_load(candidate_path,"space candidate report")
    decisions=_load(decisions_path,"space candidate decisions")
    result=accept_space_candidates(project,candidates,decisions)
    target=Path(output_path)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return result
