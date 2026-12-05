"""Coordinate multiple 2D frame analyses across a building structural grid.

This produces an explicitly selected set of independent X/Y elevation-frame
analyses. It is not a fully coupled 3D frame solver and does not model diaphragm
compatibility, torsion, spatial joints or global 3D stability.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any,Mapping

from .frame2d import analyze_frame2d,load_frame_model
from .frame2d_builder import FrameBuilderError,build_frame2d_from_architectural_grid


class BuildingFrameSetError(ValueError):
    """Raised when grid-line coverage or frame-scheme data are invalid."""


def _unique_grid_lines(project:Mapping[str,Any],axis:str)->list[float]:
    grid=project.get("structural_grid")
    if not isinstance(grid,Mapping):
        raise BuildingFrameSetError("Architectural project structural_grid is required")
    key="y_axes_mm" if axis=="x" else "x_axes_mm"
    raw=grid.get(key)
    if not isinstance(raw,list):
        raise BuildingFrameSetError(f"structural_grid.{key} must be an array")
    try:
        values=sorted(set(float(value) for value in raw))
    except (TypeError,ValueError) as exc:
        raise BuildingFrameSetError(f"structural_grid.{key} must contain numeric coordinates") from exc
    if not values:
        raise BuildingFrameSetError(f"structural_grid.{key} is empty")
    return values


def analyse_building_frame_set(
    architectural_project:Mapping[str,Any],
    scheme:Mapping[str,Any],
    *,
    free_dof_limit:int=300,
)->dict[str,Any]:
    if scheme.get("schema_version")!="1.0.0":
        raise BuildingFrameSetError("Building frame set scheme schema_version must be 1.0.0")
    selected=scheme.get("frame_lines")
    if not isinstance(selected,list) or not selected:
        raise BuildingFrameSetError("frame_lines must explicitly enumerate at least one x/y grid frame")
    exclusions=scheme.get("excluded_grid_lines",[])
    if not isinstance(exclusions,list):
        raise BuildingFrameSetError("excluded_grid_lines must be an array")
    excluded={}
    for item in exclusions:
        if not isinstance(item,Mapping):
            raise BuildingFrameSetError("Each excluded grid line must be an object")
        axis=item.get("frame_axis")
        index=item.get("grid_line_index")
        reason=str(item.get("reason","")).strip()
        if axis not in {"x","y"} or not isinstance(index,int) or isinstance(index,bool) or index<0 or not reason:
            raise BuildingFrameSetError("Excluded grid line requires frame_axis, non-negative grid_line_index and reason")
        key=(axis,index)
        if key in excluded:
            raise BuildingFrameSetError(f"Duplicate excluded grid line {key}")
        excluded[key]=reason

    sections={
        "column_section":scheme.get("column_section"),
        "beam_section":scheme.get("beam_section"),
    }
    base_support_definition=scheme.get("base_support_definition")
    member_connection_definition=scheme.get("member_connection_definition")
    if not isinstance(base_support_definition,Mapping):
        raise BuildingFrameSetError("base_support_definition must include verified project support evidence")
    if not isinstance(member_connection_definition,Mapping):
        raise BuildingFrameSetError("member_connection_definition must include verified project member-end evidence")
    load_cases=scheme.get("load_cases")
    combinations=scheme.get("load_combinations",[])
    if not isinstance(combinations,list):
        raise BuildingFrameSetError("load_combinations must be an array")

    total_grid_lines={}
    for axis in ("x","y"):
        total_grid_lines[axis]=len(_unique_grid_lines(architectural_project,axis))
    selected_keys=set()
    for item in selected:
        if not isinstance(item,Mapping):
            raise BuildingFrameSetError("Each frame_lines entry must be an object")
        axis=item.get("frame_axis")
        index=item.get("grid_line_index")
        if axis not in {"x","y"} or not isinstance(index,int) or isinstance(index,bool):
            raise BuildingFrameSetError("Each frame line requires frame_axis x/y and integer grid_line_index")
        if not 0<=index<total_grid_lines[axis]:
            raise BuildingFrameSetError(f"Selected {axis} frame grid_line_index {index} is outside the structural grid")
        key=(axis,index)
        if key in selected_keys:
            raise BuildingFrameSetError(f"Duplicate selected grid frame {key}")
        selected_keys.add(key)
        if key in excluded:
            raise BuildingFrameSetError(f"Grid line {key} cannot be both selected and excluded")

    coverage=[]
    for axis in ("x","y"):
        for index in range(total_grid_lines[axis]):
            key=(axis,index)
            if key in selected_keys:
                status="selected_for_2d_analysis"
                reason=""
            elif key in excluded:
                status="explicitly_excluded"
                reason=excluded[key]
            else:
                raise BuildingFrameSetError(
                    f"Grid line {key} is neither selected nor explicitly excluded with a reason"
                )
            coverage.append({
                "frame_axis":axis,
                "grid_line_index":index,
                "status":status,
                "exclusion_reason":reason,
            })

    frames=[]
    for item in selected:
        axis=item["frame_axis"]
        index=item["grid_line_index"]
        node_loads=item.get("node_loads",[])
        member_loads=item.get("member_loads",[])
        frame_combinations=item.get("load_combinations",combinations)
        frame_scheme={
            "schema_version":"1.0.0",
            "model_id":str(item.get("model_id","")).strip() or f"{architectural_project.get('project_id','ASTER')}-FRAME-{axis.upper()}-{index}",
            "frame_axis":axis,
            "grid_line_index":index,
            "base_support_definition":base_support_definition,
            "member_connection_definition":member_connection_definition,
            "column_section":sections["column_section"],
            "beam_section":sections["beam_section"],
            "load_cases":load_cases,
            "load_combinations":frame_combinations,
            "node_loads":node_loads,
            "member_loads":member_loads,
        }
        try:
            built=build_frame2d_from_architectural_grid(architectural_project,frame_scheme)
            model=load_frame_model(built["frame_model"])
            analysis=analyze_frame2d(model,free_dof_limit=free_dof_limit)
        except (FrameBuilderError,ValueError) as exc:
            raise BuildingFrameSetError(f"Frame {axis}/{index} could not be built or analysed: {exc}") from exc
        has_loads=bool(node_loads or member_loads)
        frames.append({
            "frame_axis":axis,
            "grid_line_index":index,
            "fixed_grid_line_coordinate_mm":built["fixed_grid_line_coordinate_mm"],
            "status":"analysis_complete",
            "load_input_status":"explicit_loads_supplied" if has_loads else "no_explicit_loads_supplied",
            "builder":built,
            "analysis":analysis,
        })

    return {
        "schema_version":"1.0.0",
        "project_id":architectural_project.get("project_id"),
        "status":"building_frame_set_analysis_complete",
        "engineering_use_status":"independent_2d_plane_frames_only_not_complete_3d_building_analysis_or_design_approval",
        "grid_line_coverage":coverage,
        "selected_frame_count":len(frames),
        "excluded_grid_line_count":sum(1 for item in coverage if item["status"]=="explicitly_excluded"),
        "frames":frames,
        "limitations":[
            "Each elevation frame is solved independently; no spatial node/joint compatibility or 3D stiffness matrix is assembled.",
            "Floor diaphragms, torsion, out-of-plane frame participation, accidental eccentricity and global 3D stability are not analysed.",
            "Section properties, verified support idealisation, verified member-end assumptions, load cases and loads are explicit inputs. Loads are not inferred from architectural room areas or wall lines.",
            "No BS/Eurocode combinations or member resistance checks are generated by this coordinator.",
            "A complete building design requires a validated coupled 3D model, code-specific design checks, geotechnical/foundation interaction and qualified independent review.",
        ],
    }


def analyse_building_frame_set_file(
    project_path:str|Path,
    scheme_path:str|Path,
    output_path:str|Path,
    *,
    free_dof_limit:int=300,
)->dict[str,Any]:
    try:
        project=json.loads(Path(project_path).read_text(encoding="utf-8"))
        scheme=json.loads(Path(scheme_path).read_text(encoding="utf-8"))
    except (OSError,json.JSONDecodeError) as exc:
        raise BuildingFrameSetError(f"Cannot read building frame set inputs: {exc}") from exc
    if not isinstance(project,Mapping) or not isinstance(scheme,Mapping):
        raise BuildingFrameSetError("Architectural project and building frame scheme must be JSON objects")
    result=analyse_building_frame_set(project,scheme,free_dof_limit=free_dof_limit)
    target=Path(output_path)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return result
