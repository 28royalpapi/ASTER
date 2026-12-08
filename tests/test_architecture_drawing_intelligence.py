import json
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")

from aster_core.architecture_drawing_intelligence import (
    ArchitectureDrawingError,
    inspect_architecture_dxf,
    inspect_architecture_project,
)


ROOT = Path(__file__).resolve().parents[1]
TEACHING_SET = ROOT / "data/curriculum/aster_architectural_floorplan_teaching_set_v1.json"


def _manifest():
    return json.loads(TEACHING_SET.read_text(encoding="utf-8"))


def _sheet_paths():
    manifest = _manifest()
    return [(TEACHING_SET.parent / path).resolve() for path in manifest["sheet_paths"]]


def test_ground_floor_dxf_recovers_floor_title_grid_and_architectural_layers():
    path = _sheet_paths()[0]
    report = inspect_architecture_dxf(path, project_group="4bed-duplex-house-12x13m")

    assert report["text_record_count"] > 0, report["text_samples"]
    assert report["view_count"] >= 1
    ground = next(view for view in report["views"] if view["view_type"] == "floor_plan")
    assert ground["storey"] == "ground"
    assert ground["grid"]["status"].startswith("candidate_grid")
    assert [axis["label"] for axis in ground["grid"]["letter_axes"]] == ["A", "B", "C", "D", "E", "F"]
    assert [axis["label"] for axis in ground["grid"]["number_axes"]] == ["1", "2", "3", "4", "5"]
    assert ground["candidate_geometry"]["architectural_wall_entities"] > 0
    assert ground["candidate_geometry"]["wall_hatch_entities"] > 0
    assert ground["candidate_geometry"]["door_layer_entities"] > 0
    assert ground["candidate_geometry"]["glazing_layer_entities"] > 0
    assert ground["candidate_geometry"]["explicit_structural_column_entities"] == 0
    assert ground["interpretation_status"]["columns"] == "no_explicit_structural_column_layer_found"
    assert report["structural_readiness"]["design_ready"] is False


def test_first_floor_is_not_mistaken_for_a_second_image_of_the_ground_floor():
    path = _sheet_paths()[1]
    report = inspect_architecture_dxf(path, project_group="4bed-duplex-house-12x13m")
    floors = [view for view in report["views"] if view["view_type"] == "floor_plan"]

    assert len(floors) == 1
    assert floors[0]["storey"] == "first"
    labels = {item["text"].upper() for item in floors[0]["room_or_space_labels"]}
    assert "MASTER BEDROOM" in labels
    assert "FAMILY LOUNGE" in labels


def test_roof_elevation_and_section_views_are_classified_independently():
    roof = inspect_architecture_dxf(_sheet_paths()[2], project_group="4bed-duplex-house-12x13m")
    elevation = inspect_architecture_dxf(_sheet_paths()[3], project_group="4bed-duplex-house-12x13m")
    section = inspect_architecture_dxf(_sheet_paths()[4], project_group="4bed-duplex-house-12x13m")

    assert any(view["view_type"] == "roof_plan" for view in roof["views"])
    assert any(marker["name"] == "ridge" and marker["elevation_m"] == pytest.approx(10.411)
               for marker in elevation["elevation_markers"])
    assert any(marker["name"] == "ridge" and marker["elevation_m"] == pytest.approx(9.833)
               for marker in section["elevation_markers"])


def test_project_report_flags_conflicting_ridge_elevations_instead_of_choosing_one():
    report = inspect_architecture_project(
        _sheet_paths(),
        project_group="4bed-duplex-house-12x13m",
    )

    assert report["above_ground_floor_levels_detected"] == ["ground", "first"]
    assert report["above_ground_storey_count_candidate"] == 2
    ridge = next(item for item in report["elevation_conflicts"] if item["marker"] == "ridge")
    assert ridge["values_m"] == pytest.approx([9.833, 10.411])
    assert ridge["difference_m"] == pytest.approx(0.578)
    assert report["structural_readiness"]["status"].startswith(
        "architectural_interpretation_only"
    )


def test_manifest_keeps_five_sheets_in_one_cc0_project_group_and_does_not_accept_them_as_gold_labels():
    manifest = _manifest()

    assert len(manifest["sheet_paths"]) == 5
    assert len(manifest["sheets"]) == 5
    assert manifest["project_group"] == "4bed-duplex-house-12x13m"
    assert manifest["rights"]["status"] == "CC0 1.0 Universal"
    assert manifest["acceptance_policy"]["accepted_training_examples"] == 0
    assert manifest["engineering_use"]["construction_approval"] is False
    assert manifest["engineering_use"]["fine_tuned_model_weights_updated"] is False


def test_side_by_side_ground_and_first_floor_plans_are_split_by_geometry_and_titles(tmp_path):
    path = tmp_path / "side-by-side-plans.dxf"
    doc = ezdxf.new("R2013")
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()

    # Two distinct floor plan extents, deliberately placed side by side.
    for x0, title, storey in (
        (0, "GROUND FLOOR PLAN", "ground"),
        (20000, "FIRST FLOOR PLAN", "first"),
    ):
        x1 = x0 + 10000
        y0, y1 = 0, 8000
        msp.add_lwpolyline(
            [(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
            close=True,
            dxfattribs={"layer": "A-WALL"},
        )
        msp.add_text(
            title,
            dxfattribs={"layer": "A-TEXT", "height": 250},
        ).set_placement((x0 + 5000, -1000))
        for index, letter in enumerate(("A", "B", "C")):
            msp.add_text(
                letter,
                dxfattribs={"layer": "A-TEXT", "height": 200},
            ).set_placement((x0 + index * 5000, y1 + 300))
        for index, number in enumerate(("1", "2", "3")):
            msp.add_text(
                number,
                dxfattribs={"layer": "A-TEXT", "height": 200},
            ).set_placement((x0 - 500, y0 + index * 4000))
        assert storey in {"ground", "first"}

    doc.saveas(path)
    report = inspect_architecture_dxf(path, project_group="side-by-side-test")

    floors = sorted(
        [view for view in report["views"] if view["view_type"] == "floor_plan"],
        key=lambda item: item["view_bounds_mm"][0],
    )
    assert len(floors) == 2, {"text_record_count": report["text_record_count"], "text_samples": report["text_samples"], "schedule_text_evidence": report["schedule_text_evidence"], "view_titles": report["views"]}
    assert [item["storey"] for item in floors] == ["ground", "first"]
    assert floors[0]["view_bounds_mm"][2] < floors[1]["view_bounds_mm"][0]


def test_non_dxf_input_is_rejected_instead_of_treated_as_vector_cad(tmp_path):
    path = tmp_path / "plan.pdf"
    path.write_bytes(b"%PDF-FAKE")
    with pytest.raises(ArchitectureDrawingError, match="accepts DXF only"):
        inspect_architecture_dxf(path)


STRUCTURAL_TEACHING_SET = ROOT / "data/curriculum/aster_rc_house_structural_teaching_set_v1.json"


def _structural_manifest():
    return json.loads(STRUCTURAL_TEACHING_SET.read_text(encoding="utf-8"))


def _structural_sheet_paths():
    manifest = _structural_manifest()
    return [(STRUCTURAL_TEACHING_SET.parent / path).resolve() for path in manifest["sheet_paths"]]


def test_structural_column_layout_recovers_grid_marks_and_column_schedule():
    report = inspect_architecture_dxf(
        _structural_sheet_paths()[1],
        project_group="rc-house-storey-count-unknown",
    )

    assert any(view["view_type"] == "column_layout" for view in report["views"])
    view = next(view for view in report["views"] if view["view_type"] == "column_layout")
    assert view["grid"]["letter_axis_dimension"] == "y"
    assert view["grid"]["number_axis_dimension"] == "x"
    assert [x["label"] for x in view["grid"]["letter_axes"]] == ["A", "B", "C", "D"]
    assert [x["label"] for x in view["grid"]["number_axes"]] == ["1", "2", "3"]
    marks = [x["mark"] for x in view["member_mark_candidates"] if x["candidate_type"] == "column_mark_candidate"]
    assert marks.count("C1") == 4
    assert marks.count("C2") == 8
    assert report["schedule_tables"], {"schedule_tables": report["schedule_tables"], "text_samples": report["text_samples"], "schedule_text_evidence": report["schedule_text_evidence"]}
    column_schedule = next(item for item in report["schedule_tables"] if item["schedule_kind"] == "column")
    schedule = {row["mark_or_layer"]: {cell["column"].upper(): cell["value"] for cell in row["cells"]}
                for row in column_schedule["rows"]}
    assert schedule["C1"]["SIZE"] == "300 x 300"
    assert schedule["C1"]["MAIN BARS"] == "4 T16"
    assert schedule["C2"]["MAIN BARS"] == "8 T16"
    assert schedule["C2"]["LINKS"] == "T8 @ 150"
    assert column_schedule["status"].endswith("requires_engineer_verification")


def test_structural_beam_layout_reads_beam_schedule_without_assuming_identical_sections():
    report = inspect_architecture_dxf(
        _structural_sheet_paths()[2],
        project_group="rc-house-storey-count-unknown",
    )

    assert any(view["view_type"] == "beam_layout" and view["storey"] == "first"
               for view in report["views"])
    assert report["schedule_tables"], {"schedule_tables": report["schedule_tables"], "text_samples": report["text_samples"], "schedule_text_evidence": report["schedule_text_evidence"]}
    schedule = next(item for item in report["schedule_tables"] if item["schedule_kind"] == "beam")
    rows = {row["mark_or_layer"]: {cell["column"].upper(): cell["value"] for cell in row["cells"]}
            for row in schedule["rows"]}
    assert rows["B1"]["SIZE"] == "250 x 500"
    assert rows["B1"]["TOP"] == "3 T16"
    assert rows["B2"]["SIZE"] == "250 x 450"
    assert rows["B2"]["BOTTOM"] == "3 T16"
    assert rows["TB1"]["STIRRUPS"] == "T8 @ 200"


def test_structural_slab_and_roof_slab_sheets_keep_thickness_and_reinforcement_annotations():
    slab = inspect_architecture_dxf(
        _structural_sheet_paths()[3],
        project_group="rc-house-storey-count-unknown",
    )
    roof = inspect_architecture_dxf(
        _structural_sheet_paths()[4],
        project_group="rc-house-storey-count-unknown",
    )
    slab_text = " ".join(item["text"] for item in slab["text_samples"]).upper()
    roof_text = " ".join(item["text"] for item in roof["text_samples"]).upper()

    assert any(view["view_type"] == "slab_reinforcement_plan" and view["storey"] == "first"
               for view in slab["views"])
    assert any(view["view_type"] == "roof_slab_plan" for view in roof["views"])
    assert "SLAB 150" in slab_text
    assert "T10 @ 200" in slab_text
    assert "T12 @ 150" in slab_text
    assert "ROOF SLAB 125" in roof_text
    assert "FALLS 1:80" in roof_text


def test_structural_foundation_and_typical_details_sheets_are_classified():
    foundation = inspect_architecture_dxf(
        _structural_sheet_paths()[0],
        project_group="rc-house-storey-count-unknown",
    )
    details = inspect_architecture_dxf(
        _structural_sheet_paths()[5],
        project_group="rc-house-storey-count-unknown",
    )
    assert foundation["schedule_tables"], {"schedule_tables": foundation["schedule_tables"], "text_samples": foundation["text_samples"], "schedule_text_evidence": foundation["schedule_text_evidence"]}
    footing_schedule = next(item for item in foundation["schedule_tables"]
                            if item["schedule_kind"] == "footing")
    footing_rows = {row["mark_or_layer"]: {cell["column"].upper(): cell["value"] for cell in row["cells"]}
                    for row in footing_schedule["rows"]}

    assert any(view["view_type"] == "foundation_plan" for view in foundation["views"])
    assert footing_rows["F1"]["SIZE (MM)"] == "1200 x 1200"
    assert footing_rows["F3"]["BOTTOM BARS"] == "T16 @ 200 e.w."
    assert any(view["view_type"] == "structural_details" for view in details["views"])
    all_details = " ".join(item["text"] for item in details["text_samples"]).upper()
    assert "COLUMN C2 300 X 300" in all_details
    assert "8 T16" in all_details
    assert "PAD FOOTING F2" in all_details


def test_structural_teaching_manifest_is_separate_cc0_non_construction_candidate():
    manifest = _structural_manifest()
    assert len(manifest["sheet_paths"]) == 6
    assert manifest["project_group"] == "rc-house-storey-count-unknown"
    assert manifest["rights"]["status"] == "CC0 1.0 Universal"
    assert manifest["engineering_use"]["construction_approval"] is False
    assert manifest["acceptance_policy"]["accepted_training_examples"] == 0
    assert manifest["fine_tuned_model_weights_updated"] if "fine_tuned_model_weights_updated" in manifest else True


def test_structural_project_report_groups_six_sheets_as_structural_not_architectural_only():
    report = inspect_architecture_project(
        _structural_sheet_paths(),
        project_group="rc-house-storey-count-unknown",
    )

    assert report["source_sheet_count"] == 6
    assert report["source_discipline_candidate"] == "structural_drawing_set"
    assert report["schedule_table_count"] >= 3
    assert {"column_layout", "beam_layout", "foundation_plan",
            "slab_reinforcement_plan", "roof_slab_plan", "structural_details"}.issubset(
        set(report["observed_view_types"])
    )
    assert report["structural_readiness"]["normalized_structural_model_created"] is False
    assert report["structural_readiness"]["status"].startswith(
        "structural_drawing_evidence_indexed_not_design_ready"
    )


def test_private_training_registry_retains_licence_boundary_without_raw_assets():
    registry_path = ROOT / "data/curriculum/aster_private_structural_training_sources_v1.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))

    assert len(registry["datasets"]) == 4
    assert registry["license_summary"]["internal_commercial_ai_training_permitted"] is True
    assert registry["license_summary"]["raw_png_pdf_redistribution_or_public_upload_prohibited"] is True
    assert registry["raw_assets_copied_to_github"] is False
    assert registry["acceptance_status"]["raw_drawing_files_ingested_into_aster"] == 0
    assert registry["acceptance_status"]["accepted_training_examples"] == 0
    assert registry["acceptance_status"]["model_weights_updated"] is False
    assert "wall" in registry["datasets"][2]["metadata_discrepancy"]["index_csv_descriptions"].lower()


def test_drawing_object_ontology_separates_architectural_and_structural_roles():
    ontology_path = ROOT / "data/curriculum/aster_drawing_object_ontology_v1.json"
    ontology = json.loads(ontology_path.read_text(encoding="utf-8"))
    classes = {item["id"]: item for item in ontology["classes"]}

    assert len(classes) == 16
    assert classes["architectural_wall"]["discipline"] == "architectural"
    assert classes["structural_wall_or_core"]["discipline"] == "structural"
    assert classes["architectural_floor_extent"]["prohibited_inference"].startswith(
        "Do not infer slab thickness"
    )
    assert "porch posts" in classes["structural_column"]["prohibited_inference"]
    assert classes["support_boundary_condition"]["structural_role_confirmation_required"] is True
    assert ontology["annotation_record_schema"]["acceptance_rule"].startswith(
        "Accept training labels only after licence verification"
    )
