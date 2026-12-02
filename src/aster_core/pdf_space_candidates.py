"""Reviewable room/space boundary candidates from calibrated closed PDF paths."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence


class SpaceBoundaryError(ValueError):
    """Raised when calibrated room-boundary geometry is invalid or unavailable."""


def _point(value: Any, description: str) -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise SpaceBoundaryError(f"{description} must contain two coordinates")
    try:
        result = (float(value[0]), float(value[1]))
    except (TypeError, ValueError) as exc:
        raise SpaceBoundaryError(f"{description} must be numeric") from exc
    if not all(math.isfinite(x) for x in result):
        raise SpaceBoundaryError(f"{description} must be finite")
    return result


def _cross(a, b, c) -> float:
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def _segments_intersect(a, b, c, d, tolerance=1e-8) -> bool:
    c1, c2, c3, c4 = _cross(a,b,c), _cross(a,b,d), _cross(c,d,a), _cross(c,d,b)
    return (
        ((c1 > tolerance and c2 < -tolerance) or (c1 < -tolerance and c2 > tolerance))
        and ((c3 > tolerance and c4 < -tolerance) or (c3 < -tolerance and c4 > tolerance))
    )


def _polygon_properties(points: Sequence[tuple[float,float]]) -> tuple[float,float,tuple[float,float,float,float]]:
    area2=0.0
    perimeter=0.0
    for i,a in enumerate(points):
        b=points[(i+1)%len(points)]
        area2+=a[0]*b[1]-b[0]*a[1]
        perimeter+=math.dist(a,b)
    xs=[p[0] for p in points]
    ys=[p[1] for p in points]
    return abs(area2)/2.0, perimeter, (min(xs),min(ys),max(xs),max(ys))


def _has_self_intersection(points: Sequence[tuple[float,float]]) -> bool:
    count=len(points)
    for i in range(count):
        a,b=points[i],points[(i+1)%count]
        for j in range(i+1,count):
            if j==i or j==(i+1)%count or (j+1)%count==i:
                continue
            c,d=points[j],points[(j+1)%count]
            if _segments_intersect(a,b,c,d):
                return True
    return False


def _load(path: str|Path) -> dict[str,Any]:
    try:
        raw=json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError,json.JSONDecodeError) as exc:
        raise SpaceBoundaryError(f"Cannot read calibrated PDF vector geometry: {exc}") from exc
    if not isinstance(raw,dict):
        raise SpaceBoundaryError("Calibrated PDF vector geometry root must be an object")
    return raw


def detect_space_boundary_candidates(
    calibrated_geometry: Mapping[str,Any],
    *,
    min_area_m2: float=1.0,
    max_area_m2: float=1000.0,
    min_perimeter_m: float=3.0,
    max_vertices: int=500,
    max_candidates: int=10000,
) -> dict[str,Any]:
    if calibrated_geometry.get("status")!="calibrated_validated_by_control_points":
        raise SpaceBoundaryError("Room boundary detection requires scale calibration with passing independent controls")
    if calibrated_geometry.get("design_use_status")!="scale_validated_pending_geometry_semantics":
        raise SpaceBoundaryError("Drawing scale calibration is not validated for geometry screening")
    if not 0<min_area_m2<max_area_m2:
        raise SpaceBoundaryError("Area interval must be positive and increasing")
    if min_perimeter_m<=0 or max_vertices<3 or max_candidates<1:
        raise SpaceBoundaryError("Perimeter and geometry limits must be positive")
    paths=calibrated_geometry.get("paths",[])
    if not isinstance(paths,list):
        raise SpaceBoundaryError("paths must be a list")

    candidates=[]
    rejection_counts={"open_path":0,"too_few_vertices":0,"too_many_vertices":0,"self_intersection":0,"invalid_area":0,"outside_area_range":0,"short_perimeter":0}
    for path in paths:
        if not isinstance(path,Mapping):
            continue
        if not path.get("closed",False):
            rejection_counts["open_path"]+=1
            continue
        raw_points=path.get("points_model_mm",[])
        if not isinstance(raw_points,list) or len(raw_points)<3:
            rejection_counts["too_few_vertices"]+=1
            continue
        try:
            points=[_point(value,str(path.get("subpath_id","path"))) for value in raw_points]
        except SpaceBoundaryError:
            rejection_counts["invalid_area"]+=1
            continue
        if len(points)>1 and math.dist(points[0],points[-1])<=1e-5:
            points.pop()
        # Remove consecutive duplicate vertices created by PDF path flattening.
        compact=[]
        for point in points:
            if not compact or math.dist(compact[-1],point)>1e-5:
                compact.append(point)
        points=compact
        if len(points)<3:
            rejection_counts["too_few_vertices"]+=1
            continue
        if len(points)>max_vertices:
            rejection_counts["too_many_vertices"]+=1
            continue
        if _has_self_intersection(points):
            rejection_counts["self_intersection"]+=1
            continue
        area_mm2,perimeter_mm,bbox=_polygon_properties(points)
        area_m2=area_mm2/1_000_000
        perimeter_m=perimeter_mm/1000
        if area_m2<=1e-6:
            rejection_counts["invalid_area"]+=1
            continue
        if not min_area_m2<=area_m2<=max_area_m2:
            rejection_counts["outside_area_range"]+=1
            continue
        if perimeter_m<min_perimeter_m:
            rejection_counts["short_perimeter"]+=1
            continue
        path_id=str(path.get("subpath_id","")).strip()
        if not path_id:
            continue
        digest=hashlib.sha256(path_id.encode("utf-8")).hexdigest()[:16]
        candidates.append({
            "candidate_id":f"SPACE-BOUNDARY-{digest}",
            "source_subpath_id":path_id,
            "polygon_mm":[[round(x,5),round(y,5)] for x,y in points],
            "area_m2":round(area_m2,5),
            "perimeter_m":round(perimeter_m,5),
            "bounding_box_mm":[round(x,5) for x in bbox],
            "vertex_count":len(points),
            "status":"candidate_requires_human_room_review",
            "caution":"Closed outlines may be rooms, shafts, furniture, details, hatches or symbols. Confirm the room boundary and clear inside area against the complete plan.",
        })
        if len(candidates)>=max_candidates:
            break
    candidates.sort(key=lambda item:(item["area_m2"],item["candidate_id"]))
    return {
        "schema_version":"1.0.0",
        "status":"space_candidate_detection_complete",
        "source_page_number":calibrated_geometry.get("source_page_number"),
        "source_sidecar":calibrated_geometry.get("source_sidecar"),
        "calibration_status":calibrated_geometry.get("status"),
        "candidate_count":len(candidates),
        "parameters":{"min_area_m2":min_area_m2,"max_area_m2":max_area_m2,"min_perimeter_m":min_perimeter_m,"max_vertices":max_vertices,"max_candidates":max_candidates},
        "rejection_counts":rejection_counts,
        "candidates":candidates,
        "limitations":[
            "Closed geometry is not automatically a room; semantic classification requires review.",
            "The polygon area is geometric plan area, not net floor area after wall thickness, shafts or construction tolerances unless those boundaries are correctly supplied.",
            "No room-use, occupancy, structural load, fire compartment or building-code designation is inferred.",
        ],
    }


def detect_space_boundary_candidates_file(
    calibrated_path: str|Path,
    output_path: str|Path,
    **parameters:Any,
)->dict[str,Any]:
    raw=_load(calibrated_path)
    result=detect_space_boundary_candidates(raw,**parameters)
    target=Path(output_path)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return result
