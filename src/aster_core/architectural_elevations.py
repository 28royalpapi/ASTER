"""Generate four evidence-based 2D facade elevations from reviewed architectural BIM walls.

Only explicitly accepted exterior walls with facade labels and validated openings
are used. Missing facades are reported as unavailable; geometry is never invented.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any,Mapping


class ArchitecturalElevationError(ValueError):
    """Raised when facade elevation geometry is inconsistent or incomplete."""


FACADES=("front","rear","left","right")


def _finite(value:Any,name:str)->float:
    try:
        result=float(value)
    except (TypeError,ValueError) as exc:
        raise ArchitecturalElevationError(f"{name} must be numeric") from exc
    if not math.isfinite(result):
        raise ArchitecturalElevationError(f"{name} must be finite")
    return result


def _positive(value:Any,name:str)->float:
    result=_finite(value,name)
    if result<=0:
        raise ArchitecturalElevationError(f"{name} must be positive")
    return result


def _wall_to_facade_record(
    wall:Mapping[str,Any],
    storey:Mapping[str,Any],
    facade:str,
    *,
    alignment_tolerance_mm:float,
)->dict[str,Any]|None:
    if wall.get("exterior") is not True or wall.get("facade")!=facade:
        return None
    points=wall.get("points_mm")
    if not isinstance(points,list) or len(points)!=2:
        raise ArchitecturalElevationError(f"{wall.get('id','wall')}: wall requires two centreline points")
    p0=points[0]
    p1=points[1]
    if not isinstance(p0,(list,tuple)) or len(p0)!=2 or not isinstance(p1,(list,tuple)) or len(p1)!=2:
        raise ArchitecturalElevationError(f"{wall.get('id','wall')}: invalid wall centreline")
    x0,y0=_finite(p0[0],"wall.x0"),_finite(p0[1],"wall.y0")
    x1,y1=_finite(p1[0],"wall.x1"),_finite(p1[1],"wall.y1")
    dx,dy=x1-x0,y1-y0
    length=math.hypot(dx,dy)
    if length<=1e-6:
        raise ArchitecturalElevationError(f"{wall.get('id','wall')}: zero-length wall")
    axis="x" if facade in {"front","rear"} else "y"
    off_axis=abs(dy) if axis=="x" else abs(dx)
    if off_axis>alignment_tolerance_mm:
        return {
            "wall_id":wall.get("id"),
            "status":"not_aligned_to_orthogonal_facade_axis",
            "facade":facade,
            "off_axis_deviation_mm":off_axis,
        }
    start_coord=x0 if axis=="x" else y0
    end_coord=x1 if axis=="x" else y1
    direction=1 if end_coord>=start_coord else -1
    facade_start=min(start_coord,end_coord)
    wall_length=abs(end_coord-start_coord)
    thickness=_positive(wall.get("thickness_mm"),"wall.thickness_mm")
    height=_positive(wall.get("height_mm"),"wall.height_mm")
    base_offset=_finite(wall.get("base_offset_mm",0),"wall.base_offset_mm")
    if base_offset<0:
        raise ArchitecturalElevationError(f"{wall.get('id','wall')}: base_offset_mm cannot be negative")
    elevation=_finite(storey.get("elevation_mm"),"storey.elevation_mm")
    z_bottom=elevation+base_offset
    z_top=z_bottom+height
    openings_raw=wall.get("openings",[])
    if not isinstance(openings_raw,list):
        raise ArchitecturalElevationError(f"{wall.get('id','wall')}: openings must be an array")
    openings=[]
    seen_openings=set()
    for opening in openings_raw:
        if not isinstance(opening,Mapping):
            raise ArchitecturalElevationError(f"{wall.get('id','wall')}: opening must be an object")
        opening_id=str(opening.get("id","")).strip()
        if not opening_id or opening_id in seen_openings:
            raise ArchitecturalElevationError(f"{wall.get('id','wall')}: opening IDs must be non-empty and unique")
        seen_openings.add(opening_id)
        kind=opening.get("kind")
        if kind not in {"door","window"}:
            raise ArchitecturalElevationError(f"{wall.get('id','wall')}/{opening_id}: kind must be door or window")
        offset=_finite(opening.get("offset_mm"),f"{opening_id}.offset_mm")
        width=_positive(opening.get("width_mm"),f"{opening_id}.width_mm")
        opening_height=_positive(opening.get("height_mm"),f"{opening_id}.height_mm")
        sill=_finite(opening.get("sill_mm",0),f"{opening_id}.sill_mm")
        if offset<0 or sill<0:
            raise ArchitecturalElevationError(f"{opening_id}: offset and sill cannot be negative")
        if offset+width>wall_length+1e-6:
            raise ArchitecturalElevationError(f"{opening_id}: opening exceeds host wall length")
        if sill+opening_height>height+1e-6:
            raise ArchitecturalElevationError(f"{opening_id}: opening exceeds host wall height")
        local_from_low=offset if direction>0 else wall_length-offset-width
        openings.append({
            "opening_id":opening_id,
            "kind":kind,
            "x_start_mm":facade_start+local_from_low,
            "x_end_mm":facade_start+local_from_low+width,
            "z_bottom_mm":z_bottom+sill,
            "z_top_mm":z_bottom+sill+opening_height,
            "width_mm":width,
            "height_mm":opening_height,
            "sill_mm":sill,
        })
    return {
        "wall_id":str(wall.get("id","")),
        "storey_id":str(storey.get("storey_id","")),
        "facade":facade,
        "axis":axis,
        "x_start_mm":facade_start,
        "x_end_mm":facade_start+wall_length,
        "z_bottom_mm":z_bottom,
        "z_top_mm":z_top,
        "wall_length_mm":wall_length,
        "thickness_mm":thickness,
        "material":wall.get("material","unspecified"),
        "load_bearing_status":wall.get("load_bearing_status","unknown"),
        "openings":openings,
    }


def _svg_for_facade(
    facade:str,
    walls:list[dict[str,Any]],
    levels:list[dict[str,Any]],
)->str:
    if not walls:
        return ""
    min_x=min(item["x_start_mm"] for item in walls)
    max_x=max(item["x_end_mm"] for item in walls)
    min_z=min(0.0,min(item["z_bottom_mm"] for item in walls))
    max_z=max(item["z_top_mm"] for item in walls)
    margin=300.0
    width=max(1.0,max_x-min_x+2*margin)
    height=max(1.0,max_z-min_z+2*margin)
    def px(x:float)->float:
        return x-min_x+margin
    def py(z:float)->float:
        return max_z-z+margin
    items=[
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.3f}mm" height="{height:.3f}mm" viewBox="0 0 {width:.3f} {height:.3f}">',
        f'<title>{facade.title()} facade elevation</title>',
        '<rect x="0" y="0" width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{margin:.3f}" y="45" font-size="32" font-family="sans-serif">{facade.upper()} ELEVATION</text>',
    ]
    for level in levels:
        z=level["elevation_mm"]
        if min_z-1e-6<=z<=max_z+1e-6:
            y=py(z)
            items.append(f'<line x1="0" y1="{y:.3f}" x2="{width:.3f}" y2="{y:.3f}" stroke="#9aa3ad" stroke-dasharray="12 8" stroke-width="2"/>')
            items.append(f'<text x="12" y="{y-8:.3f}" font-size="18" font-family="sans-serif">{level["storey_id"]} {z:.0f} mm</text>')
    for wall in walls:
        x=px(wall["x_start_mm"])
        y=py(wall["z_top_mm"])
        w=wall["wall_length_mm"]
        h=wall["z_top_mm"]-wall["z_bottom_mm"]
        items.append(f'<rect x="{x:.3f}" y="{y:.3f}" width="{w:.3f}" height="{h:.3f}" fill="#d9dee5" stroke="#1f2937" stroke-width="4"/>')
        items.append(f'<text x="{x+12:.3f}" y="{y+24:.3f}" font-size="16" font-family="sans-serif">{wall["wall_id"]}</text>')
        for opening in wall["openings"]:
            ox=px(opening["x_start_mm"])
            oy=py(opening["z_top_mm"])
            ow=opening["width_mm"]
            oh=opening["height_mm"]
            items.append(f'<rect x="{ox:.3f}" y="{oy:.3f}" width="{ow:.3f}" height="{oh:.3f}" fill="#ffffff" stroke="#111827" stroke-width="4"/>')
            if opening["kind"]=="window":
                mid=oy+oh/2
                items.append(f'<line x1="{ox:.3f}" y1="{mid:.3f}" x2="{ox+ow:.3f}" y2="{mid:.3f}" stroke="#111827" stroke-width="3"/>')
                items.append(f'<line x1="{ox+ow/2:.3f}" y1="{oy:.3f}" x2="{ox+ow/2:.3f}" y2="{oy+oh:.3f}" stroke="#111827" stroke-width="3"/>')
            else:
                items.append(f'<line x1="{ox+ow:.3f}" y1="{oy:.3f}" x2="{ox+ow:.3f}" y2="{oy+oh:.3f}" stroke="#111827" stroke-width="3"/>')
            items.append(f'<text x="{ox+4:.3f}" y="{oy+18:.3f}" font-size="14" font-family="sans-serif">{opening["opening_id"]} {opening["kind"]}</text>')
    items.append("</svg>")
    return "\n".join(items)


def generate_four_facade_elevations(
    architectural_project:Mapping[str,Any],
    *,
    alignment_tolerance_mm:float=5.0,
)->dict[str,Any]:
    if architectural_project.get("schema_version")!="1.0.0" or architectural_project.get("units")!="mm":
        raise ArchitecturalElevationError("Architectural project must use ASTER BIM schema 1.0.0 and mm units")
    if not math.isfinite(alignment_tolerance_mm) or alignment_tolerance_mm<0:
        raise ArchitecturalElevationError("alignment_tolerance_mm must be non-negative")
    building=architectural_project.get("building")
    if not isinstance(building,Mapping) or not isinstance(building.get("storeys"),list):
        raise ArchitecturalElevationError("building.storeys is required")
    storeys=building["storeys"]
    if building.get("storey_confirmation") not in {"single_storey_confirmed","multi_storey_confirmed"}:
        raise ArchitecturalElevationError("Storey count must be confirmed before facade generation")
    levels=[]
    facades={key:[] for key in FACADES}
    skipped={key:[] for key in FACADES}
    for storey in storeys:
        if not isinstance(storey,Mapping):
            raise ArchitecturalElevationError("Each storey must be an object")
        storey_id=str(storey.get("storey_id","")).strip()
        if not storey_id:
            raise ArchitecturalElevationError("Every storey requires storey_id")
        elevation=_finite(storey.get("elevation_mm"),f"{storey_id}.elevation_mm")
        height=_positive(storey.get("height_mm"),f"{storey_id}.height_mm")
        levels.append({"storey_id":storey_id,"elevation_mm":elevation,"top_elevation_mm":elevation+height})
        walls=storey.get("walls",[])
        if not isinstance(walls,list):
            raise ArchitecturalElevationError(f"{storey_id}.walls must be an array")
        for wall in walls:
            if not isinstance(wall,Mapping) or wall.get("exterior") is not True:
                continue
            facade=wall.get("facade")
            if facade not in FACADES:
                continue
            record=_wall_to_facade_record(wall,storey,facade,alignment_tolerance_mm=alignment_tolerance_mm)
            if record is None:
                continue
            if record.get("status")=="not_aligned_to_orthogonal_facade_axis":
                skipped[facade].append(record)
            else:
                facades[facade].append(record)
    output={}
    for facade in FACADES:
        walls=sorted(facades[facade],key=lambda item:(item["z_bottom_mm"],item["x_start_mm"],item["wall_id"]))
        status="elevation_generated" if walls else "facade_unavailable_no_confirmed_aligned_walls"
        output[facade]={
            "facade":facade,
            "status":status,
            "wall_count":len(walls),
            "opening_count":sum(len(item["openings"]) for item in walls),
            "walls":walls,
            "skipped_wall_candidates":skipped[facade],
            "svg":_svg_for_facade(facade,walls,levels),
        }
    return {
        "schema_version":"1.0.0",
        "project_id":architectural_project.get("project_id"),
        "status":"four_facade_generation_complete",
        "storey_levels":levels,
        "facades":output,
        "limitations":[
            "Only explicitly accepted exterior walls with front/rear/left/right labels are used.",
            "Wall segments must be aligned with the global x axis for front/rear or global y axis for left/right; rotated buildings require a verified facade coordinate transform.",
            "Door/window positions and sizes come from accepted host-wall opening records. No openings are inferred from an unreviewed image.",
            "A missing facade is reported unavailable; geometry is not mirrored or invented.",
            "This is an architectural facade elevation, not a structural elevation or code design drawing.",
        ],
    }


def generate_four_facade_elevations_file(
    input_path:str|Path,
    output_dir:str|Path,
    *,
    alignment_tolerance_mm:float=5.0,
)->dict[str,Any]:
    try:
        project=json.loads(Path(input_path).read_text(encoding="utf-8"))
    except (OSError,json.JSONDecodeError) as exc:
        raise ArchitecturalElevationError(f"Cannot read architectural BIM project: {exc}") from exc
    if not isinstance(project,Mapping):
        raise ArchitecturalElevationError("Architectural BIM project root must be an object")
    result=generate_four_facade_elevations(project,alignment_tolerance_mm=alignment_tolerance_mm)
    folder=Path(output_dir)
    folder.mkdir(parents=True,exist_ok=True)
    (folder/"facades.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for facade,data in result["facades"].items():
        if data["svg"]:
            (folder/f"{facade}.svg").write_text(data["svg"],encoding="utf-8")
    return result
