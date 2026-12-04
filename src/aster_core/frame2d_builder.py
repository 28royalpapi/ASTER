"""Build a 2D analysis-frame input from an explicit architectural structural grid.

The builder creates analysis geometry from reviewed grid/level data and explicitly
supplied beam/column section properties. It does not design, size or approve any
member and does not infer loads.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping

from .frame2d import FrameAnalysisError, load_frame_model
from .support_boundary_conditions import BoundaryConditionError, resolve_support, validate_member_end_condition


class FrameBuilderError(ValueError):
    """Raised when the reviewed structural grid cannot form a frame input."""


def _number(value:Any,field:str)->float:
    try:
        result=float(value)
    except (TypeError,ValueError) as exc:
        raise FrameBuilderError(f"{field} must be numeric") from exc
    if not math.isfinite(result):
        raise FrameBuilderError(f"{field} must be finite")
    return result


def _positive(value:Any,field:str)->float:
    result=_number(value,field)
    if result<=0:
        raise FrameBuilderError(f"{field} must be positive")
    return result


def _section(section:Any,name:str)->dict[str,Any]:
    if not isinstance(section,Mapping):
        raise FrameBuilderError(f"{name} section properties must be an object")
    status=section.get("property_status")
    if status not in {"verified","assumed","illustrative"}:
        raise FrameBuilderError(f"{name} property_status must be verified, assumed or illustrative")
    source=str(section.get("source_reference","")).strip()
    if not source:
        raise FrameBuilderError(f"{name} source_reference is required")
    return {
        "elastic_modulus_n_per_mm2":_positive(section.get("elastic_modulus_n_per_mm2"),f"{name}.elastic_modulus_n_per_mm2"),
        "area_mm2":_positive(section.get("area_mm2"),f"{name}.area_mm2"),
        "inertia_mm4":_positive(section.get("inertia_mm4"),f"{name}.inertia_mm4"),
        "property_status":status,
        "source_reference":source,
        "section_id":str(section.get("section_id",name.upper())).strip() or name.upper(),
    }


def _load_cases(raw:Any)->list[dict[str,Any]]:
    if not isinstance(raw,list) or not raw:
        raise FrameBuilderError("load_cases must contain at least one explicit load case")
    seen=set()
    result=[]
    for item in raw:
        if not isinstance(item,Mapping):
            raise FrameBuilderError("each load case must be an object")
        cid=str(item.get("load_case_id","")).strip()
        if not cid or cid in seen:
            raise FrameBuilderError("load_case_id values must be non-empty and unique")
        seen.add(cid)
        result.append({"load_case_id":cid,"name":str(item.get("name",cid))})
    return result


def build_frame2d_from_architectural_grid(
    architectural_project:Mapping[str,Any],
    scheme:Mapping[str,Any],
)->dict[str,Any]:
    if architectural_project.get("schema_version")!="1.0.0" or architectural_project.get("units")!="mm":
        raise FrameBuilderError("architectural project must use schema 1.0.0 and millimetres")
    if scheme.get("schema_version")!="1.0.0":
        raise FrameBuilderError("frame scheme schema_version must be 1.0.0")
    project_id=str(architectural_project.get("project_id","")).strip()
    if not project_id:
        raise FrameBuilderError("architectural project_id is required")
    building=architectural_project.get("building")
    if not isinstance(building,Mapping):
        raise FrameBuilderError("architectural_project.building is required")
    storeys=building.get("storeys",[])
    if not isinstance(storeys,list) or not storeys:
        raise FrameBuilderError("at least one confirmed storey is required")
    if building.get("storey_confirmation") not in {"single_storey_confirmed","multi_storey_confirmed"}:
        raise FrameBuilderError("storey count must be confirmed before creating a structural frame")

    storey_levels=[]
    storey_top_levels=[]
    for item in storeys:
        if not isinstance(item,Mapping):
            raise FrameBuilderError("each storey must be an object")
        sid=str(item.get("storey_id","")).strip()
        if not sid:
            raise FrameBuilderError("every storey requires storey_id")
        elevation=_number(item.get("elevation_mm"),f"{sid}.elevation_mm")
        height=_positive(item.get("height_mm"),f"{sid}.height_mm")
        storey_levels.append(elevation)
        storey_top_levels.append(elevation+height)
    levels=sorted(set(storey_levels+storey_top_levels))
    if len(levels)<2:
        raise FrameBuilderError("at least two distinct vertical levels are required")
    if any(b-a<=1e-6 for a,b in zip(levels,levels[1:])):
        raise FrameBuilderError("vertical level sequence is invalid")

    grid=architectural_project.get("structural_grid")
    if not isinstance(grid,Mapping):
        raise FrameBuilderError("architectural project has no structural_grid")
    frame_axis=scheme.get("frame_axis")
    if frame_axis not in {"x","y"}:
        raise FrameBuilderError("frame_axis must be x or y")
    span_axis_key="x_axes_mm" if frame_axis=="x" else "y_axes_mm"
    fixed_axis_key="y_axes_mm" if frame_axis=="x" else "x_axes_mm"
    span_coords_raw=grid.get(span_axis_key,[])
    fixed_coords_raw=grid.get(fixed_axis_key,[])
    if not isinstance(span_coords_raw,list) or not isinstance(fixed_coords_raw,list):
        raise FrameBuilderError("structural grid axes must be arrays")
    span_coords=sorted(set(_number(value,span_axis_key) for value in span_coords_raw))
    fixed_coords=sorted(set(_number(value,fixed_axis_key) for value in fixed_coords_raw))
    if len(span_coords)<2:
        raise FrameBuilderError(f"{span_axis_key} must contain at least two distinct grid coordinates")
    line_index=scheme.get("grid_line_index")
    if not isinstance(line_index,int) or isinstance(line_index,bool) or not 0<=line_index<len(fixed_coords):
        raise FrameBuilderError("grid_line_index must select one existing orthogonal grid line")
    fixed_coordinate=fixed_coords[line_index]

    base_support_definition=scheme.get("base_support_definition")
    if not isinstance(base_support_definition,Mapping):
        raise FrameBuilderError("base_support_definition must include an explicit support idealisation and verified evidence")
    try:
        boundary_condition_resolution=resolve_support(base_support_definition,context="project")
    except BoundaryConditionError as exc:
        raise FrameBuilderError(f"Base support evidence/idealisation is invalid: {exc}") from exc
    restraints=boundary_condition_resolution["restraints"]
    if not restraints["ux"] and not restraints["uy"] and not restraints["rz"]:
        raise FrameBuilderError("A completely free base support cannot be used to generate this frame")

    member_connection_definition=scheme.get("member_connection_definition")
    if not isinstance(member_connection_definition,Mapping):
        raise FrameBuilderError("member_connection_definition must explicitly evidence the frame's member-end idealisation")
    try:
        member_connection_resolution=validate_member_end_condition({
            "member_id":"ALL_FRAME_MEMBERS",
            "start_end_condition":member_connection_definition.get("start_end_condition"),
            "end_end_condition":member_connection_definition.get("end_end_condition"),
            "basis":member_connection_definition.get("basis"),
        },context="project")
    except BoundaryConditionError as exc:
        raise FrameBuilderError(f"Member connection idealisation/evidence is invalid: {exc}") from exc

    column_section=_section(scheme.get("column_section"),"column")
    beam_section=_section(scheme.get("beam_section"),"beam")
    load_cases=_load_cases(scheme.get("load_cases"))
    load_case_ids={item["load_case_id"] for item in load_cases}
    combinations=scheme.get("load_combinations",[])
    if not isinstance(combinations,list):
        raise FrameBuilderError("load_combinations must be a list")

    nodes=[]
    node_ids=[]
    node_loads=scheme.get("node_loads",[])
    member_loads=scheme.get("member_loads",[])
    if not isinstance(node_loads,list) or not isinstance(member_loads,list):
        raise FrameBuilderError("node_loads and member_loads must be arrays")
    node_load_map={}
    for record in node_loads:
        if not isinstance(record,Mapping):
            raise FrameBuilderError("each node load record must be an object")
        key=(record.get("grid_index"),record.get("level_index"),record.get("load_case_id"))
        if not isinstance(key[0],int) or not isinstance(key[1],int):
            raise FrameBuilderError("node load requires integer grid_index and level_index")
        if key[2] not in load_case_ids:
            raise FrameBuilderError(f"node load references unknown case {key[2]}")
        if not 0<=key[0]<len(span_coords) or not 0<=key[1]<len(levels):
            raise FrameBuilderError(f"node load grid/level index is outside the generated frame")
        values={
            "fx_n":_number(record.get("fx_n",0),"node_load.fx_n"),
            "fy_n":_number(record.get("fy_n",0),"node_load.fy_n"),
            "mz_n_mm":_number(record.get("mz_n_mm",0),"node_load.mz_n_mm"),
        }
        if key in node_load_map:
            raise FrameBuilderError(f"duplicate nodal load record for grid_index={key[0]}, level_index={key[1]}, load_case_id={key[2]}")
        node_load_map[key]=values

    member_load_map={}
    for record in member_loads:
        if not isinstance(record,Mapping):
            raise FrameBuilderError("each member load record must be an object")
        mid=str(record.get("member_id","")).strip()
        case=str(record.get("load_case_id",""))
        if case not in load_case_ids:
            raise FrameBuilderError(f"member load references unknown case {case}")
        member_load_map.setdefault(mid,[]).append({
            "load_case_id":case,
            "qx_n_per_mm":_number(record.get("qx_n_per_mm",0),"member_load.qx_n_per_mm"),
            "qy_n_per_mm":_number(record.get("qy_n_per_mm",0),"member_load.qy_n_per_mm"),
        })

    for grid_index,coordinate in enumerate(span_coords):
        x=coordinate
        for level_index,elevation in enumerate(levels):
            node_id=f"N_G{grid_index:03d}_L{level_index:03d}"
            loads={}
            for case_id in load_case_ids:
                record=node_load_map.get((grid_index,level_index,case_id))
                if record is not None:
                    loads[case_id]=record
            nodes.append({
                "node_id":node_id,
                "x_mm":x,
                "y_mm":elevation,
                "restraints":dict(restraints) if level_index==0 else {"ux":False,"uy":False,"rz":False},
                "loads":loads,
            })
            node_ids.append(node_id)

    members=[]
    for grid_index in range(len(span_coords)):
        for level_index in range(len(levels)-1):
            member_id=f"C_G{grid_index:03d}_L{level_index:03d}"
            members.append({
                "member_id":member_id,
                "start_node":f"N_G{grid_index:03d}_L{level_index:03d}",
                "end_node":f"N_G{grid_index:03d}_L{level_index+1:03d}",
                "elastic_modulus_n_per_mm2":column_section["elastic_modulus_n_per_mm2"],
                "area_mm2":column_section["area_mm2"],
                "inertia_mm4":column_section["inertia_mm4"],
                "loads":member_load_map.get(member_id,[]),
            })
    for level_index in range(1,len(levels)):
        for grid_index in range(len(span_coords)-1):
            member_id=f"B_L{level_index:03d}_G{grid_index:03d}"
            members.append({
                "member_id":member_id,
                "start_node":f"N_G{grid_index:03d}_L{level_index:03d}",
                "end_node":f"N_G{grid_index+1:03d}_L{level_index:03d}",
                "elastic_modulus_n_per_mm2":beam_section["elastic_modulus_n_per_mm2"],
                "area_mm2":beam_section["area_mm2"],
                "inertia_mm4":beam_section["inertia_mm4"],
                "loads":member_load_map.get(member_id,[]),
            })

    generated_member_ids={item["member_id"] for item in members}
    unknown_member_loads=sorted(set(member_load_map)-generated_member_ids)
    if unknown_member_loads:
        raise FrameBuilderError("member_loads reference unknown generated members: "+", ".join(unknown_member_loads))
    frame_model={
        "schema_version":"1.0.0",
        "model_id":str(scheme.get("model_id","")).strip() or f"{project_id}-FRAME2D-{frame_axis.upper()}-{line_index}",
        "project_id":project_id,
        "units":{
            "length":"mm","force":"N","moment":"N*mm","stress":"N/mm2",
            "area":"mm2","inertia":"mm4","distributed_load":"N/mm"
        },
        "load_cases":load_cases,
        "nodes":nodes,
        "members":members,
        "load_combinations":combinations,
        "provenance":{
            "source_architectural_project_id":project_id,
            "source_structural_grid_axis":frame_axis,
            "source_orthogonal_grid_line_index":line_index,
            "source_orthogonal_grid_coordinate_mm":fixed_coordinate,
            "source_span_grid_coordinates_mm":span_coords,
            "source_storeys":[str(item.get("storey_id")) for item in storeys],
            "derived_analysis_levels_mm":levels,
            "column_section":column_section,
            "beam_section":beam_section,
            "base_restraints":restraints,
            "boundary_condition_resolution":boundary_condition_resolution,
            "member_connection_resolution":member_connection_resolution,
            "load_generation":"No loads are inferred. All nodal/member loads must be explicitly supplied.",
            "structural_status":"preliminary_analysis_model_not_a_design",
            "code_compliance_status":"not_assessed_no_project_code_calculation_or_load-combination_check_in_this_builder",
        },
    }
    try:
        load_frame_model(frame_model)
    except FrameAnalysisError as exc:
        raise FrameBuilderError(f"Generated frame model is invalid: {exc}") from exc
    return {
        "schema_version":"1.0.0",
        "status":"frame2d_analysis_model_generated",
        "frame_axis":frame_axis,
        "fixed_grid_line_coordinate_mm":fixed_coordinate,
        "grid_line_index":line_index,
        "node_count":len(nodes),
        "member_count":len(members),
        "frame_model":frame_model,
        "warnings":[
            "Generated frame geometry follows the selected grid line and storey levels; it does not prove this is the correct structural system.",
            "Column and beam section properties were supplied by the caller; this builder does not size members.",
            "The elastic analysis does not validate code load combinations, member resistance, reinforcement, anchorage, fire or durability.",
            "Verified support and rigid-continuity model evidence does not prove real connection capacity, stiffness or construction adequacy.",
            "Base support idealisation is evidence-gated and is not a foundation stiffness or geotechnical verification.",
            "All member ends use a verified rigid-continuity analysis idealisation; hinges, releases and semi-rigid joints are outside this solver scope.",
            "No gravity, live, wind or other actions are inferred; provide verified loads before analysis.",
            "This 2D elevation frame is not a complete 3D stability model; other frame directions, diaphragms, torsion and global stability need separate checks.",
        ],
    }


def build_frame2d_from_architectural_grid_file(
    architectural_project_path:str|Path,
    scheme_path:str|Path,
    output_path:str|Path,
)->dict[str,Any]:
    try:
        project=json.loads(Path(architectural_project_path).read_text(encoding="utf-8"))
        scheme=json.loads(Path(scheme_path).read_text(encoding="utf-8"))
    except (OSError,json.JSONDecodeError) as exc:
        raise FrameBuilderError(f"Cannot read structural frame builder inputs: {exc}") from exc
    if not isinstance(project,Mapping) or not isinstance(scheme,Mapping):
        raise FrameBuilderError("Architectural project and frame scheme must be JSON objects")
    result=build_frame2d_from_architectural_grid(project,scheme)
    target=Path(output_path)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return result
