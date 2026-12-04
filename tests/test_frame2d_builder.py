import json
import pytest

from aster_core.frame2d import analyze_frame2d, analyze_frame2d_file, load_frame_model
from aster_core.frame2d_builder import (
    FrameBuilderError,
    build_frame2d_from_architectural_grid,
)


def _project():
    return {
        "schema_version":"1.0.0",
        "project_id":"HOUSE-01",
        "project_name":"Two storey frame test",
        "units":"mm",
        "building":{
            "storey_confirmation":"multi_storey_confirmed",
            "storeys":[
                {"storey_id":"GF","name":"Ground Floor","elevation_mm":0,"height_mm":3000},
                {"storey_id":"FF","name":"First Floor","elevation_mm":3000,"height_mm":3000},
            ],
        },
        "structural_grid":{
            "x_axes_mm":[0,4000,8000],
            "y_axes_mm":[0,5000],
            "storey_ids":["GF","FF"],
        },
    }


def _scheme():
    return {
        "schema_version":"1.0.0",
        "model_id":"HOUSE-01-FRAME-X-Y0",
        "frame_axis":"x",
        "grid_line_index":0,
        "base_support_definition":{
            "support_id":"HOUSE-01-BASES",
            "support_type":"fixed",
            "basis":{
                "basis_type":"drawing_detail",
                "verification_status":"verified",
                "verified_by":"synthetic-test-reviewer",
                "verified_at":"2026-12-04",
                "evidence":{
                    "document_id":"S-001","revision":"TEST-P1","sheet_id":"S-001",
                    "page_number":1,"region_id":"BASE-DETAIL-01"
                }
            }
        },
        "member_connection_definition":{
            "start_end_condition":"rigid_continuity",
            "end_end_condition":"rigid_continuity",
            "basis":{
                "basis_type":"approved_analysis_model",
                "verification_status":"verified",
                "verified_by":"synthetic-test-reviewer",
                "verified_at":"2026-12-04",
                "evidence":{
                    "model_id":"HOUSE-01-ANALYSIS-MODEL",
                    "revision":"TEST-P1",
                    "approval_reference":"TEST-ENGINEER-APPROVAL"
                }
            }
        },
        "column_section":{
            "section_id":"RC-COLUMN-300x300-ILLUSTRATIVE",
            "elastic_modulus_n_per_mm2":30000,
            "area_mm2":90000,
            "inertia_mm4":675000000,
            "property_status":"illustrative",
            "source_reference":"Synthetic test section; not a design selection",
        },
        "beam_section":{
            "section_id":"RC-BEAM-225x450-ILLUSTRATIVE",
            "elastic_modulus_n_per_mm2":30000,
            "area_mm2":101250,
            "inertia_mm4":1708593750,
            "property_status":"illustrative",
            "source_reference":"Synthetic test section; not a design selection",
        },
        "load_cases":[{"load_case_id":"G","name":"Illustrative gravity"}],
        "load_combinations":[{"combination_id":"C1","name":"1.0G","factors":{"G":1.0}}],
        "node_loads":[
            {"grid_index":1,"level_index":2,"load_case_id":"G","fy_n":-30000}
        ],
        "member_loads":[
            {"member_id":"B_L001_G000","load_case_id":"G","qy_n_per_mm":-5}
        ],
    }


def test_two_storey_architectural_grid_builds_a_valid_frame_and_analysis_runs():
    result=build_frame2d_from_architectural_grid(_project(),_scheme())
    assert result["status"]=="frame2d_analysis_model_generated"
    assert result["node_count"]==9
    assert result["member_count"]==10
    model=load_frame_model(result["frame_model"])
    report=analyze_frame2d(model)
    assert report["status"]=="analysis_complete"
    assert report["input_summary"]["node_count"]==9
    assert report["input_summary"]["member_count"]==10
    assert report["load_combinations"][0]["combination_id"]=="C1"
    assert report["load_cases"][0]["equilibrium_check"]["status"]=="pass"


def test_frame_builder_uses_the_selected_orthogonal_grid_line_and_axis():
    project=_project()
    scheme=_scheme()
    scheme["frame_axis"]="y"
    scheme["grid_line_index"]=1
    result=build_frame2d_from_architectural_grid(project,scheme)
    assert result["fixed_grid_line_coordinate_mm"]==4000
    assert result["frame_model"]["provenance"]["source_structural_grid_axis"]=="y"
    assert result["frame_model"]["provenance"]["source_span_grid_coordinates_mm"]==[0,5000]


def test_unconfirmed_storeys_cannot_be_used_to_generate_structural_frame():
    project=_project()
    project["building"]["storey_confirmation"]="unknown"
    with pytest.raises(FrameBuilderError,match="storey count must be confirmed"):
        build_frame2d_from_architectural_grid(project,_scheme())


def test_missing_grid_or_verified_base_support_is_not_silently_assumed():
    project=_project()
    project.pop("structural_grid")
    with pytest.raises(FrameBuilderError,match="no structural_grid"):
        build_frame2d_from_architectural_grid(project,_scheme())
    scheme=_scheme()
    scheme.pop("base_support_definition")
    with pytest.raises(FrameBuilderError,match="base_support_definition"):
        build_frame2d_from_architectural_grid(_project(),scheme)


def test_builder_rejects_unknown_member_load_and_out_of_range_node_load():
    scheme=_scheme()
    scheme["member_loads"]=[{"member_id":"NOT-A-MEMBER","load_case_id":"G","qy_n_per_mm":-5}]
    with pytest.raises(FrameBuilderError,match="unknown generated members"):
        build_frame2d_from_architectural_grid(_project(),scheme)
    scheme=_scheme()
    scheme["node_loads"]=[{"grid_index":9,"level_index":0,"load_case_id":"G","fx_n":10}]
    with pytest.raises(FrameBuilderError,match="outside the generated frame"):
        build_frame2d_from_architectural_grid(_project(),scheme)


def test_builder_rejects_assumed_or_missing_section_provenance():
    scheme=_scheme()
    scheme["column_section"]["source_reference"]=""
    with pytest.raises(FrameBuilderError,match="source_reference is required"):
        build_frame2d_from_architectural_grid(_project(),scheme)


def test_builder_rejects_duplicate_nodal_load_records():
    scheme=_scheme()
    scheme["node_loads"].append({"grid_index":1,"level_index":2,"load_case_id":"G","fx_n":100})
    with pytest.raises(FrameBuilderError,match="duplicate nodal load record"):
        build_frame2d_from_architectural_grid(_project(),scheme)



def test_builder_wrapper_can_be_passed_directly_to_frame2d_cli_engine(tmp_path):
    built=build_frame2d_from_architectural_grid(_project(),_scheme())
    source=tmp_path/"frame.json"
    output=tmp_path/"results.json"
    source.write_text(json.dumps(built),encoding="utf-8")
    report=analyze_frame2d_file(source,output)
    assert report["frame_builder_status"]=="frame2d_analysis_model_generated"
    assert report["input_summary"]["member_count"]==10
    assert output.is_file()


def test_builder_rejects_unverified_or_incomplete_base_support_evidence():
    scheme=_scheme()
    scheme["base_support_definition"]["basis"]["verification_status"]="pending"
    with pytest.raises(FrameBuilderError,match="not engineer-verified"):
        build_frame2d_from_architectural_grid(_project(),scheme)
    scheme=_scheme()
    del scheme["base_support_definition"]["basis"]["evidence"]["region_id"]
    with pytest.raises(FrameBuilderError,match="region_id"):
        build_frame2d_from_architectural_grid(_project(),scheme)


def test_builder_maps_a_verified_pinned_base_to_free_rotation():
    scheme=_scheme()
    scheme["base_support_definition"]["support_type"]="pinned"
    result=build_frame2d_from_architectural_grid(_project(),scheme)
    first=result["frame_model"]["nodes"][0]
    assert first["restraints"]=={"ux":True,"uy":True,"rz":False}
    assert result["frame_model"]["provenance"]["boundary_condition_resolution"]["rotation"]=="free_rotation"


def test_builder_rejects_missing_or_unsupported_member_end_idealisation():
    scheme=_scheme()
    scheme.pop("member_connection_definition")
    with pytest.raises(FrameBuilderError,match="member_connection_definition"):
        build_frame2d_from_architectural_grid(_project(),scheme)
    scheme=_scheme()
    scheme["member_connection_definition"]["start_end_condition"]="pinned_release"
    with pytest.raises(FrameBuilderError,match="not supported"):
        build_frame2d_from_architectural_grid(_project(),scheme)


def test_builder_rejects_unverified_member_connection_model():
    scheme=_scheme()
    scheme["member_connection_definition"]["basis"]["verification_status"]="pending"
    with pytest.raises(FrameBuilderError,match="not engineer-verified"):
        build_frame2d_from_architectural_grid(_project(),scheme)
