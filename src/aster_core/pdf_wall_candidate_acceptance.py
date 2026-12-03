"""Human-reviewed promotion of PDF wall-boundary candidates into ASTER BIM input.

No candidate is automatically accepted. The reviewer must explicitly confirm
storey, thickness, height, facade/material metadata and decision. Load-bearing
status remains unknown; architectural geometry is not structural proof.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping


class WallCandidateAcceptanceError(ValueError):
    """Raised when a wall candidate decision is incomplete or inconsistent."""


def _load(path: str | Path, description: str) -> dict[str, Any]:
    try:
        raw=json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError,json.JSONDecodeError) as exc:
        raise WallCandidateAcceptanceError(f"Cannot read {description}: {exc}") from exc
    if not isinstance(raw,dict):
        raise WallCandidateAcceptanceError(f"{description} root must be an object")
    return raw


def _positive(value: Any, field: str) -> float:
    try:
        result=float(value)
    except (TypeError,ValueError) as exc:
        raise WallCandidateAcceptanceError(f"{field} must be numeric") from exc
    if not math.isfinite(result) or result<=0:
        raise WallCandidateAcceptanceError(f"{field} must be positive and finite")
    return result



def _nonnegative(value: Any, field: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise WallCandidateAcceptanceError(f"{field} must be numeric") from exc
    if not math.isfinite(result) or result < 0:
        raise WallCandidateAcceptanceError(f"{field} must be non-negative and finite")
    return result


def promote_wall_candidates(
    project: Mapping[str, Any],
    candidate_report: Mapping[str, Any],
    decisions: Mapping[str, Any],
) -> dict[str, Any]:
    """Append only explicitly accepted wall candidates to their selected storey."""
    if project.get("schema_version")!="1.0.0" or project.get("units")!="mm":
        raise WallCandidateAcceptanceError("Project must use ASTER architectural BIM schema 1.0.0 and millimetres")
    if candidate_report.get("status")!="candidate_detection_complete":
        raise WallCandidateAcceptanceError("Only a complete wall-candidate report can be promoted")
    if candidate_report.get("calibration_status")!="calibrated_validated_by_control_points":
        raise WallCandidateAcceptanceError("Wall candidate report is not based on a control-validated drawing scale")

    project_copy=json.loads(json.dumps(project))
    building=project_copy.get("building")
    if not isinstance(building,dict) or not isinstance(building.get("storeys"),list):
        raise WallCandidateAcceptanceError("Project building.storeys is required")
    storey_by_id={str(item.get("storey_id")):item for item in building["storeys"] if isinstance(item,dict)}
    raw_candidates=candidate_report.get("candidates",[])
    if not isinstance(raw_candidates,list):
        raise WallCandidateAcceptanceError("candidate_report.candidates must be a list")
    candidate_by_id={}
    for candidate in raw_candidates:
        if not isinstance(candidate,Mapping):
            continue
        cid=str(candidate.get("candidate_id","")).strip()
        if not cid or cid in candidate_by_id:
            raise WallCandidateAcceptanceError("Candidate IDs must be non-empty and unique")
        candidate_by_id[cid]=candidate

    raw_decisions=decisions.get("decisions",[])
    if not isinstance(raw_decisions,list):
        raise WallCandidateAcceptanceError("decisions must be a list")
    decision_ids=set()
    added=[]
    rejected=[]
    warnings=[]
    for index,decision in enumerate(raw_decisions):
        if not isinstance(decision,Mapping):
            raise WallCandidateAcceptanceError(f"decisions[{index}] must be an object")
        cid=str(decision.get("candidate_id","")).strip()
        if not cid or cid in decision_ids:
            raise WallCandidateAcceptanceError("Decision candidate IDs must be non-empty and unique")
        decision_ids.add(cid)
        candidate=candidate_by_id.get(cid)
        if candidate is None:
            raise WallCandidateAcceptanceError(f"Decision references unknown candidate {cid}")
        action=decision.get("decision")
        if action=="reject":
            rejected.append(cid)
            continue
        if action!="accept":
            raise WallCandidateAcceptanceError(f"{cid}: decision must be accept or reject")
        if decision.get("confirmed_by_user") is not True:
            raise WallCandidateAcceptanceError(f"{cid}: acceptance must be explicitly confirmed by the user/reviewer")

        storey_id=str(decision.get("storey_id","")).strip()
        if storey_id not in storey_by_id:
            raise WallCandidateAcceptanceError(f"{cid}: accepted candidate requires a known storey_id")
        if not str(decision.get("wall_id","")).strip():
            raise WallCandidateAcceptanceError(f"{cid}: wall_id is required")
        wall_id=str(decision["wall_id"]).strip()

        if "wall_thickness_mm" in decision:
            thickness=_positive(decision["wall_thickness_mm"],f"{cid}.wall_thickness_mm")
            thickness_basis="reviewer_entered"
        elif decision.get("confirm_estimated_thickness") is True:
            thickness=_positive(candidate.get("estimated_separation_mm"),f"{cid}.estimated_separation_mm")
            thickness_basis="candidate_estimate_explicitly_confirmed"
        else:
            raise WallCandidateAcceptanceError(
                f"{cid}: provide wall_thickness_mm or explicitly set confirm_estimated_thickness=true"
            )
        height=_positive(decision.get("wall_height_mm"),f"{cid}.wall_height_mm")
        base_offset=float(decision.get("base_offset_mm",0))
        if not math.isfinite(base_offset) or base_offset<0:
            raise WallCandidateAcceptanceError(f"{cid}.base_offset_mm must be non-negative and finite")

        exterior=decision.get("exterior")
        if not isinstance(exterior,bool):
            raise WallCandidateAcceptanceError(f"{cid}: exterior must be explicitly true or false")
        facade=decision.get("facade")
        if exterior and facade not in {"front","rear","left","right"}:
            raise WallCandidateAcceptanceError(f"{cid}: exterior wall requires an explicit front/rear/left/right facade")
        if not exterior and facade is not None:
            raise WallCandidateAcceptanceError(f"{cid}: an interior wall must not receive a facade label")

        load_bearing=decision.get("load_bearing_status","unknown")
        if load_bearing not in {"unknown","not_load_bearing","proposed"}:
            raise WallCandidateAcceptanceError(
                f"{cid}: this architectural candidate workflow cannot set load_bearing_status to verified"
            )
        material=str(decision.get("material","unspecified")).strip() or "unspecified"
        wall_name=str(decision.get("name","")).strip() or wall_id
        openings=decision.get("openings",[])
        if not isinstance(openings,list):
            raise WallCandidateAcceptanceError(f"{cid}: openings must be a list")
        for opening_index,opening in enumerate(openings):
            if not isinstance(opening,Mapping):
                raise WallCandidateAcceptanceError(f"{cid}: openings[{opening_index}] must be an object")
            if not str(opening.get("id","")).strip():
                raise WallCandidateAcceptanceError(f"{cid}: openings[{opening_index}] requires an id")
            if opening.get("kind") not in {"door","window"}:
                raise WallCandidateAcceptanceError(f"{cid}: openings[{opening_index}] kind must be door or window")
            _nonnegative(opening.get("offset_mm"),f"{cid}.openings[{opening_index}].offset_mm")
            _positive(opening.get("width_mm"),f"{cid}.openings[{opening_index}].width_mm")
            _positive(opening.get("height_mm"),f"{cid}.openings[{opening_index}].height_mm")
            _nonnegative(opening.get("sill_mm",0),f"{cid}.openings[{opening_index}].sill_mm")
        start=candidate.get("centreline_start_mm")
        end=candidate.get("centreline_end_mm")
        if not isinstance(start,(list,tuple)) or len(start)!=2 or not isinstance(end,(list,tuple)) or len(end)!=2:
            raise WallCandidateAcceptanceError(f"{cid}: candidate centreline coordinates are invalid")
        start_xy=[float(start[0]),float(start[1])]
        end_xy=[float(end[0]),float(end[1])]
        if not all(math.isfinite(x) for x in start_xy+end_xy):
            raise WallCandidateAcceptanceError(f"{cid}: centreline contains non-finite coordinates")
        if math.dist(start_xy,end_xy)<=1e-6:
            raise WallCandidateAcceptanceError(f"{cid}: centreline has zero length")

        storey=storey_by_id[storey_id]
        storey.setdefault("walls",[])
        if any(str(item.get("id"))==wall_id for item in storey["walls"] if isinstance(item,Mapping)):
            raise WallCandidateAcceptanceError(f"{storey_id}: wall_id {wall_id} already exists")
        source_reference=(
            f"PDF page {candidate_report.get('source_page_number')}; "
            f"vector candidate {cid}; reviewer-confirmed"
        )
        wall={
            "id":wall_id,
            "name":wall_name,
            "points_mm":[start_xy,end_xy],
            "thickness_mm":thickness,
            "height_mm":height,
            "base_offset_mm":base_offset,
            "exterior":exterior,
            "facade":facade,
            "material":material,
            "load_bearing_status":load_bearing,
            "source_line_basis":"centreline",
            "source_reference":source_reference,
            "source_candidate_id":cid,
            "candidate_estimated_thickness_mm":candidate.get("estimated_separation_mm"),
            "confirmed_thickness_basis":thickness_basis,
            "openings":openings,
        }
        storey["walls"].append(wall)
        added.append({"candidate_id":cid,"storey_id":storey_id,"wall_id":wall_id})
        if load_bearing=="unknown":
            warnings.append(f"{wall_id}: load-bearing status remains unknown; structural analysis is required.")

    pending=sorted(set(candidate_by_id)-decision_ids)
    if pending:
        warnings.append(f"{len(pending)} candidates remain unreviewed and were not added to the BIM project.")
    return {
        "schema_version":"1.0.0",
        "status":"wall_candidate_review_applied",
        "project":project_copy,
        "added_walls":added,
        "rejected_candidate_ids":sorted(rejected),
        "pending_candidate_ids":pending,
        "warnings":warnings,
        "engineering_limitations":[
            "Accepted geometry is an architectural BIM wall only; it is not a verified load-bearing or structural wall.",
            "No column, beam, slab, foundation, reinforcement or code check is performed by candidate promotion.",
            "Opening geometry must be separately verified and assigned to the correct host wall.",
        ],
    }


def promote_wall_candidates_file(
    project_path: str | Path,
    candidate_path: str | Path,
    decisions_path: str | Path,
    output_path: str | Path,
) -> dict[str, Any]:
    project=_load(project_path,"architectural project")
    candidates=_load(candidate_path,"wall candidate report")
    decisions=_load(decisions_path,"wall candidate decisions")
    result=promote_wall_candidates(project,candidates,decisions)
    target=Path(output_path)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return result
