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
    assert len(floors) == 2, {"text_record_count": report["text_record_count"], "text_samples": report["text_samples"], "view_titles": report["views"]}
    assert [item["storey"] for item in floors] == ["ground", "first"]
    assert floors[0]["view_bounds_mm"][2] < floors[1]["view_bounds_mm"][0]


def test_non_dxf_input_is_rejected_instead_of_treated_as_vector_cad(tmp_path):
    path = tmp_path / "plan.pdf"
    path.write_bytes(b"%PDF-FAKE")
    with pytest.raises(ArchitectureDrawingError, match="accepts DXF only"):
        inspect_architecture_dxf(path)
