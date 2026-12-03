"""Mesh-refinement convergence audit for RC fibre-section response."""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from .rc_section_response import RCSectionError, analyse_rc_section, load_rc_section_model


class RCSectionConvergenceError(ValueError):
    """Raised when a section mesh convergence study is malformed or too large."""


MAX_TOTAL_FIBRE_EVALUATIONS=2_000_000


def audit_rc_section_mesh_convergence(
    raw_model:Mapping[str,Any],
    mesh_levels:Sequence[Sequence[int]],
    *,
    relative_tolerance:float=1e-3,
)->dict[str,Any]:
    if not isinstance(mesh_levels,(list,tuple)) or len(mesh_levels)<2:
        raise RCSectionConvergenceError("At least two mesh levels are required")
    if not math.isfinite(relative_tolerance) or not 0<relative_tolerance<0.1:
        raise RCSectionConvergenceError("relative_tolerance must be between 0 and 0.1")
    try:
        base=load_rc_section_model(raw_model)
    except RCSectionError as exc:
        raise RCSectionConvergenceError(f"Base RC section model is invalid or exceeds its workload limit: {exc}") from exc
    parsed=[]
    previous_product=0
    for index,level in enumerate(mesh_levels):
        if not isinstance(level,(list,tuple)) or len(level)!=2:
            raise RCSectionConvergenceError(f"mesh_levels[{index}] must be [nx, ny]")
        nx,ny=level
        if not isinstance(nx,int) or isinstance(nx,bool) or not 2<=nx<=200:
            raise RCSectionConvergenceError(f"mesh_levels[{index}].nx must be 2..200")
        if not isinstance(ny,int) or isinstance(ny,bool) or not 2<=ny<=200:
            raise RCSectionConvergenceError(f"mesh_levels[{index}].ny must be 2..200")
        product=nx*ny
        if product<=previous_product:
            raise RCSectionConvergenceError("Mesh levels must strictly increase in total fibre count")
        previous_product=product
        parsed.append((nx,ny))
    strain_cases=len(base["strain_cases"])
    total=sum(nx*ny*strain_cases for nx,ny in parsed)
    if total>MAX_TOTAL_FIBRE_EVALUATIONS:
        raise RCSectionConvergenceError(
            f"Mesh study requires {total} fibre evaluations; limit is {MAX_TOTAL_FIBRE_EVALUATIONS}"
        )

    runs=[]
    for nx,ny in parsed:
        current=copy.deepcopy(dict(raw_model))
        current_section=dict(current.get("section",{}))
        current_section["mesh_nx"]=nx
        current_section["mesh_ny"]=ny
        current["section"]=current_section
        try:
            report=analyse_rc_section(current)
        except RCSectionError as exc:
            raise RCSectionConvergenceError(f"Mesh {nx}x{ny} failed: {exc}") from exc
        runs.append({
            "mesh_nx":nx,
            "mesh_ny":ny,
            "fibre_count":nx*ny,
            "responses":{
                item["case_id"]:{
                    "N_n":item["resultants"]["N_compression_positive_n"],
                    "Mx_n_mm":item["resultants"]["Mx_n_mm"],
                    "My_n_mm":item["resultants"]["My_n_mm"],
                }
                for item in report["responses"]
            },
        })

    concrete_curve=base["concrete"]["stress_strain_curve"]
    concrete_stress=max(abs(stress) for _,stress in concrete_curve)
    steel_stress=max(
        abs(stress)
        for material in base["reinforcement_materials"].values()
        for _,stress in material["stress_strain_curve"]
    )
    gross_area=base["width_mm"]*base["depth_mm"]
    steel_area=sum(item["area_mm2"] for item in base["reinforcement_bars"])
    force_scale=max(1.0,gross_area*concrete_stress+steel_area*steel_stress)
    moment_scale=max(force_scale*base["width_mm"],force_scale*base["depth_mm"],1.0)

    comparisons=[]
    all_converged=True
    for previous,current in zip(runs,runs[1:]):
        case_comparisons=[]
        for case_id,current_values in current["responses"].items():
            previous_values=previous["responses"][case_id]
            values=[]
            for key,scale in (("N_n",force_scale),("Mx_n_mm",moment_scale),("My_n_mm",moment_scale)):
                old=previous_values[key]
                new=current_values[key]
                denominator=max(abs(old),abs(new),scale*1e-9,1e-12)
                relative=abs(new-old)/denominator
                values.append({
                    "resultant":key,
                    "previous":old,
                    "current":new,
                    "absolute_change":abs(new-old),
                    "relative_change":relative,
                    "status":"pass" if relative<=relative_tolerance else "fail",
                })
            case_converged=all(item["status"]=="pass" for item in values)
            all_converged=all_converged and case_converged
            case_comparisons.append({
                "case_id":case_id,
                "resultants":values,
                "status":"pass" if case_converged else "fail",
            })
        comparisons.append({
            "from_mesh":[previous["mesh_nx"],previous["mesh_ny"]],
            "to_mesh":[current["mesh_nx"],current["mesh_ny"]],
            "case_comparisons":case_comparisons,
            "status":"pass" if all(item["status"]=="pass" for item in case_comparisons) else "fail",
        })
    return {
        "schema_version":"1.0.0",
        "solver_id":"aster-rc-section-mesh-convergence-0.1.0",
        "section_id":base["section_id"],
        "status":"mesh_converged" if all_converged else "mesh_not_converged",
        "relative_tolerance":relative_tolerance,
        "total_fibre_evaluations":total,
        "mesh_runs":runs,
        "refinement_comparisons":comparisons,
        "limitations":[
            "Mesh convergence does not validate the supplied material curves, code design rules or section idealisation.",
            "The audit compares only N/Mx/My resultants for the supplied strain cases.",
            "A converged numerical fibre integral is not a code resistance check or construction approval.",
        ],
    }


def audit_rc_section_mesh_convergence_file(
    input_path:str|Path,
    output_path:str|Path,
    mesh_levels:Sequence[Sequence[int]],
    *,
    relative_tolerance:float=1e-3,
)->dict[str,Any]:
    try:
        raw=json.loads(Path(input_path).read_text(encoding="utf-8"))
    except (OSError,json.JSONDecodeError) as exc:
        raise RCSectionConvergenceError(f"Cannot read RC section model: {exc}") from exc
    if not isinstance(raw,Mapping):
        raise RCSectionConvergenceError("RC section model root must be an object")
    result=audit_rc_section_mesh_convergence(raw,mesh_levels,relative_tolerance=relative_tolerance)
    target=Path(output_path)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return result
