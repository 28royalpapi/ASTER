"""Inverse strain-compatibility equilibrium for RC section action demands.

Finds a plane-strain state whose integrated section resultants match explicit
N/Mx/My actions using only source-supplied stress-strain curves. It does not
apply code resistance factors, ultimate strain limits or column stability checks.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from .rc_section_response import (
    RCSectionError,
    _evaluate_strain_case,
    load_rc_section_model,
)


class RCSectionEquilibriumError(ValueError):
    """Raised when the section cannot match the requested action resultants."""


def _solve3(matrix:Sequence[Sequence[float]],rhs:Sequence[float])->list[float]:
    a=[list(row)+[float(rhs[i])] for i,row in enumerate(matrix)]
    for col in range(3):
        pivot=max(range(col,3),key=lambda row:abs(a[row][col]))
        if abs(a[pivot][col])<1e-14 or not math.isfinite(a[pivot][col]):
            raise RCSectionEquilibriumError("Section equilibrium tangent matrix is singular; the requested action state may be unsupported or non-unique")
        a[col],a[pivot]=a[pivot],a[col]
        value=a[col][col]
        for j in range(col,4):
            a[col][j]/=value
        for row in range(3):
            if row==col:
                continue
            factor=a[row][col]
            for j in range(col,4):
                a[row][j]-=factor*a[col][j]
    return [a[i][3] for i in range(3)]


def _evaluate(model:Mapping[str,Any],z:Sequence[float],case_id:str)->dict[str,Any]:
    case={
        "case_id":case_id,
        "description":"Inverse action equilibrium iteration",
        "epsilon_0":z[0],
        "curvature_x_per_mm":z[1]/model["depth_mm"],
        "curvature_y_per_mm":z[2]/model["width_mm"],
    }
    return _evaluate_strain_case(model,case)


def _residual(
    model:Mapping[str,Any],
    z:Sequence[float],
    target:Mapping[str,float],
    scales:Sequence[float],
)->tuple[list[float],dict[str,Any]]:
    response=_evaluate(model,z,"INVERSE-SECTION-EQUILIBRIUM")
    result=response["resultants"]
    residual=[
        (result["N_compression_positive_n"]-target["N_n"])/scales[0],
        (result["Mx_n_mm"]-target["Mx_n_mm"])/scales[1],
        (result["My_n_mm"]-target["My_n_mm"])/scales[2],
    ]
    return residual,response


def _norm(values:Sequence[float])->float:
    return math.sqrt(sum(value*value for value in values))


def solve_rc_section_equilibrium(
    raw_model:Mapping[str,Any],
    target_actions:Mapping[str,Any],
    *,
    initial_strain_state:Mapping[str,Any]|None=None,
    tolerance:float=1e-7,
    max_iterations:int=50,
)->dict[str,Any]:
    model=load_rc_section_model(raw_model)
    if not isinstance(target_actions,Mapping):
        raise RCSectionEquilibriumError("target_actions must be an object")
    try:
        target={
            "N_n":float(target_actions.get("N_n")),
            "Mx_n_mm":float(target_actions.get("Mx_n_mm",0.0)),
            "My_n_mm":float(target_actions.get("My_n_mm",0.0)),
        }
    except (TypeError,ValueError) as exc:
        raise RCSectionEquilibriumError("target_actions requires numeric N_n and optional Mx_n_mm/My_n_mm") from exc
    if not all(math.isfinite(value) for value in target.values()):
        raise RCSectionEquilibriumError("Target N/Mx/My actions must be finite")
    if not 0<tolerance<1e-2:
        raise RCSectionEquilibriumError("tolerance must be between 0 and 0.01")
    if not 1<=max_iterations<=200:
        raise RCSectionEquilibriumError("max_iterations must be between 1 and 200")

    force_scale=max(
        1.0,
        abs(target["N_n"]),
        abs(target["Mx_n_mm"])/model["depth_mm"],
        abs(target["My_n_mm"])/model["width_mm"],
    )
    scales=(force_scale,force_scale*model["depth_mm"],force_scale*model["width_mm"])
    initial=initial_strain_state or {}
    if not isinstance(initial,Mapping):
        raise RCSectionEquilibriumError("initial_strain_state must be an object")
    z=[
        float(initial.get("epsilon_0",0.0)),
        float(initial.get("curvature_x_per_mm",0.0))*model["depth_mm"],
        float(initial.get("curvature_y_per_mm",0.0))*model["width_mm"],
    ]
    if not all(math.isfinite(value) for value in z):
        raise RCSectionEquilibriumError("Initial strain state must be finite")

    history=[]
    converged=False
    last_response=None
    last_residual=None
    for iteration in range(max_iterations+1):
        try:
            residual,response=_residual(model,z,target,scales)
        except RCSectionError as exc:
            raise RCSectionEquilibriumError(f"Material curve does not cover current strain state: {exc}") from exc
        norm=_norm(residual)
        history.append({
            "iteration":iteration,
            "epsilon_0":z[0],
            "curvature_x_per_mm":z[1]/model["depth_mm"],
            "curvature_y_per_mm":z[2]/model["width_mm"],
            "scaled_residual_norm":norm,
        })
        last_response=response
        last_residual=residual
        if norm<=tolerance:
            converged=True
            break
        if iteration==max_iterations:
            break

        jacobian=[[0.0]*3 for _ in range(3)]
        step=1e-7
        for variable in range(3):
            plus=z.copy()
            minus=z.copy()
            plus[variable]+=step
            minus[variable]-=step
            plus_result=None
            minus_result=None
            try:
                plus_result=_residual(model,plus,target,scales)[0]
            except RCSectionError:
                plus_result=None
            try:
                minus_result=_residual(model,minus,target,scales)[0]
            except RCSectionError:
                minus_result=None
            if plus_result is not None and minus_result is not None:
                derivative=[(plus_result[row]-minus_result[row])/(2*step) for row in range(3)]
            elif plus_result is not None:
                derivative=[(plus_result[row]-residual[row])/step for row in range(3)]
            elif minus_result is not None:
                derivative=[(residual[row]-minus_result[row])/step for row in range(3)]
            else:
                raise RCSectionEquilibriumError("Cannot form a tangent derivative without leaving supplied material curves")
            for row in range(3):
                jacobian[row][variable]=derivative[row]

        delta=_solve3(jacobian,[-value for value in residual])
        accepted=False
        alpha=1.0
        while alpha>=1/1024:
            candidate=[z[i]+alpha*delta[i] for i in range(3)]
            try:
                candidate_residual=_residual(model,candidate,target,scales)[0]
            except RCSectionError:
                alpha*=0.5
                continue
            if _norm(candidate_residual)<norm:
                z=candidate
                accepted=True
                break
            alpha*=0.5
        if not accepted:
            raise RCSectionEquilibriumError(
                "Damped Newton iteration could not reduce section action residual; "
                "check material curves, target actions and initial strain state"
            )

    if not converged or last_response is None or last_residual is None:
        raise RCSectionEquilibriumError(
            f"Section action equilibrium did not converge within {max_iterations} iterations; "
            f"final scaled residual norm={_norm(last_residual or [float('inf')]*3):.6g}"
        )

    result=last_response["resultants"]
    return {
        "schema_version":"1.0.0",
        "solver_id":"aster-rc-section-equilibrium-0.1.0",
        "section_id":model["section_id"],
        "status":"section_action_equilibrium_converged",
        "engineering_use_status":"material_section_equilibrium_only_not_a_code_resistance_or_column_design_check",
        "target_actions":target,
        "calculated_actions":result,
        "action_residuals":{
            "N_n":result["N_compression_positive_n"]-target["N_n"],
            "Mx_n_mm":result["Mx_n_mm"]-target["Mx_n_mm"],
            "My_n_mm":result["My_n_mm"]-target["My_n_mm"],
            "scaled_residual_norm":_norm(last_residual),
            "tolerance":tolerance,
        },
        "solved_strain_state":last_response["strain_plane"],
        "reinforcement_bar_results":last_response["reinforcement_bar_results"],
        "concrete_and_steel_contributions":last_response["component_contributions"],
        "iteration_count":len(history)-1,
        "iteration_history":history,
        "input_provenance":model["provenance"],
        "limitations":[
            "Convergence proves only that the supplied material curves and plane-section kinematics can equilibrate the requested resultants.",
            "The supplied stress-strain curve endpoints are not automatically code ultimate strain limits or design resistance criteria.",
            "No BS/Eurocode partial factors, material design values, resistance factors or National Annex rules are applied.",
            "No second-order column effects, buckling, shear resistance, transverse links/ties, confinement, anchorage, laps or detailing checks are performed.",
            "A converged equilibrium state is not a code-compliant column design and cannot approve construction.",
        ],
    }


def solve_rc_section_equilibrium_file(
    model_path:str|Path,
    target_path:str|Path,
    output_path:str|Path,
)->dict[str,Any]:
    try:
        raw=json.loads(Path(model_path).read_text(encoding="utf-8"))
        target=json.loads(Path(target_path).read_text(encoding="utf-8"))
    except (OSError,json.JSONDecodeError) as exc:
        raise RCSectionEquilibriumError(f"Cannot read RC equilibrium inputs: {exc}") from exc
    if not isinstance(raw,Mapping) or not isinstance(target,Mapping):
        raise RCSectionEquilibriumError("RC model and target actions must be JSON objects")
    canonical=json.dumps({"model":raw,"target":target},sort_keys=True,separators=(",",":"),allow_nan=False)
    result=solve_rc_section_equilibrium(raw,target)
    result["input_sha256"]=hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    path=Path(output_path)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return result
