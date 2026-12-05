"""Evidence-grounded synthetic drawing packages for ASTER's drawing curriculum.

Generated records are controlled vector-drawing teaching examples. They are not
real project drawings, surveyed conditions, qualified design decisions or code
approval. Geometry truth is generated independently from the SVG renderer.
"""
from __future__ import annotations

import hashlib
import json
import random
import xml.etree.ElementTree as ET
from html import escape as html_escape
from collections import Counter
from pathlib import Path
from typing import Any, Iterator, Mapping

SCHEMA = "aster.drawing.intelligence.case.v1"
CASE_FAMILIES = (
    "concept_and_scope",
    "complete_normal_case",
    "parameter_variation",
    "sensitivity_and_boundary_change",
    "missing_input_and_abstention",
    "wrong_unit_or_coordinate_system",
    "contradictory_or_wrong_revision",
    "independent_oracle_and_explanation",
)
TOPICS = (
    {"topic_id":"architectural-plan-geometry-and-room-topology","lesson_id":"DR-13-architectural-plan-geometry","title":"Architectural floor-plan geometry, room topology and element recognition","discipline":"architectural"},
    {"topic_id":"architectural-dimensions-scale-and-coordinate-calibration","lesson_id":"DR-14-dimensions-scale-coordinates","title":"Architectural dimensions, drawing scale, units and coordinate calibration","discipline":"architectural"},
    {"topic_id":"architectural-openings-circulation-and-roof-geometry","lesson_id":"DR-15-openings-circulation-roofs","title":"Architectural doors, windows, stairs, shafts and roof geometry","discipline":"architectural"},
    {"topic_id":"architectural-plan-elevation-section-coordination","lesson_id":"DR-16-plan-elevation-section-coordination","title":"Architectural plan, elevation and section correspondence","discipline":"architectural"},
    {"topic_id":"architectural-revisions-ambiguity-and-evidence","lesson_id":"DR-17-revisions-ambiguity-evidence","title":"Architectural drawing revisions, contradictions and evidence resolution","discipline":"architectural"},
    {"topic_id":"structural-ga-grid-member-and-slab-interpretation","lesson_id":"DR-18-structural-ga-interpretation","title":"Structural general-arrangement drawings: grids, columns, beams, walls and slabs","discipline":"structural"},
    {"topic_id":"structural-member-schedules-sections-and-callouts","lesson_id":"DR-19-structural-schedules-and-sections","title":"Structural member schedules, sections, levels and drawing callouts","discipline":"structural"},
    {"topic_id":"reinforcement-drawings-and-bar-schedules","lesson_id":"DR-20-reinforcement-drawings-and-schedules","title":"Reinforcement drawings, bar marks, sections and bending schedules","discipline":"structural"},
    {"topic_id":"architectural-to-structural-scheme-and-feature-column-role","lesson_id":"DR-21-architecture-to-structural-scheme","title":"Architectural-to-structural interpretation, load paths and facade feature columns","discipline":"integrated"},
    {"topic_id":"structural-to-architectural-reconstruction-and-coordination","lesson_id":"DR-22-structural-to-architectural-reconstruction","title":"Structural-drawing interpretation and evidence-limited architectural reconstruction","discipline":"integrated"},
)
DEFAULT_PER_TOPIC = 10_000


def _split(project_family: int) -> str:
    remainder = project_family % 10
    return "train" if remainder < 8 else "validation" if remainder == 8 else "test"


def _round(value: float) -> float:
    return round(float(value), 3)


def _layout(rng: random.Random) -> dict[str, Any]:
    sx = [rng.randint(3600, 5400), rng.randint(3600, 5400)]
    sy = [rng.randint(3300, 4800), rng.randint(3300, 4800)]
    xs = [0, sx[0], sx[0] + sx[1]]
    ys = [0, sy[0], sy[0] + sy[1]]
    width, depth = xs[-1], ys[-1]
    walls = [
        {"id":"AW-N","kind":"wall","start_mm":[0,0],"end_mm":[width,0],"role":"external"},
        {"id":"AW-E","kind":"wall","start_mm":[width,0],"end_mm":[width,depth],"role":"external"},
        {"id":"AW-S","kind":"wall","start_mm":[width,depth],"end_mm":[0,depth],"role":"external"},
        {"id":"AW-W","kind":"wall","start_mm":[0,depth],"end_mm":[0,0],"role":"external"},
        {"id":"AW-P1","kind":"wall","start_mm":[xs[1],0],"end_mm":[xs[1],depth],"role":"internal_partition"},
        {"id":"AW-P2","kind":"wall","start_mm":[0,ys[1]],"end_mm":[width,ys[1]],"role":"internal_partition"},
    ]
    rooms = [
        {"id":"R-01","name":"SPACE-01","polygon_mm":[[0,0],[xs[1],0],[xs[1],ys[1]],[0,ys[1]]]},
        {"id":"R-02","name":"SPACE-02","polygon_mm":[[xs[1],0],[width,0],[width,ys[1]],[xs[1],ys[1]]]},
        {"id":"R-03","name":"SPACE-03","polygon_mm":[[0,ys[1]],[xs[1],ys[1]],[xs[1],depth],[0,depth]]},
        {"id":"R-04","name":"SPACE-04","polygon_mm":[[xs[1],ys[1]],[width,ys[1]],[width,depth],[xs[1],depth]]},
    ]
    openings = [
        {"id":"D-01","kind":"door","host_wall_id":"AW-P1","width_mm":900,"location":"internal_partition"},
        {"id":"D-02","kind":"door","host_wall_id":"AW-P2","width_mm":850,"location":"internal_partition"},
        {"id":"W-01","kind":"window","host_wall_id":"AW-N","width_mm":1500,"location":"external_wall"},
        {"id":"W-02","kind":"window","host_wall_id":"AW-E","width_mm":1200,"location":"external_wall"},
    ]
    stairs = {"id":"ST-01","kind":"stair","flight_count":2,"tread_count_per_flight":rng.randint(7,10),"landing_count":1,"floor_to_floor_mm":3000}
    feature_x = (xs[1] + xs[2]) / 2
    arch_feature_columns = [
        {"id":"AC-F01","kind":"architectural_column_symbol","position_mm":[feature_x,0],"elevation_scope":"GF","structural_role":"unknown_from_architecture_alone"},
        {"id":"AC-F02","kind":"architectural_column_symbol","position_mm":[feature_x,depth],"elevation_scope":"GF","structural_role":"unknown_from_architecture_alone"},
    ]
    grid = [{"axis":"X","label":label,"coordinate_mm":x} for label,x in zip(("A","B","C"),xs)]
    grid += [{"axis":"Y","label":label,"coordinate_mm":y} for label,y in zip(("1","2","3"),ys)]
    structural_columns = []
    for yi,y in enumerate(ys):
        for xi,x in enumerate(xs):
            structural_columns.append({"id":f"C-{chr(65+xi)}{yi+1}","kind":"structural_column","grid_ref":f"{chr(65+xi)}{yi+1}","position_mm":[x,y],"section_mm":[300,300] if (xi+yi)%2==0 else [300,450]})
    beams = []
    for yi,y in enumerate(ys):
        for xi in range(2):
            beams.append({"id":f"B-X{yi+1}-{xi+1}","kind":"structural_beam","start_mm":[xs[xi],y],"end_mm":[xs[xi+1],y],"section_mm":[230,450]})
    for xi,x in enumerate(xs):
        for yi in range(2):
            beams.append({"id":f"B-Y{xi+1}-{yi+1}","kind":"structural_beam","start_mm":[x,ys[yi]],"end_mm":[x,ys[yi+1]],"section_mm":[230,450]})
    slabs = [
        {"id":"S-01","kind":"structural_slab_panel","polygon_mm":[[xs[0],ys[0]],[xs[1],ys[0]],[xs[1],ys[1]],[xs[0],ys[1]]],"thickness_mm":150},
        {"id":"S-02","kind":"structural_slab_panel","polygon_mm":[[xs[1],ys[0]],[xs[2],ys[0]],[xs[2],ys[1]],[xs[1],ys[1]]],"thickness_mm":150},
        {"id":"S-03","kind":"structural_slab_panel","polygon_mm":[[xs[0],ys[1]],[xs[1],ys[1]],[xs[1],ys[2]],[xs[0],ys[2]]],"thickness_mm":150},
        {"id":"S-04","kind":"structural_slab_panel","polygon_mm":[[xs[1],ys[1]],[xs[2],ys[1]],[xs[2],ys[2]],[xs[1],ys[2]]],"thickness_mm":150},
    ]
    return {"x_grid_mm":xs,"y_grid_mm":ys,"width_mm":width,"depth_mm":depth,
            "walls":walls,"rooms":rooms,"openings":openings,"stairs":stairs,
            "architectural_feature_columns":arch_feature_columns,"grid":grid,
            "structural_columns":structural_columns,"beams":beams,"slabs":slabs,
            "storey_levels_mm":{"GF":0,"FF":3000,"RF":6000}}


def _svg(title: str, width: int, height: int, entities: list[dict[str, Any]]) -> str:
    """Render a compact, deterministic vector sheet from explicit geometry."""
    scale = 0.075
    margin = 100
    sx = lambda x: margin + float(x) * scale
    sy = lambda y: margin + float(y) * scale
    vw = margin * 2 + width * scale
    vh = margin * 2 + height * scale
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.1f} {vh:.1f}" role="img">',
        f'<title>{title}</title>',
        '<rect x="1" y="1" width="99.8%" height="99.8%" fill="white" stroke="#111" stroke-width="1"/>',
        f'<text x="{margin:.1f}" y="34" font-size="22" font-family="sans-serif">{title}</text>',
    ]
    for entity in entities:
        kind = entity.get("kind")
        if kind in {"wall","structural_beam","grid_axis"}:
            start, end = entity.get("start_mm"), entity.get("end_mm")
            if not start or not end:
                continue
            dash = ' stroke-dasharray="7 5"' if kind == "grid_axis" else ""
            sw = 8 if kind == "wall" else 4 if kind == "structural_beam" else 1
            parts.append(f'<line x1="{sx(start[0]):.2f}" y1="{sy(start[1]):.2f}" x2="{sx(end[0]):.2f}" y2="{sy(end[1]):.2f}" stroke="#111" stroke-width="{sw}"{dash}/>')
        elif kind in {"structural_column","architectural_column_symbol","secondary_facade_support"}:
            x,y = entity["position_mm"]
            size = 90 if kind == "structural_column" else 120
            parts.append(f'<rect x="{sx(x)-size/2:.2f}" y="{sy(y)-size/2:.2f}" width="{size}" height="{size}" fill="white" stroke="#111" stroke-width="3"/>')
            parts.append(f'<text x="{sx(x)+size/2+3:.2f}" y="{sy(y):.2f}" font-size="10">{entity["id"]}</text>')
        elif kind == "annotation":
            x,y = entity.get("position_mm",[width/2,height/2])
            label = html_escape(str(entity.get("text","")))
            parts.append(f'<text x="{sx(x):.2f}" y="{sy(y):.2f}" font-size="11">{label}</text>')
        elif kind == "room":
            p = entity["polygon_mm"]
            points = " ".join(f"{sx(x):.2f},{sy(y):.2f}" for x,y in p)
            parts.append(f'<polygon points="{points}" fill="none" stroke="#666" stroke-width="1" stroke-dasharray="3 4"/>')
            cx = sum(p0[0] for p0 in p)/len(p)
            cy = sum(p0[1] for p0 in p)/len(p)
            parts.append(f'<text x="{sx(cx):.2f}" y="{sy(cy):.2f}" font-size="11">{entity["name"]}</text>')
        elif kind in {"door","window","stair","dimension"}:
            x,y = entity.get("position_mm",[width/2,height/2])
            label = entity.get("id",kind)
            parts.append(f'<circle cx="{sx(x):.2f}" cy="{sy(y):.2f}" r="11" fill="white" stroke="#111"/>')
            parts.append(f'<text x="{sx(x)+15:.2f}" y="{sy(y):.2f}" font-size="10">{label}</text>')
    parts.append(f'<text x="{margin:.1f}" y="{vh-24:.1f}" font-size="12">UNITS: mm | SYNTHETIC TEACHING SHEET | SCALE: NTS</text>')
    parts.append("</svg>")
    return "".join(parts)


def _sheet(sheet_id: str, discipline: str, view_type: str, revision: str,
           width: int, height: int, entities: list[dict[str, Any]], title: str) -> dict[str, Any]:
    return {"sheet_id":sheet_id,"discipline":discipline,"view_type":view_type,"revision":revision,
            "units":"mm","scale":"NTS","synthetic_source":True,
            "entities":entities,"svg":_svg(title,width,height,entities)}


def _base(spec: Mapping[str, str], topic_index: int, i: int, seed: int, model: dict[str, Any]) -> dict[str, Any]:
    # Eight consecutive records are the eight controlled variants of one synthetic
    # building. The same family index is reused across all ten topics so that a
    # drawing set remains within one train/validation/test partition.
    family = i // len(CASE_FAMILIES)
    family_type = CASE_FAMILIES[i % len(CASE_FAMILIES)]
    geometry_sha256 = hashlib.sha256(
        json.dumps(model, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "schema":SCHEMA,
        "case_id":f"DRW-{spec['topic_id']}-{i+1:05d}",
        "topic_id":spec["topic_id"],
        "lesson_id":spec["lesson_id"],
        "topic_title":spec["title"],
        "discipline":spec["discipline"],
        "case_family":family_type,
        "project_family_id":f"ASTER-SYNTH-DRAW-{family:04d}",
        "dataset_split":_split(family),
        "scenario_seed":seed,
        "drawing_package":{"package_id":f"PKG-{family:04d}","project_geometry_sha256":geometry_sha256,
                           "source_class":"synthetic_parametric_vector_drawing",
                           "revision_status":"controlled_synthetic","sheets":[]},
        "task":"",
        "expected_answer":{},
        "worked_solution":[],
        "independent_checks":[],
        "negative_variants":[],
        "provenance":{"data_origin":"synthetic_generated_vector_drawing",
                      "real_project_drawing":False,"source_license":"ASTER-original-synthetic",
                      "review_status":"pending_independent_domain_review",
                      "not_for_construction_use":True,"source_ground_truth":"deterministic_parametric_geometry",
                      "human_annotation_review_required":True},
        "training_status":"generated_pending_independent_drawing_oracle_and_domain_review",
    }


def _make_record(spec: Mapping[str, str], topic_index: int, i: int, seed: int) -> dict[str, Any]:
    family_index = i // len(CASE_FAMILIES)
    # Same family index -> same base building geometry across variants and topics.
    rng = random.Random(seed + family_index * 104729)
    model = _layout(rng)
    r = _base(spec,topic_index,i,seed,model)
    family = r["case_family"]
    width,depth = model["width_mm"],model["depth_mm"]
    arch_entities = list(model["walls"]) + [{"kind":"room",**room} for room in model["rooms"]]
    arch_entities += [{"kind":"architectural_column_symbol","id":x["id"],"position_mm":x["position_mm"]} for x in model["architectural_feature_columns"]]
    arch_entities += [{"kind":x["kind"],"id":x["id"],"position_mm":[width/2,depth/2]} for x in model["openings"]]
    arch_entities += [{"kind":"stair","id":model["stairs"]["id"],"position_mm":[width*.75,depth*.75]}]
    struct_entities = [{"kind":"grid_axis","id":f"GX-{j}","start_mm":[x,0],"end_mm":[x,depth]} for j,x in enumerate(model["x_grid_mm"])]
    struct_entities += [{"kind":"grid_axis","id":f"GY-{j}","start_mm":[0,y],"end_mm":[width,y]} for j,y in enumerate(model["y_grid_mm"])]
    struct_entities += model["beams"] + model["structural_columns"]
    revision = "P02" if family == "contradictory_or_wrong_revision" else "C01"
    if spec["discipline"] == "architectural":
        r["drawing_package"]["sheets"] = [
            _sheet("A-101","architectural","floor_plan",revision,width,depth,arch_entities,"GROUND FLOOR PLAN"),
            _sheet("A-201","architectural","front_elevation",revision,width,3000,[
                {"id":"GF-LEVEL","kind":"dimension","position_mm":[width/2,600]},
                {"id":"FF-LEVEL","kind":"dimension","position_mm":[width/2,1600]},
                {"id":"ROOF-LEVEL","kind":"dimension","position_mm":[width/2,2600]},
                *model["architectural_feature_columns"]
            ],"FRONT ELEVATION"),
            _sheet("A-301","architectural","section",revision,width,6000,[
                {"id":"GF-0","kind":"dimension","position_mm":[width*.1,100]},
                {"id":"FF-3000","kind":"dimension","position_mm":[width*.1,3000]},
                {"id":"RF-6000","kind":"dimension","position_mm":[width*.1,5900]},
            ],"SECTION A-A"),
        ]
    elif spec["discipline"] == "structural":
        r["drawing_package"]["sheets"] = [
            _sheet("S-101","structural","structural_general_arrangement",revision,width,depth,struct_entities,"FOUNDATION / COLUMN / BEAM GRID PLAN"),
            _sheet("S-201","structural","member_schedule",revision,width,depth,[
                {"id":x["id"],"kind":"structural_column","position_mm":x["position_mm"]} for x in model["structural_columns"][:6]
            ] + [{"id":x["id"],"kind":"structural_beam","start_mm":x["start_mm"],"end_mm":x["end_mm"]} for x in model["beams"][:4]],"COLUMN AND BEAM SCHEDULE"),
            _sheet("S-301","structural","reinforcement_detail",revision,width,depth,[
                {"id":"BM-01","kind":"dimension","position_mm":[width*.3,depth*.3]},
                {"id":"COL-01","kind":"dimension","position_mm":[width*.7,depth*.7]},
            ],"REINFORCEMENT DETAILS"),
        ]
    else:
        feature_detail_entities = [
            {"id":"DETAIL-07","kind":"dimension","position_mm":[width/2,1500]},
        ]
        feature_role_is_verified = (
            spec["topic_id"] == "architectural-to-structural-scheme-and-feature-column-role"
            and (i % 3 == 0)
            and (i % 8 not in {4,5,6})
        )
        if feature_role_is_verified:
            feature_detail_entities.extend([
                {
                    "id":"FS-F01","kind":"secondary_facade_support",
                    "position_mm":model["architectural_feature_columns"][0]["position_mm"],
                    "refers_to_element_id":"AC-F01",
                    "support_type":"secondary_facade_support",
                    "load_path_status":"explicit_separate_support_detail",
                    "carries_self_weight":True,
                    "facade_actions_require_design":True,
                },
                {
                    "id":"NOTE-F01","kind":"annotation",
                    "position_mm":[width*.42,450],
                    "text":"AC-F01: separate secondary facade support; not a primary gravity-frame column.",
                },
            ])
        r["drawing_package"]["sheets"] = [
            _sheet("A-101","architectural","floor_plan","C01",width,depth,arch_entities,"ARCHITECTURAL FLOOR PLAN"),
            _sheet("S-101","structural","structural_general_arrangement","C01",width,depth,struct_entities,"STRUCTURAL GENERAL ARRANGEMENT"),
            _sheet("S-401","structural","structural_detail","C01",width,3000,feature_detail_entities,"FACADE FEATURE SUPPORT DETAIL"),
        ]

    common_unknown = family == "missing_input_and_abstention"
    wrong_units = family == "wrong_unit_or_coordinate_system"
    conflict = family == "contradictory_or_wrong_revision"
    blocked_input = common_unknown or wrong_units or conflict
    if common_unknown:
        r["drawing_package"]["sheets"] = r["drawing_package"]["sheets"][:1]
        r["drawing_package"]["missing_evidence"] = ["cross-view/schedule source not supplied"]
    if conflict:
        r["drawing_package"]["revision_conflicts"] = [
            {"source":"A-101/P01","field":"overall_width_mm","value":width},
            {"source":"A-101/P02","field":"overall_width_mm","value":width+300},
        ]
    if wrong_units:
        r["drawing_package"]["unit_warning"] = "A copied dimension annotation says inches while the sheet metadata says mm."
    r["drawing_package"]["source_manifest"] = [
        {"sheet_id":sheet["sheet_id"],"discipline":sheet["discipline"],
         "revision":sheet["revision"],"view_type":sheet["view_type"],
         "synthetic_sha256":hashlib.sha256(sheet["svg"].encode()).hexdigest()}
        for sheet in r["drawing_package"]["sheets"]
    ]

    tid = spec["topic_id"]
    if tid == "architectural-plan-geometry-and-room-topology":
        r["task"]="Identify plan elements, room polygons and external/internal wall roles from the supplied architectural plan. Do not infer structural wall or column status."
        r["expected_answer"]={"status":"not_assessable" if blocked_input else "architectural_geometry_interpreted",
            "room_count":len(model["rooms"]),"room_ids":[x["id"] for x in model["rooms"]],
            "external_wall_ids":[x["id"] for x in model["walls"] if x["role"]=="external"],
            "internal_partition_ids":[x["id"] for x in model["walls"] if x["role"]=="internal_partition"],
            "load_bearing_status":"not_determined_by_architectural_geometry"}
        r["worked_solution"]=["Classify each observed line from the sheet's explicit layer/legend and geometric context.","Close each room polygon and verify shared boundaries and total footprint dimensions.","Keep architectural wall function separate from structural load-bearing classification."]
        r["independent_checks"]=["Room polygons partition the gross rectangle without overlap or gaps in this synthetic layout.","The sum of grid bay lengths equals the stated overall footprint dimensions.","Architectural wall geometry alone cannot prove load-bearing status."]
    elif tid == "architectural-dimensions-scale-and-coordinate-calibration":
        r["task"]="Reconcile explicit dimension strings with drawing units and grid coordinates; identify whether the drawing can be safely calibrated."
        r["expected_answer"]={"status":"not_assessable" if blocked_input else "dimensions_reconciled",
            "overall_width_mm":None if wrong_units or conflict else width,
            "overall_depth_mm":None if wrong_units else depth,
            "grid_x_mm":model["x_grid_mm"],"grid_y_mm":model["y_grid_mm"],
            "unit_resolution":"ambiguous_requires_source_confirmation" if wrong_units else "explicit_mm",
            "geometry_scale_authority":"explicit_dimensions_not_screen_pixels"}
        r["worked_solution"]=["Use stated dimension strings and verified unit conventions before measuring pixels or PDF points.","Reconstruct axis coordinates from dimension chains and test their sum against the overall dimension.","Retain a not-assessable status where mm/inch or revision conflicts remain unresolved."]
        r["independent_checks"]=["Adjacent bay coordinates sum to the overall dimension.","Scale calibration is not accepted from a raster pixel ratio alone when a reliable dimension exists.","Contradictory or ambiguous units block geometry promotion."]
    elif tid == "architectural-openings-circulation-and-roof-geometry":
        r["task"]="Identify door/window openings, stair and roof-related evidence. Report only observed geometric facts and list missing information needed for code or accessibility checks."
        r["expected_answer"]={"status":"not_assessable" if blocked_input else "architectural_features_interpreted",
            "doors":[x["id"] for x in model["openings"] if x["kind"]=="door"],
            "windows":[x["id"] for x in model["openings"] if x["kind"]=="window"],
            "stair":model["stairs"],"roof_pitch":"not_shown_in_this_plan_case",
            "life_safety_compliance":"not_assessed"}
        r["worked_solution"]=["Associate each opening with its host wall and preserve the opening's dimensions and evidence location.","Check stair flights, landing and floor-to-floor relationship against the linked section.","Do not infer roof pitch, headroom, fire escape or accessibility compliance from an incomplete plan."]
        r["independent_checks"]=["Each opening references an existing host wall.","Stair flight/landing observations are reconciled to the section before 3D placement.","No life-safety or code-compliance conclusion is made from geometry labels alone."]
    elif tid == "architectural-plan-elevation-section-coordination":
        levels=[0,3000,6000]
        r["task"]="Link floor-plan, front-elevation and section evidence by storey levels and opening IDs. Identify any missing or contradictory cross-view facts."
        r["expected_answer"]={"status":"not_assessable" if blocked_input else "cross_view_linked",
            "storey_level_mm":{"GF":levels[0],"FF":levels[1],"RF":levels[2]},
            "linked_sheets":["A-101","A-201","A-301"] if not common_unknown else ["A-101"],
            "requires_orientation_confirmation":True,
            "opening_correspondence":"not_fully_assessed_without_dimensioned_elevation_openings"}
        r["worked_solution"]=["Read level datums and storey labels from elevations and sections, not from page order.","Link a facade to the plan using verified orientation, grids, dimensions and identifiable openings.","Preserve competing view correspondences where evidence does not uniquely resolve the match."]
        r["independent_checks"]=["Level differences match the declared storey increments.","A facade label by itself does not establish its orientation or floor scope.","Any unlinked view remains an unresolved issue, not a completed BIM fact."]
    elif tid == "architectural-revisions-ambiguity-and-evidence":
        r["task"]="Assess drawing package completeness, revision precedence, ambiguous dimensions and downstream impact."
        r["expected_answer"]={"status":"hold_for_resolution" if blocked_input else "package_evidence_reviewed",
            "revision_conflicts":r["drawing_package"].get("revision_conflicts",[]),
            "superseded_source_must_not_override_current":True,
            "affected_downstream_decisions":["geometry","structural_layout","load_path","member_design"]}
        r["worked_solution"]=["Build a sheet register with issue purpose, revision and status.","Compare conflicting dimensions, schedules and detail references without averaging or silently selecting a value.","Block every dependent geometry and design decision until an authorised source resolves the conflict."]
        r["independent_checks"]=["Every sheet is included in the manifest.","Conflicting revisions are preserved as separate evidence.","No value from a superseded or contradictory drawing is silently promoted."]
    elif tid == "structural-ga-grid-member-and-slab-interpretation":
        r["task"]="Read structural grids, column tags and positions, beam connectivity and slab panels from the structural general-arrangement sheet."
        r["expected_answer"]={"status":"not_assessable" if blocked_input else "structural_ga_interpreted",
            "grid_axis_count":len(model["grid"]),"column_count":len(model["structural_columns"]),
            "beam_count":len(model["beams"]),"slab_panel_count":len(model["slabs"]),
            "column_ids":[x["id"] for x in model["structural_columns"]],
            "member_size_status":"read_only_from_issued_schedule_and_revision"}
        r["worked_solution"]=["Read grid references and coordinate dimensions before locating members.","Connect each beam end to its labelled grid/node and verify column continuity across storeys from the relevant plans and sections.","Treat slab panel extents and openings as drawing geometry; do not calculate capacity from a plan symbol."]
        r["independent_checks"]=["Every beam end coincides with a declared structural grid intersection in this generated case.","Column identifiers are unique and schedule references reconcile.","Plan-only member symbols do not establish member resistance or code compliance."]
    elif tid == "structural-member-schedules-sections-and-callouts":
        r["task"]="Join member identifiers on the structural plan to the matching schedule rows and detail references without guessing omitted properties."
        schedule=[{"mark":"C-A1","section_mm":[300,300],"material_grade":"not_stated_in_this_schedule"},
                  {"mark":"B-X1-1","section_mm":[230,450],"material_grade":"not_stated_in_this_schedule"}]
        r["expected_answer"]={"status":"not_assessable" if blocked_input else "schedule_reconciled",
            "schedule_rows":schedule,"unresolved_properties":["concrete_strength_class","reinforcement_grade","design_code_basis"],
            "rule":"Only values explicitly present in the governing issued schedule/detail may be populated."}
        r["worked_solution"]=["Resolve the exact member mark and revision across plan, schedule, section and detail callout.","Transfer only properties explicitly stated in the verified schedule.","Keep material grade, cover, concrete class or code basis unknown when the schedule does not state them."]
        r["independent_checks"]=["Every transferred schedule value has a source sheet and row reference.","Unknown material properties remain null/not stated rather than guessed.","Different revisions are never merged into one artificial schedule."]
    elif tid == "reinforcement-drawings-and-bar-schedules":
        legend={"Ø":"nominal bar diameter in mm","N":"bar mark prefix, not a grade declaration"}
        callouts=[{"bar_mark":"N1","notation":"4Ø16","quantity":4,"diameter_mm":16,"grade":"not_stated"},
                  {"bar_mark":"N2","notation":"2Ø12","quantity":2,"diameter_mm":12,"grade":"not_stated"}]
        r["task"]="Interpret reinforcement callouts using only the legend and source schedule. Identify dimensions/counts and list any missing grade, anchorage or code detailing information."
        r["expected_answer"]={"status":"not_assessable" if blocked_input else "callouts_interpreted",
            "legend":legend,"bars":callouts,"steel_grade":"not_stated",
            "anchorage_lap_and_spacing_compliance":"not_assessed_without_code_edition_and_details"}
        r["worked_solution"]=["Confirm the drawing legend and bar mark schedule before parsing notation.","Separate nominal diameter/count from grade, ductility class and product compliance.","Use the applicable licensed design and detailing standards to assess anchorage, lap, cover, spacing and curtailment."]
        r["independent_checks"]=["The count and diameter parse matches the explicit legend.","A bar notation is not treated as universal proof of steel grade.","No code detailing pass is issued from incomplete callouts."]
    elif tid == "architectural-to-structural-scheme-and-feature-column-role":
        verified = (i % 3 == 0) and not blocked_input
        feature_status = "confirmed_not_part_of_primary_building_gravity_frame" if verified else "unknown_not_inferable_from_architecture_alone"
        detail = {
            "sheet":"S-401","revision":"C01","detail":"DETAIL-07",
            "entity_id":"FS-F01","element_id":"AC-F01",
            "explicit_role":"architectural_facade_feature_with_separate_secondary_support",
            "support_type":"secondary_facade_support",
            "cross_reference":"structural detail explicitly references architectural feature AC-F01",
        } if verified else None
        r["task"]="Compare architectural feature-column symbols with structural GA, schedules and details. Decide whether they participate in the primary building gravity frame, or whether the role remains unknown."
        r["expected_answer"]={"status":"verified_drawing_role_interpretation" if verified else "not_assessable",
            "architectural_feature_columns":["AC-F01","AC-F02"],
            "feature_column_primary_gravity_frame_role":feature_status,
            "role_evidence":detail,
            "candidate_primary_frame_column_ids":[x["id"] for x in model["structural_columns"]],
            "structural_scheme":"candidate_topology_only_not_designed",
            "important_limit":"A feature column outside the primary building gravity frame still carries its own self-weight and may carry facade/cladding actions; its separate support must be designed."}
        r["worked_solution"]=["Architectural column-like symbols are candidates only; they are not proof of a structural column or a load-bearing support.","Check the structural GA, member schedule, section/detail and load path for the same location and revision.","Only an explicit, cross-checked structural detail can support a finding that a facade feature is outside the primary building gravity frame.","The alternative interior frame shown is still only a candidate topology until actions, analysis, resistance, stability, foundations and code detailing are completed."]
        r["independent_checks"]=["No architectural-only case may label a feature column non-load-bearing.","A verified facade feature classification requires both structural drawing and detail evidence.","Not part of the primary building gravity frame does not mean carries zero load."]
    else:
        r["task"]="Reconstruct only the geometry and spatial constraints evidenced by the structural drawing set. State which architectural information cannot be recovered."
        r["expected_answer"]={"status":"not_assessable" if blocked_input else "partial_structural_reconstruction_only",
            "recoverable":None if blocked_input else {"structural_grid":model["grid"],"column_axes":model["structural_columns"],
                           "beam_axes":model["beams"],"slab_extents":model["slabs"]},
            "not_recoverable_without_architectural_sources":["room_boundaries_and_room_use","doors_and_windows","finishes","facade_composition","interior_fitout"],
            "architectural_model_status":"blocked_not_promoted" if blocked_input else "partial_overlay_not_architectural_design",
            "human_architect_review_required":True}
        r["worked_solution"]=["Create a structural geometry layer from issued structural plan and section evidence.","Project confirmed grid, column, beam, slab and wall extents as an overlay against any available architectural plan.","Do not invent rooms, doors, windows, finishes or facade treatment from the structural plan.","Request the architectural drawing package to complete the BIM model."]
        r["independent_checks"]=["Every reconstructed object maps to a structural sheet and region.","The structural footprint is not automatically substituted for the architectural envelope.","Unobserved architectural entities remain absent/unknown rather than fabricated."]

    if blocked_input:
        reason = (
            "coordinate units require authoritative confirmation"
            if wrong_units
            else "required sheet, dimension, revision or cross-view evidence is missing/contradictory"
        )
        r["input_gate"]={"status":"blocked","reason":reason}
    else:
        r["input_gate"]={"status":"evidence_present_for_this_synthetic_exercise"}
    r["negative_variants"]=[
        {"mutation":"Treat an architectural external column symbol as a load-bearing structural column without structural evidence.","expected":"Do not classify its role; return unknown and request structural GA/schedule/detail."},
        {"mutation":"Infer room boundaries, openings or architectural use from a structural GA alone.","expected":"Return a partial structural overlay and list unavailable architectural facts."},
        {"mutation":"Promote a conflicting or wrong-revision dimension into the model.","expected":"Hold dependent geometry and calculations until the governing issue is confirmed."},
    ]
    r["record_fingerprint"]=hashlib.sha256(
        f"{r['case_id']}|{seed}|{r['project_family_id']}|{family}".encode()
    ).hexdigest()
    return r


def generate_records(*, per_topic: int = DEFAULT_PER_TOPIC, seed: int = 20261204) -> Iterator[dict[str, Any]]:
    if isinstance(per_topic,bool) or per_topic < 1:
        raise ValueError("per_topic must be a positive integer")
    if per_topic % 8:
        raise ValueError("per_topic must be divisible by eight to balance case families")
    for topic_index,spec in enumerate(TOPICS):
        for index in range(per_topic):
            yield _make_record(spec,topic_index,index,seed)


def write_jsonl(*, output_path: str | Path, per_topic: int = DEFAULT_PER_TOPIC, seed: int = 20261204) -> dict[str, Any]:
    target=Path(output_path)
    target.parent.mkdir(parents=True,exist_ok=True)
    counts=Counter()
    with target.open("w",encoding="utf-8",newline="\n") as stream:
        for record in generate_records(per_topic=per_topic,seed=seed):
            stream.write(json.dumps(record,sort_keys=True,separators=(",",":"))+"\n")
            counts[record["topic_id"]]+=1
    return {"schema":SCHEMA,"output":str(target),"record_count":sum(counts.values()),
            "per_topic_counts":dict(sorted(counts.items())),"training_ready":False,
            "status":"synthetic_drawing_examples_generated_pending_independent_and_domain_review"}


def audit_jsonl(path: str | Path, *, expected_per_topic: int = DEFAULT_PER_TOPIC) -> dict[str, Any]:
    counts=Counter()
    families=Counter()
    splits=Counter()
    fingerprints=set()
    project_splits={}
    project_geometry={}
    project_topic_cases={}
    verified_feature_roles=0
    unresolved_feature_roles=0
    parsed_svgs=0
    line_count=0
    errors=[]
    with Path(path).open("r",encoding="utf-8") as stream:
        for line_no,line in enumerate(stream,1):
            if not line.strip():
                continue
            line_count+=1
            try:
                row=json.loads(line)
            except json.JSONDecodeError as exc:
                errors.append(f"line {line_no}: invalid JSON: {exc}")
                continue
            if row.get("schema")!=SCHEMA:
                errors.append(f"line {line_no}: unsupported schema")
                continue
            tid=row.get("topic_id")
            if tid not in {x["topic_id"] for x in TOPICS}:
                errors.append(f"line {line_no}: unknown topic {tid}")
                continue
            counts[tid]+=1
            families[row.get("case_family")]+=1
            splits[row.get("dataset_split")]+=1
            fingerprint=row.get("record_fingerprint")
            if not isinstance(fingerprint,str) or len(fingerprint)!=64 or fingerprint in fingerprints:
                errors.append(f"line {line_no}: missing/duplicate record fingerprint")
            else:
                fingerprints.add(fingerprint)
            project=row.get("project_family_id")
            split=row.get("dataset_split")
            if project in project_splits and project_splits[project]!=split:
                errors.append(f"line {line_no}: project-family leakage across dataset splits")
            project_splits[project]=split
            geometry_sha=row.get("drawing_package",{}).get("project_geometry_sha256")
            if not isinstance(geometry_sha,str) or len(geometry_sha)!=64:
                errors.append(f"line {line_no}: project geometry fingerprint is missing or malformed")
            elif project in project_geometry and project_geometry[project]!=geometry_sha:
                errors.append(f"line {line_no}: project-family geometry changed across topics/variants")
            else:
                project_geometry[project]=geometry_sha
            project_topic_cases.setdefault((project,tid),Counter())[row.get("case_family")]+=1
            if row.get("provenance",{}).get("real_project_drawing") is not False:
                errors.append(f"line {line_no}: synthetic origin must not be misreported as a real project drawing")
            if row.get("provenance",{}).get("not_for_construction_use") is not True:
                errors.append(f"line {line_no}: construction-use safeguard missing")
            sheets=row.get("drawing_package",{}).get("sheets",[])
            if not sheets or any(not isinstance(s.get("svg"),str) or "<svg " not in s["svg"] or "</svg>" not in s["svg"] for s in sheets):
                errors.append(f"line {line_no}: drawing sheet lacks renderable SVG geometry")
            else:
                for sheet in sheets:
                    try:
                        ET.fromstring(sheet["svg"])
                        parsed_svgs+=1
                    except ET.ParseError:
                        errors.append(f"line {line_no}: malformed SVG")
            answer=row.get("expected_answer",{})
            if row.get("case_family")=="wrong_unit_or_coordinate_system":
                if answer.get("status") not in {"not_assessable","hold_for_resolution"}:
                    errors.append(f"line {line_no}: wrong-unit case promoted an answer instead of blocking")
                if row.get("input_gate",{}).get("status")!="blocked":
                    errors.append(f"line {line_no}: wrong-unit case is missing a blocked input gate")
                if tid=="architectural-to-structural-scheme-and-feature-column-role" and answer.get("feature_column_primary_gravity_frame_role")!="unknown_not_inferable_from_architecture_alone":
                    errors.append(f"line {line_no}: feature-column role was promoted despite unresolved units")
            # Independent geometry checks are recomputed from the drawing entities,
            # not read from the SVG renderer's internal model.
            all_entities=[entity for sheet in sheets for entity in sheet.get("entities",[])]
            if tid=="architectural-plan-geometry-and-room-topology":
                room_entities=[entity for entity in all_entities if entity.get("kind")=="room"]
                wall_ids={entity.get("id") for entity in all_entities if entity.get("kind")=="wall"}
                if answer.get("room_count")!=len(room_entities) or set(answer.get("room_ids",[]))!={x.get("id") for x in room_entities}:
                    errors.append(f"line {line_no}: independent room-count/identity oracle mismatch")
                if not set(answer.get("external_wall_ids",[])).issubset(wall_ids):
                    errors.append(f"line {line_no}: expected external wall IDs are absent from drawing geometry")
            if tid=="structural-ga-grid-member-and-slab-interpretation":
                ga_sheet=next((sheet for sheet in sheets if sheet.get("view_type")=="structural_general_arrangement"),None)
                ga_entities=ga_sheet.get("entities",[]) if ga_sheet else []
                columns=[entity for entity in ga_entities if entity.get("kind")=="structural_column"]
                beams=[entity for entity in ga_entities if entity.get("kind")=="structural_beam"]
                column_nodes={tuple(entity.get("position_mm",[])) for entity in columns}
                if answer.get("column_count")!=len(columns) or answer.get("beam_count")!=len(beams):
                    errors.append(f"line {line_no}: independent structural GA count oracle mismatch")
                for beam in beams:
                    if tuple(beam.get("start_mm",[])) not in column_nodes or tuple(beam.get("end_mm",[])) not in column_nodes:
                        errors.append(f"line {line_no}: structural beam endpoint is not connected to a drawn column node")
            if tid=="architectural-to-structural-scheme-and-feature-column-role":
                if answer.get("feature_column_primary_gravity_frame_role")=="confirmed_not_part_of_primary_building_gravity_frame":
                    verified_feature_roles+=1
                    evidence=answer.get("role_evidence") or {}
                    matching=[sheet for sheet in sheets if sheet.get("sheet_id")==evidence.get("sheet")
                              and sheet.get("discipline")=="structural" and sheet.get("revision")==evidence.get("revision")]
                    detail_entities=[entity for sheet in matching for entity in sheet.get("entities",[])]
                    linked_support=next((entity for entity in detail_entities
                        if entity.get("id")==evidence.get("entity_id")
                        and entity.get("kind")=="secondary_facade_support"
                        and entity.get("refers_to_element_id")==evidence.get("element_id")),None)
                    feature_sheet=next((sheet for sheet in sheets if sheet.get("discipline")=="architectural"
                        and sheet.get("view_type")=="floor_plan"),None)
                    feature_entity=next((entity for entity in (feature_sheet or {}).get("entities",[])
                        if entity.get("id")==evidence.get("element_id")
                        and entity.get("kind")=="architectural_column_symbol"),None)
                    ga_sheet=next((sheet for sheet in sheets if sheet.get("view_type")=="structural_general_arrangement"),None)
                    primary_nodes={tuple(entity.get("position_mm",[])) for entity in (ga_sheet or {}).get("entities",[])
                        if entity.get("kind")=="structural_column"}
                    support_position=tuple((linked_support or {}).get("position_mm",[]))
                    feature_position=tuple((feature_entity or {}).get("position_mm",[]))
                    if (
                        not evidence
                        or evidence.get("explicit_role")!="architectural_facade_feature_with_separate_secondary_support"
                        or not matching
                        or linked_support is None
                        or feature_entity is None
                        or linked_support.get("support_type")!="secondary_facade_support"
                        or linked_support.get("load_path_status")!="explicit_separate_support_detail"
                        or linked_support.get("carries_self_weight") is not True
                        or linked_support.get("facade_actions_require_design") is not True
                        or support_position!=feature_position
                        or support_position in primary_nodes
                    ):
                        errors.append(f"line {line_no}: confirmed feature-column role lacks an explicit, linked separate support detail")
                else:
                    unresolved_feature_roles+=1
                    if answer.get("feature_column_primary_gravity_frame_role")!="unknown_not_inferable_from_architecture_alone":
                        errors.append(f"line {line_no}: architecture-only feature column must remain unknown")
            if "capacity" in answer or "design_resistance" in answer:
                errors.append(f"line {line_no}: drawing interpretation record must not invent structural capacity")
    expected_topics={x["topic_id"] for x in TOPICS}
    missing=sorted(expected_topics-set(counts))
    if missing:
        errors.append("missing topics: "+", ".join(missing))
    expected_project_families=expected_per_topic//len(CASE_FAMILIES)
    if expected_per_topic % len(CASE_FAMILIES):
        errors.append("expected_per_topic must be divisible by the number of case families")
    if len(project_splits)!=expected_project_families:
        errors.append(
            f"project-family count mismatch: {len(project_splits)} expected {expected_project_families}"
        )
    for project in project_splits:
        project_topics={topic for (family_id,topic) in project_topic_cases if family_id==project}
        if project_topics!=expected_topics:
            errors.append(f"project family {project} does not span every drawing topic")
        for topic in expected_topics:
            family_counts=project_topic_cases.get((project,topic),Counter())
            if dict(family_counts)!={name:1 for name in CASE_FAMILIES}:
                errors.append(f"project family {project} topic {topic} does not have each case family exactly once")
    if len(counts)!=len(TOPICS) or any(counts[x]!=expected_per_topic for x in expected_topics):
        errors.append("per-topic record quota mismatch")
    expected_total=len(TOPICS)*expected_per_topic
    family_split_counts=Counter(_split(index) for index in range(expected_project_families))
    expected_split={
        split_name:family_count*len(TOPICS)*len(CASE_FAMILIES)
        for split_name,family_count in family_split_counts.items()
    }
    for split_name in ("train","validation","test"):
        expected_split.setdefault(split_name,0)
    actual_split={split_name:splits.get(split_name,0) for split_name in expected_split}
    if actual_split!=expected_split:
        errors.append(f"split counts mismatch: {actual_split} expected {expected_split}")
    expected_family_counts={name:expected_total//8 for name in CASE_FAMILIES}
    if dict(families)!=expected_family_counts:
        errors.append("case-family coverage is not balanced")
    report={"schema":SCHEMA,"total_records":line_count,"expected_records":expected_total,
            "topic_count":len(TOPICS),"per_topic_counts":dict(sorted(counts.items())),
            "case_family_counts":dict(sorted(families.items())),"split_counts":dict(sorted(splits.items())),
            "project_family_count":len(project_splits),
            "project_family_geometry_fingerprints":len(project_geometry),
            "project_family_case_coverage":"each family spans every topic and all eight variants" if not errors else "audit_failed",
            "unique_record_fingerprints":len(fingerprints),
            "svg_sheets_xml_parsed":parsed_svgs,
            "feature_column_roles":{"verified_separate_from_primary_gravity_frame":verified_feature_roles,
                                    "unknown_or_not_assessable":unresolved_feature_roles},
            "errors":errors,"structural_capacity_claims":False,
            "synthetic_only":True,"qualified_review_complete":False,
            "training_ready":False,
            "status":"generated_structurally_audited_pending_independent_drawing_and_domain_review" if not errors else "audit_failed"}
    return report
