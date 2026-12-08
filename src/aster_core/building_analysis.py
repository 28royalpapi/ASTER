"""Building-level gravity load take-down and per-column design orchestration.

Bounded first layer: aggregates reviewed panel and line loads to identified
column stacks, adds column self-weight, applies project-supplied combinations,
and invokes ASTER's existing bounded column solver for every segment/combination.

It does NOT extract columns from raw drawings, analyse slabs/beams, calculate
their reactions, or perform global frame stiffness analysis. Support shares and
column moments must come from reviewed/verified upstream engineering records.
"""
from __future__ import annotations

from collections import defaultdict
from math import hypot
from typing import Any, Mapping

from .column_design import ColumnDesignRequest, design_rectangular_rc_column

SCHEMA_ID = "aster_building_structural_analysis_v1"
TOL = 1e-8


class BuildingAnalysisInputError(ValueError):
    """Invalid or incomplete building structural-analysis input."""


def _obj(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise BuildingAnalysisInputError(f"{label} must be an object")
    return value


def _number(value: Any, label: str, *, zero: bool = False) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise BuildingAnalysisInputError(f"{label} must be numeric") from exc
    if result < 0 if zero else result <= 0:
        raise BuildingAnalysisInputError(
            f"{label} must be {'non-negative' if zero else 'greater than zero'}"
        )
    return result


def _source(item: Mapping[str, Any], label: str) -> str:
    reference = str(item.get("source_reference", "")).strip()
    if not reference or item.get("verification_status") not in {
        "verified", "illustrative_fixture_not_for_design"
    }:
        raise BuildingAnalysisInputError(
            f"{label} requires a source_reference and a verified or explicitly illustrative status"
        )
    if not str(item.get("reviewer_role", "")).strip() or not str(
        item.get("reviewer_registration", "")
    ).strip():
        raise BuildingAnalysisInputError(
            f"{label} requires reviewer_role and reviewer_registration"
        )
    return reference


def _area_m2(points: Any, label: str) -> float:
    if not isinstance(points, list) or len(points) < 3:
        raise BuildingAnalysisInputError(f"{label} requires at least three polygon vertices")
    vertices = []
    for point in points:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise BuildingAnalysisInputError(f"{label} vertices must be [x_mm, y_mm]")
        vertices.append((float(point[0]), float(point[1])))
    twice = sum(
        a[0] * b[1] - b[0] * a[1]
        for a, b in zip(vertices, vertices[1:] + vertices[:1])
    )
    area = abs(twice) / 2_000_000.0
    if area <= TOL:
        raise BuildingAnalysisInputError(f"{label} has zero polygon area")
    return area


def _shares(raw: Any, element_id: str, stack_ids: set[str]) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not raw:
        raise BuildingAnalysisInputError(
            f"{element_id} requires explicit support_shares; load paths are never guessed"
        )
    result, seen = [], set()
    sum_g = sum_q = 0.0
    for item in raw:
        _obj(item, f"{element_id}.support_shares item")
        stack = str(item.get("stack_id", "")).strip()
        if stack not in stack_ids or stack in seen:
            raise BuildingAnalysisInputError(
                f"{element_id} has unknown or duplicate support column stack {stack!r}"
            )
        seen.add(stack)
        g = _number(item.get("permanent_share"), f"{element_id}/{stack}/permanent_share", zero=True)
        q = _number(item.get("variable_share"), f"{element_id}/{stack}/variable_share", zero=True)
        if g > 1 + TOL or q > 1 + TOL:
            raise BuildingAnalysisInputError(f"{element_id} support shares cannot exceed 1")
        sum_g += g
        sum_q += q
        result.append({"stack_id": stack, "g": g, "q": q})
    if abs(sum_g - 1) > 1e-6 or abs(sum_q - 1) > 1e-6:
        raise BuildingAnalysisInputError(
            f"{element_id} permanent and variable support shares must each sum to 1 "
            f"(got G={sum_g:g}, Q={sum_q:g})"
        )
    return result


def classify_column_action(moment_x_kNm: float, moment_y_kNm: float) -> str:
    """Uniaxial is bending about one principal axis; biaxial is about both."""
    x = abs(moment_x_kNm) > TOL
    y = abs(moment_y_kNm) > TOL
    if x and y:
        return "biaxial_bending_about_both_principal_axes"
    if x or y:
        return "uniaxial_bending_about_one_principal_axis"
    return "axial_action_no_applied_frame_moment_recorded"


def _validate(raw: Mapping[str, Any]) -> dict[str, Any]:
    if raw.get("schema_id") != SCHEMA_ID:
        raise BuildingAnalysisInputError(f"schema_id must be {SCHEMA_ID!r}")
    project = dict(_obj(raw.get("project"), "project"))
    for field in (
        "project_id", "country", "local_approving_authority",
        "design_standard", "design_edition", "design_basis_reference",
    ):
        if not str(project.get(field, "")).strip():
            raise BuildingAnalysisInputError(f"project.{field} is required")
    if project.get("analysis_model_status") not in {
        "reviewed_structural_model", "illustrative_fixture_not_for_design"
    }:
        raise BuildingAnalysisInputError(
            "project.analysis_model_status must identify a reviewed model or an illustrative fixture; "
            "raw architectural/DXF geometry is not yet a structural model"
        )

    raw_segments = raw.get("column_segments")
    if not isinstance(raw_segments, list) or not raw_segments:
        raise BuildingAnalysisInputError("At least one column segment is required")
    segments, segment_ids, stack_ids = [], set(), set()
    for item in raw_segments:
        _obj(item, "column_segments item")
        sid = str(item.get("segment_id", "")).strip()
        stack = str(item.get("stack_id", "")).strip()
        mark = str(item.get("column_mark", "")).strip()
        if not sid or sid in segment_ids or not stack or not mark:
            raise BuildingAnalysisInputError(
                "Each column segment needs unique segment_id, stack_id and column_mark"
            )
        source = _source(item, f"column segment {sid}")
        if not isinstance(item.get("storey_index"), int) or item["storey_index"] < 0:
            raise BuildingAnalysisInputError(f"{sid}.storey_index must be a non-negative integer")
        bottom = _number(item.get("bottom_elevation_mm"), f"{sid}.bottom_elevation_mm", zero=True)
        top = _number(item.get("top_elevation_mm"), f"{sid}.top_elevation_mm")
        if top <= bottom:
            raise BuildingAnalysisInputError(f"{sid} top elevation must exceed bottom elevation")
        entities = item.get("drawing_entity_ids")
        if not item.get("source_sheet_reference") or not isinstance(entities, list) or not entities:
            raise BuildingAnalysisInputError(
                f"{sid} requires source_sheet_reference and drawing_entity_ids"
            )
        segments.append({
            "segment_id": sid, "stack_id": stack, "column_mark": mark,
            "storey_index": item["storey_index"], "x_mm": float(item["x_mm"]),
            "y_mm": float(item["y_mm"]), "bottom_elevation_mm": bottom,
            "top_elevation_mm": top, "height_mm": top-bottom,
            "width_x_mm": _number(item.get("width_x_mm"), f"{sid}.width_x_mm"),
            "depth_y_mm": _number(item.get("depth_y_mm"), f"{sid}.depth_y_mm"),
            "concrete_unit_weight_kN_m3": _number(
                item.get("concrete_unit_weight_kN_m3"), f"{sid}.concrete_unit_weight_kN_m3"
            ),
            "design_parameters": dict(_obj(item.get("design_parameters"), f"{sid}.design_parameters")),
            "axial_design_basis": item.get("axial_design_basis"),
            "source_reference": source,
            "source_sheet_reference": str(item["source_sheet_reference"]),
            "drawing_entity_ids": [str(v) for v in entities],
        })
        segment_ids.add(sid)
        stack_ids.add(stack)

    by_stack: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for seg in segments:
        by_stack[seg["stack_id"]].append(seg)
    for stack, members in by_stack.items():
        members.sort(key=lambda x: x["storey_index"])
        indexes = [m["storey_index"] for m in members]
        if indexes != list(range(len(indexes))):
            raise BuildingAnalysisInputError(f"{stack} storey indexes must be continuous from zero")
        for lower, upper in zip(members, members[1:]):
            if abs(lower["top_elevation_mm"]-upper["bottom_elevation_mm"]) > 1.0:
                raise BuildingAnalysisInputError(f"{stack} has a vertical segment gap/overlap")
            if hypot(lower["x_mm"]-upper["x_mm"], lower["y_mm"]-upper["y_mm"]) > 1.0:
                raise BuildingAnalysisInputError(
                    f"{stack} shifts horizontally; transfer/offset columns require another analysis route"
                )

    raw_combos = raw.get("load_combinations")
    if not isinstance(raw_combos, list) or not raw_combos:
        raise BuildingAnalysisInputError("At least one explicit load combination is required")
    combos = {}
    for item in raw_combos:
        _obj(item, "load combination")
        cid = str(item.get("combination_id", "")).strip()
        if not cid or cid in combos or item.get("status") not in {
            "approved_project_basis", "illustrative_fixture_not_for_design"
        }:
            raise BuildingAnalysisInputError(f"Invalid or duplicate approved load combination {cid!r}")
        source = str(item.get("factor_source_reference", "")).strip()
        if not source:
            raise BuildingAnalysisInputError(f"{cid} requires factor_source_reference")
        if item.get("standard") != project["design_standard"] or item.get("edition") != project["design_edition"]:
            raise BuildingAnalysisInputError(f"{cid} code/edition differs from the project design basis")
        combos[cid] = {
            "combination_id": cid,
            "gamma_g": _number(item.get("gamma_g"), f"{cid}.gamma_g"),
            "gamma_q": _number(item.get("gamma_q"), f"{cid}.gamma_q", zero=True),
            "standard": item["standard"], "edition": item["edition"],
            "factor_source_reference": source,
            "status": item["status"],
        }

    contributions, panels_out = [], []
    raw_panels = raw.get("floor_panels", [])
    if not isinstance(raw_panels, list):
        raise BuildingAnalysisInputError("floor_panels must be a list")
    panel_ids = set()
    for panel in raw_panels:
        _obj(panel, "floor panel")
        eid = str(panel.get("element_id", "")).strip()
        level = panel.get("level_index")
        if not eid or eid in panel_ids or not isinstance(level, int) or level <= 0:
            raise BuildingAnalysisInputError("Floor panels need unique element_id and positive level_index")
        panel_ids.add(eid)
        area = _area_m2(panel.get("polygon_mm"), eid)
        g = _number(panel.get("permanent_load_kN_m2"), f"{eid}.Gk", zero=True)*area
        q = _number(panel.get("variable_load_kN_m2"), f"{eid}.Qk", zero=True)*area
        source = _source(panel, f"floor panel {eid}")
        if not panel.get("load_basis_reference"):
            raise BuildingAnalysisInputError(f"{eid} requires load_basis_reference")
        for share in _shares(panel.get("support_shares"), eid, stack_ids):
            if not any(s["stack_id"] == share["stack_id"] and s["storey_index"] < level for s in segments):
                raise BuildingAnalysisInputError(f"{eid} share targets unsupported column stack {share['stack_id']}")
            contributions.append({
                "element_id": eid, "element_kind": "floor_panel", "level_index": level,
                "g_kN": g, "q_kN": q, **share, "source_reference": source,
            })
        panels_out.append({
            "element_id": eid, "level_index": level, "area_m2": area,
            "permanent_load_kN": g, "variable_load_kN": q,
            "source_reference": source,
        })

    line_loads = raw.get("line_loads", [])
    if not isinstance(line_loads, list):
        raise BuildingAnalysisInputError("line_loads must be a list")
    for line in line_loads:
        _obj(line, "line load")
        eid, level = str(line.get("element_id", "")).strip(), line.get("level_index")
        start, end = line.get("start_mm"), line.get("end_mm")
        if not eid or not isinstance(level, int) or level <= 0:
            raise BuildingAnalysisInputError("Line loads require element_id and positive level_index")
        if not isinstance(start, list) or not isinstance(end, list) or len(start) != 2 or len(end) != 2:
            raise BuildingAnalysisInputError(f"{eid} requires start_mm and end_mm")
        length_m = hypot(float(end[0])-float(start[0]), float(end[1])-float(start[1]))/1000
        if length_m <= TOL:
            raise BuildingAnalysisInputError(f"{eid} has zero line length")
        g = _number(line.get("permanent_line_load_kN_m"), f"{eid}.Gk_line", zero=True)*length_m
        q = _number(line.get("variable_line_load_kN_m"), f"{eid}.Qk_line", zero=True)*length_m
        source = _source(line, f"line load {eid}")
        if not line.get("load_basis_reference"):
            raise BuildingAnalysisInputError(f"{eid} requires load_basis_reference")
        for share in _shares(line.get("support_shares"), eid, stack_ids):
            if not any(s["stack_id"] == share["stack_id"] and s["storey_index"] < level for s in segments):
                raise BuildingAnalysisInputError(f"{eid} share targets unsupported column stack {share['stack_id']}")
            contributions.append({
                "element_id": eid, "element_kind": line.get("element_kind", "beam_or_wall_line"),
                "level_index": level, "g_kN": g, "q_kN": q, **share,
                "source_reference": source,
            })

    raw_actions = raw.get("frame_actions")
    if not isinstance(raw_actions, list):
        raise BuildingAnalysisInputError(
            "frame_actions must be a list; zero moments must be explicit verified results, not assumed"
        )
    actions = {}
    for action in raw_actions:
        _obj(action, "frame action")
        sid, cid = str(action.get("segment_id", "")), str(action.get("combination_id", ""))
        key = (sid, cid)
        if key in actions or sid not in segment_ids or cid not in combos:
            raise BuildingAnalysisInputError(f"Duplicate or unknown frame action key {key}")
        source = _source(action, f"frame action {sid}/{cid}")
        model_id = str(action.get("analysis_model_id", "")).strip()
        if not model_id:
            raise BuildingAnalysisInputError(f"Frame action {sid}/{cid} requires analysis_model_id")
        frame_axial = action.get("axial_compression_kN")
        if frame_axial is not None:
            frame_axial = _number(
                frame_axial, f"{sid}/{cid}.axial_compression_kN", zero=True
            )
        actions[key] = {
            "axial_compression_kN": frame_axial,
            "end_moment_1_x_kNm": (
                float(action["end_moment_1_x_kNm"])
                if action.get("end_moment_1_x_kNm") is not None else None
            ),
            "end_moment_2_x_kNm": (
                float(action["end_moment_2_x_kNm"])
                if action.get("end_moment_2_x_kNm") is not None else None
            ),
            "end_moment_1_y_kNm": (
                float(action["end_moment_1_y_kNm"])
                if action.get("end_moment_1_y_kNm") is not None else None
            ),
            "end_moment_2_y_kNm": (
                float(action["end_moment_2_y_kNm"])
                if action.get("end_moment_2_y_kNm") is not None else None
            ),
            "moment_x_kNm": float(action["moment_x_kNm"]),
            "moment_y_kNm": float(action["moment_y_kNm"]),
            "shear_x_kN": float(action.get("shear_x_kN", 0.0)),
            "shear_y_kN": float(action.get("shear_y_kN", 0.0)),
            "source_reference": source, "analysis_model_id": model_id,
        }
    required = {(s["segment_id"], c) for s in segments for c in combos}
    missing = required - set(actions)
    if missing:
        preview = ", ".join(f"{a}/{b}" for a,b in sorted(missing)[:8])
        raise BuildingAnalysisInputError(f"Missing verified frame action records: {preview}")

    return {
        "project": project, "segments": segments, "by_stack": by_stack,
        "combinations": combos, "contributions": contributions,
        "panels": panels_out, "actions": actions,
    }


def analyse_building_structural_model(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Calculate gravity take-down and run the bounded column solver per member."""
    model = _validate(raw)
    project = model["project"]
    if project["design_standard"] != "BS 8110-1:1997" or project["design_edition"] != "1997":
        raise BuildingAnalysisInputError(
            "The connected column member solver currently implements only BS 8110-1:1997; "
            "do not run it under a different selected concrete design code"
        )
    results = []
    for seg in model["segments"]:
        stack = model["by_stack"][seg["stack_id"]]
        storey = seg["storey_index"]
        self_weight = sum(
            p["width_x_mm"]/1000 * p["depth_y_mm"]/1000 * p["height_mm"]/1000
            * p["concrete_unit_weight_kN_m3"]
            for p in stack if p["storey_index"] >= storey
        )
        g = sum(
            c["g_kN"]*c["g"] for c in model["contributions"]
            if c["stack_id"] == seg["stack_id"] and c["level_index"] > storey
        )
        q = sum(
            c["q_kN"]*c["q"] for c in model["contributions"]
            if c["stack_id"] == seg["stack_id"] and c["level_index"] > storey
        )
        combo_results = []
        for cid, combo in model["combinations"].items():
            action = model["actions"][(seg["segment_id"], cid)]
            nd_takedown = combo["gamma_g"]*(g+self_weight)+combo["gamma_q"]*q
            nd_frame = action["axial_compression_kN"]
            # A mapped frame-member action already includes the selected
            # combination. Never factor it again. The independent gravity
            # take-down remains available as a reconciliation quantity.
            nd = nd_frame if nd_frame is not None else nd_takedown
            nd_source = (
                "space_frame_member_end_action" if nd_frame is not None
                else "panel_and_line_load_take_down"
            )
            mx, my = action["moment_x_kNm"], action["moment_y_kNm"]
            classification = classify_column_action(mx, my)
            design_basis = (
                "analysis_moment_envelope" if classification !=
                "axial_action_no_applied_frame_moment_recorded"
                else seg["axial_design_basis"]
            )
            try:
                if not design_basis:
                    raise BuildingAnalysisInputError(
                        "No explicit axial_design_basis; the code route is not guessed"
                    )
                request_values = {
                    **seg["design_parameters"],
                    "column_mark": seg["column_mark"],
                    "width_x_mm": seg["width_x_mm"],
                    "depth_y_mm": seg["depth_y_mm"],
                    "clear_height_x_mm": seg["height_mm"],
                    "clear_height_y_mm": seg["height_mm"],
                    "design_axial_load_kN": nd,
                    "design_moment_x_kNm": abs(mx),
                    "design_moment_y_kNm": abs(my),
                    "analysis_combination_id": cid,
                    "analysis_action_source": action["source_reference"],
                    "design_basis": design_basis,
                }
                for end_moment_field in (
                    "end_moment_1_x_kNm", "end_moment_2_x_kNm",
                    "end_moment_1_y_kNm", "end_moment_2_y_kNm",
                ):
                    if action[end_moment_field] is not None:
                        request_values[end_moment_field] = action[end_moment_field]
                request = ColumnDesignRequest(**request_values)
                design = design_rectangular_rc_column(request).to_dict()
            except (TypeError, ValueError, BuildingAnalysisInputError) as exc:
                design = {
                    "column_mark": seg["column_mark"],
                    "status": "blocked_invalid_or_unsupported_design_inputs",
                    "unsupported_reasons": [str(exc)],
                    "issue_for_construction": False,
                }
            combo_results.append({
                "combination_id": cid,
                "characteristic_permanent_load_kN": g,
                "characteristic_variable_load_kN": q,
                "column_self_weight_including_above_segments_kN": self_weight,
                "design_axial_load_kN": nd,
                "design_axial_load_source": nd_source,
                "gravity_takedown_axial_load_kN": nd_takedown,
                "frame_axial_action_kN": nd_frame,
                "end_moment_1_x_kNm": action["end_moment_1_x_kNm"],
                "end_moment_2_x_kNm": action["end_moment_2_x_kNm"],
                "end_moment_1_y_kNm": action["end_moment_1_y_kNm"],
                "end_moment_2_y_kNm": action["end_moment_2_y_kNm"],
                "frame_vs_takedown_axial_difference_kN": (
                    nd_frame - nd_takedown if nd_frame is not None else None
                ),
                "design_moment_x_kNm": mx,
                "design_moment_y_kNm": my,
                "design_shear_x_kN": action["shear_x_kN"],
                "design_shear_y_kN": action["shear_y_kN"],
                "loading_classification": classification,
                "moment_source_reference": action["source_reference"],
                "analysis_model_id": action["analysis_model_id"],
                "design_result": design,
                "shear_design_status": "not_implemented_in_current_column_solver",
            })
        good = [
            x["design_result"] for x in combo_results
            if x["design_result"].get("status") == "preliminary_member_check_pass_engineering_review_required"
            and x["design_result"].get("utilisation_ratio") is not None
        ]
        blocked = [x for x in combo_results if
                   x["design_result"].get("status") != "preliminary_member_check_pass_engineering_review_required"]
        overall = (
            "incomplete_one_or_more_combinations_unsupported_or_blocked" if blocked
            else "preliminary_all_combinations_pass_engineering_review_required" if good
            else "no_supported_column_design_results"
        )
        governing = max(good, key=lambda x: x["utilisation_ratio"]) if good and not blocked else None
        results.append({
            "segment_id": seg["segment_id"], "column_mark": seg["column_mark"],
            "stack_id": seg["stack_id"], "storey_index": storey,
            "location_mm": [seg["x_mm"], seg["y_mm"], seg["bottom_elevation_mm"]],
            "section_mm": [seg["width_x_mm"], seg["depth_y_mm"]],
            "height_mm": seg["height_mm"],
            "characteristic_permanent_load_kN": g,
            "characteristic_variable_load_kN": q,
            "column_self_weight_including_above_segments_kN": self_weight,
            "combinations": combo_results, "overall_status": overall,
            "governing_supported_design_result": governing,
            "source_sheet_reference": seg["source_sheet_reference"],
            "drawing_entity_ids": seg["drawing_entity_ids"],
            "issue_for_construction": False,
        })

    bim = [{
        "element_id": s["segment_id"], "ifc_class": "IfcColumn",
        "name": s["column_mark"], "stack_id": s["stack_id"],
        "storey_index": s["storey_index"],
        "placement_mm": [s["x_mm"], s["y_mm"], s["bottom_elevation_mm"]],
        "section_mm": [s["width_x_mm"], s["depth_y_mm"]],
        "height_mm": s["height_mm"],
        "representation_status": "parametric_structural_element_record_not_native_ifc",
        "source_sheet_reference": s["source_sheet_reference"],
        "drawing_entity_ids": s["drawing_entity_ids"],
    } for s in model["segments"]]
    bim.extend({
        "element_id": p["element_id"], "ifc_class": "IfcSlab",
        "storey_index": p["level_index"], "area_m2": p["area_m2"],
        "permanent_load_kN": p["permanent_load_kN"],
        "variable_load_kN": p["variable_load_kN"],
        "representation_status": "surface_load_panel_record_not_native_ifc",
        "source_reference": p["source_reference"],
    } for p in model["panels"])
    return {
        "schema_id": "aster_building_analysis_result_v1",
        "project_id": project["project_id"],
        "status": "preliminary_building_gravity_load_takedown_and_individual_column_checks",
        "design_basis": {
            "country": project["country"],
            "local_approving_authority": project["local_approving_authority"],
            "standard": project["design_standard"],
            "edition": project["design_edition"],
            "reference": project["design_basis_reference"],
            "analysis_model_status": project["analysis_model_status"],
        },
        "column_segment_count": len(model["segments"]),
        "unique_column_stack_count": len(model["by_stack"]),
        "floor_panel_count": len(model["panels"]),
        "load_combination_count": len(model["combinations"]),
        "column_results": results,
        "bim_element_records": bim,
        "limitations": [
            "Column identities and positions come from a human-reviewed normalized model; raw architectural/DXF recognition is not implemented.",
            "Panel/line support shares are supplied from reviewed reaction analysis; slab and beam reactions are not solved here.",
            "Moments and shears come from verified frame analysis for every segment/combination; zero moments must be explicit records.",
            "Only the bounded BS 8110 column solver is invoked; other code routes are not implemented here.",
            "Biaxial interaction, unbraced sway, column shear and other unsupported checks remain blocked.",
            "BIM records are parametric element records, not native IFC or coordinated drawings.",
            "No issue-for-construction or safety certification is produced.",
        ],
        "issue_for_construction": False,
        "professional_review_required": True,
    }
