"""Fibre-section strain-compatibility response for rectangular RC sections.

This is a general mechanics engine, not a BS/Eurocode resistance design module.
All material stress-strain curves and section/bar data are explicit inputs with
source provenance. No design strength, strain limit, partial factor or code rule
is supplied by this module.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence


class RCSectionError(ValueError):
    """Raised when RC section geometry, material data or strain state is invalid."""


MAX_FIBRES = 20_000
MAX_STRAIN_CASES = 5_000
MAX_TOTAL_FIBRE_EVALUATIONS = 2_000_000


def _finite(value: Any, name: str) -> float:
    try:
        result=float(value)
    except (TypeError,ValueError) as exc:
        raise RCSectionError(f"{name} must be numeric") from exc
    if not math.isfinite(result):
        raise RCSectionError(f"{name} must be finite")
    return result


def _positive(value: Any, name: str) -> float:
    result=_finite(value,name)
    if result<=0:
        raise RCSectionError(f"{name} must be positive")
    return result


def _curve(raw: Any, name: str, source: Any) -> tuple[tuple[float,float],...]:
    if not str(source or "").strip():
        raise RCSectionError(f"{name} requires a source_reference")
    if not isinstance(raw,list) or len(raw)<2:
        raise RCSectionError(f"{name} stress_strain_curve requires at least two points")
    points=[]
    last=None
    for index,item in enumerate(raw):
        if not isinstance(item,Mapping):
            raise RCSectionError(f"{name} curve point {index} must be an object")
        strain=_finite(item.get("strain"),f"{name}.curve[{index}].strain")
        stress=_finite(item.get("stress_n_per_mm2"),f"{name}.curve[{index}].stress_n_per_mm2")
        if last is not None and strain<=last:
            raise RCSectionError(f"{name} curve strains must be strictly increasing")
        last=strain
        points.append((strain,stress))
    return tuple(points)


def _stress_at_strain(curve: Sequence[tuple[float,float]], strain: float, name: str) -> float:
    if strain<curve[0][0]-1e-12 or strain>curve[-1][0]+1e-12:
        raise RCSectionError(
            f"{name} strain {_fmt(strain)} is outside supplied stress-strain curve "
            f"[{_fmt(curve[0][0])}, {_fmt(curve[-1][0])}]; no extrapolation is permitted"
        )
    if strain<=curve[0][0]:
        return curve[0][1]
    if strain>=curve[-1][0]:
        return curve[-1][1]
    for (e0,s0),(e1,s1) in zip(curve,curve[1:]):
        if e0<=strain<=e1:
            ratio=(strain-e0)/(e1-e0)
            return s0+ratio*(s1-s0)
    raise RCSectionError(f"{name}: no stress-strain interpolation interval found")


def _fmt(value: float) -> str:
    return f"{value:.8g}"


def _validate_material(raw: Any, name: str) -> dict[str,Any]:
    if not isinstance(raw,Mapping):
        raise RCSectionError(f"{name} material record must be an object")
    material_id=str(raw.get("material_id","")).strip()
    status=raw.get("property_status")
    source=str(raw.get("source_reference","")).strip()
    if not material_id or not source:
        raise RCSectionError(f"{name} requires material_id and source_reference")
    if status not in {"verified","assumed","illustrative"}:
        raise RCSectionError(f"{name}.property_status must be verified, assumed or illustrative")
    curve=_curve(raw.get("stress_strain_curve"),name,source)
    return {
        "material_id":material_id,
        "property_status":status,
        "source_reference":source,
        "stress_strain_curve":curve,
    }


def load_rc_section_model(raw: Mapping[str,Any]) -> dict[str,Any]:
    if raw.get("schema_version")!="1.0.0":
        raise RCSectionError("RC section model schema_version must be 1.0.0")
    if raw.get("units")!={"length":"mm","force":"N","stress":"N/mm2","area":"mm2","strain":"dimensionless","curvature":"1/mm","moment":"N*mm"}:
        raise RCSectionError("RC section units must exactly match the documented mm/N convention")
    section=raw.get("section")
    if not isinstance(section,Mapping) or section.get("shape")!="rectangle":
        raise RCSectionError("Only explicitly defined rectangular sections are currently supported")
    width=_positive(section.get("width_mm"),"section.width_mm")
    depth=_positive(section.get("depth_mm"),"section.depth_mm")
    nx=section.get("mesh_nx",40)
    ny=section.get("mesh_ny",40)
    if not isinstance(nx,int) or isinstance(nx,bool) or not 2<=nx<=200:
        raise RCSectionError("section.mesh_nx must be an integer from 2 to 200")
    if not isinstance(ny,int) or isinstance(ny,bool) or not 2<=ny<=200:
        raise RCSectionError("section.mesh_ny must be an integer from 2 to 200")
    if nx*ny>MAX_FIBRES:
        raise RCSectionError(f"Section mesh exceeds {MAX_FIBRES} concrete fibres")

    concrete=_validate_material(raw.get("concrete"),"concrete")
    steel_materials_raw=raw.get("reinforcement_materials",[])
    if not isinstance(steel_materials_raw,list) or not steel_materials_raw:
        raise RCSectionError("At least one explicit reinforcement material curve is required")
    steel_materials={}
    for item in steel_materials_raw:
        material=_validate_material(item,"reinforcement")
        if material["material_id"] in steel_materials:
            raise RCSectionError("Reinforcement material IDs must be unique")
        steel_materials[material["material_id"]]=material

    bars_raw=raw.get("reinforcement_bars",[])
    if not isinstance(bars_raw,list) or not bars_raw:
        raise RCSectionError("At least one explicitly positioned reinforcement bar is required")
    bars=[]
    bar_ids=set()
    total_steel_area=0.0
    for item in bars_raw:
        if not isinstance(item,Mapping):
            raise RCSectionError("Each reinforcement bar must be an object")
        bar_id=str(item.get("bar_id","")).strip()
        if not bar_id or bar_id in bar_ids:
            raise RCSectionError("Reinforcement bar IDs must be non-empty and unique")
        bar_ids.add(bar_id)
        material_id=str(item.get("material_id","")).strip()
        if material_id not in steel_materials:
            raise RCSectionError(f"{bar_id}: unknown reinforcement material_id {material_id}")
        x=_finite(item.get("x_from_left_mm"),f"{bar_id}.x_from_left_mm")
        y=_finite(item.get("y_from_bottom_mm"),f"{bar_id}.y_from_bottom_mm")
        area=_positive(item.get("area_mm2"),f"{bar_id}.area_mm2")
        if not 0<x<width or not 0<y<depth:
            raise RCSectionError(f"{bar_id}: bar centre must be inside the concrete section")
        total_steel_area+=area
        bars.append({
            "bar_id":bar_id,
            "x_from_left_mm":x,
            "y_from_bottom_mm":y,
            "area_mm2":area,
            "material_id":material_id,
            "material":steel_materials[material_id],
        })
    gross_area=width*depth
    if total_steel_area>=gross_area:
        raise RCSectionError("Total longitudinal reinforcement area must be less than gross concrete area")

    strain_cases=raw.get("strain_cases",[])
    if not isinstance(strain_cases,list) or not strain_cases:
        raise RCSectionError("At least one explicit strain case is required")
    if len(strain_cases)>MAX_STRAIN_CASES:
        raise RCSectionError(f"Strain case count exceeds {MAX_STRAIN_CASES}")
    cases=[]
    case_ids=set()
    for item in strain_cases:
        if not isinstance(item,Mapping):
            raise RCSectionError("Each strain case must be an object")
        case_id=str(item.get("case_id","")).strip()
        if not case_id or case_id in case_ids:
            raise RCSectionError("Strain case IDs must be non-empty and unique")
        case_ids.add(case_id)
        cases.append({
            "case_id":case_id,
            "description":str(item.get("description","")).strip(),
            "epsilon_0":_finite(item.get("epsilon_0"),f"{case_id}.epsilon_0"),
            "curvature_x_per_mm":_finite(item.get("curvature_x_per_mm",0),f"{case_id}.curvature_x_per_mm"),
            "curvature_y_per_mm":_finite(item.get("curvature_y_per_mm",0),f"{case_id}.curvature_y_per_mm"),
        })

    if nx*ny*len(cases)>MAX_TOTAL_FIBRE_EVALUATIONS:
        raise RCSectionError(
            f"Requested mesh and strain cases require {nx*ny*len(cases)} fibre evaluations; "
            f"limit is {MAX_TOTAL_FIBRE_EVALUATIONS}"
        )
    provenance_raw=raw.get("provenance",{})
    if not isinstance(provenance_raw,Mapping):
        raise RCSectionError("provenance must be an object")
    return {
        "section_id":str(raw.get("section_id","")).strip() or "RC-SECTION",
        "width_mm":width,
        "depth_mm":depth,
        "mesh_nx":nx,
        "mesh_ny":ny,
        "concrete":concrete,
        "reinforcement_materials":steel_materials,
        "reinforcement_bars":bars,
        "strain_cases":cases,
        "provenance":dict(provenance_raw),
    }


def _strain_at(x_centroid_mm:float,y_centroid_mm:float,epsilon_0:float,kappa_x:float,kappa_y:float)->float:
    # x is positive right and y positive upward. Plane-section strain:
    # epsilon = epsilon_0 + kappa_x*y - kappa_y*x.
    return epsilon_0+kappa_x*y_centroid_mm-kappa_y*x_centroid_mm


def _evaluate_strain_case(model:Mapping[str,Any],case:Mapping[str,Any])->dict[str,Any]:
    width=model["width_mm"]
    depth=model["depth_mm"]
    nx=model["mesh_nx"]
    ny=model["mesh_ny"]
    dx=width/nx
    dy=depth/ny
    epsilon_0=case["epsilon_0"]
    kappa_x=case["curvature_x_per_mm"]
    kappa_y=case["curvature_y_per_mm"]
    concrete_curve=model["concrete"]["stress_strain_curve"]

    n_concrete=mx_concrete=my_concrete=0.0
    max_concrete_stress=0.0
    min_strain=float("inf")
    max_strain=float("-inf")
    fibre_count=0
    # Concrete fibres use row/column centroids; y is measured from section
    # centroid, positive upward, while source bar y is measured from bottom.
    for iy in range(ny):
        y_from_bottom=(iy+0.5)*dy
        y_centroid=y_from_bottom-depth/2
        for ix in range(nx):
            x_from_left=(ix+0.5)*dx
            x_centroid=x_from_left-width/2
            strain=_strain_at(x_centroid,y_centroid,epsilon_0,kappa_x,kappa_y)
            stress=_stress_at_strain(concrete_curve,strain,"concrete")
            area=dx*dy
            force=stress*area
            n_concrete+=force
            mx_concrete+=force*y_centroid
            my_concrete-=force*x_centroid
            max_concrete_stress=max(max_concrete_stress,abs(stress))
            min_strain=min(min_strain,strain)
            max_strain=max(max_strain,strain)
            fibre_count+=1

    n_steel=mx_steel=my_steel=0.0
    bar_results=[]
    max_steel_stress=0.0
    for bar in model["reinforcement_bars"]:
        x_centroid=bar["x_from_left_mm"]-width/2
        y_centroid=bar["y_from_bottom_mm"]-depth/2
        strain=_strain_at(x_centroid,y_centroid,epsilon_0,kappa_x,kappa_y)
        concrete_stress=_stress_at_strain(concrete_curve,strain,"concrete at reinforcement location")
        steel_stress=_stress_at_strain(
            bar["material"]["stress_strain_curve"],strain,
            f"steel material {bar['material_id']}"
        )
        # Concrete was integrated over gross area. Replace the concrete stress
        # occupying the steel area with the steel stress to avoid double-counting.
        correction=(steel_stress-concrete_stress)*bar["area_mm2"]
        force=correction
        n_steel+=force
        mx_steel+=force*y_centroid
        my_steel-=force*x_centroid
        max_steel_stress=max(max_steel_stress,abs(steel_stress))
        bar_results.append({
            "bar_id":bar["bar_id"],
            "material_id":bar["material_id"],
            "x_from_left_mm":bar["x_from_left_mm"],
            "y_from_bottom_mm":bar["y_from_bottom_mm"],
            "area_mm2":bar["area_mm2"],
            "strain":strain,
            "concrete_stress_replaced_n_per_mm2":concrete_stress,
            "steel_stress_n_per_mm2":steel_stress,
            "steel_minus_concrete_force_correction_n":correction,
            "status":bar["material"]["property_status"],
            "source_reference":bar["material"]["source_reference"],
        })
    n_total=n_concrete+n_steel
    mx_total=mx_concrete+mx_steel
    my_total=my_concrete+my_steel
    return {
        "case_id":case["case_id"],
        "description":case["description"],
        "strain_plane":{
            "epsilon_0":epsilon_0,
            "curvature_x_per_mm":kappa_x,
            "curvature_y_per_mm":kappa_y,
            "formula":"epsilon(x,y)=epsilon_0+kappa_x*y-kappa_y*x; x right-positive, y up-positive about centroid",
            "minimum_section_strain":min_strain,
            "maximum_section_strain":max_strain,
        },
        "resultants":{
            "N_compression_positive_n":n_total,
            "Mx_n_mm":mx_total,
            "My_n_mm":my_total,
        },
        "component_contributions":{
            "concrete_gross_N_n":n_concrete,
            "concrete_gross_Mx_n_mm":mx_concrete,
            "concrete_gross_My_n_mm":my_concrete,
            "reinforcement_replacement_correction_N_n":n_steel,
            "reinforcement_replacement_correction_Mx_n_mm":mx_steel,
            "reinforcement_replacement_correction_My_n_mm":my_steel,
        },
        "material_response":{
            "maximum_absolute_concrete_stress_n_per_mm2":max_concrete_stress,
            "maximum_absolute_steel_stress_n_per_mm2":max_steel_stress,
            "concrete_material_id":model["concrete"]["material_id"],
            "concrete_property_status":model["concrete"]["property_status"],
            "concrete_source_reference":model["concrete"]["source_reference"],
        },
        "reinforcement_bar_results":bar_results,
        "integration":{
            "concrete_fibre_count":fibre_count,
            "mesh_nx":nx,
            "mesh_ny":ny,
            "concrete_fibre_area_mm2":dx*dy,
            "steel_concrete_overlap_correction":"subtract concrete stress over each bar area, then add steel stress over that bar area",
        },
    }


def analyse_rc_section(raw:Mapping[str,Any])->dict[str,Any]:
    model=load_rc_section_model(raw)
    responses=[_evaluate_strain_case(model,case) for case in model["strain_cases"]]
    return {
        "schema_version":"1.0.0",
        "solver_id":"aster-rc-section-fibre-0.1.0",
        "section_id":model["section_id"],
        "status":"section_response_complete",
        "engineering_use_status":"material_section_response_only_not_a_code_resistance_or_column_design_check",
        "geometry":{
            "shape":"rectangle",
            "width_mm":model["width_mm"],
            "depth_mm":model["depth_mm"],
            "gross_area_mm2":model["width_mm"]*model["depth_mm"],
            "reinforcement_total_area_mm2":sum(x["area_mm2"] for x in model["reinforcement_bars"]),
            "reinforcement_bar_count":len(model["reinforcement_bars"]),
        },
        "material_profiles":{
            "concrete":{
                "material_id":model["concrete"]["material_id"],
                "property_status":model["concrete"]["property_status"],
                "source_reference":model["concrete"]["source_reference"],
                "stress_strain_point_count":len(model["concrete"]["stress_strain_curve"]),
            },
            "reinforcement":[
                {
                    "material_id":item["material_id"],
                    "property_status":item["property_status"],
                    "source_reference":item["source_reference"],
                    "stress_strain_point_count":len(item["stress_strain_curve"]),
                }
                for item in model["reinforcement_materials"].values()
            ],
        },
        "input_provenance":model["provenance"],
        "strain_case_count":len(responses),
        "responses":responses,
        "limitations":[
            "Rectangular sections only; section response is evaluated for explicitly supplied plane-strain states.",
            "Material stress-strain curves are user/source supplied. No BS/Eurocode material curve, strain limit, partial factor or design stress is inserted by this solver.",
            "Concrete fibres use midpoint integration; mesh refinement and convergence studies are required before engineering use.",
            "Steel is modelled by replacing concrete stress over each bar area with the steel stress at the bar location.",
            "Uniaxial/biaxial resultant response can be computed from the supplied strain plane, but no automatic interaction envelope or code resistance check is generated.",
            "No transverse links/ties, confinement, anchorage, lap, buckling, second-order, shear, fire, durability or detailing checks are implemented.",
            "This output cannot by itself approve a column or determine a reinforcement arrangement.",
        ],
    }


def analyse_rc_section_file(input_path:str|Path,output_path:str|Path)->dict[str,Any]:
    source=Path(input_path)
    try:
        raw=json.loads(source.read_text(encoding="utf-8"))
    except (OSError,json.JSONDecodeError) as exc:
        raise RCSectionError(f"Cannot read RC section input: {exc}") from exc
    if not isinstance(raw,Mapping):
        raise RCSectionError("RC section input root must be an object")
    canonical=json.dumps(raw,sort_keys=True,separators=(",",":"),allow_nan=False)
    report=analyse_rc_section(raw)
    report["input_sha256"]=hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    target=Path(output_path)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return report
