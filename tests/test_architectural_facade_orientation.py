import pytest

from aster_core.architectural_bim import build_architectural_bim
from aster_core.architectural_elevations import generate_four_facade_elevations
from aster_core.architectural_facade_orientation import (
    FacadeOrientationError,
    resolve_architectural_facades,
)


def _project():
    return {
        "schema_version": "1.0.0",
        "project_id": "HOUSE-01",
        "project_name": "Entrance-oriented house",
        "units": "mm",
        "front_reference": {
            "primary_entrance": {
                "storey_id": "GF",
                "wall_id": "W-FRONT",
                "opening_id": "D-MAIN",
                "review_state": "user_confirmed",
            }
        },
        "building": {
            "footprint_polygon_mm": [[0, 0], [10000, 0], [10000, 8000], [0, 8000]],
            "storey_confirmation": "single_storey_confirmed",
            "storeys": [{
                "storey_id": "GF",
                "name": "Ground floor",
                "elevation_mm": 0,
                "height_mm": 3000,
                "walls": [
                    {"id": "W-FRONT", "points_mm": [[0, 0], [10000, 0]], "exterior": True,
                     "thickness_mm": 225, "height_mm": 2800,
                     "openings": [{"id": "D-MAIN", "kind": "door", "offset_mm": 1000, "width_mm": 1000, "height_mm": 2100}]},
                    {"id": "W-REAR", "points_mm": [[10000, 8000], [0, 8000]], "exterior": True, "thickness_mm": 225, "height_mm": 2800, "openings": []},
                    {"id": "W-LEFT", "points_mm": [[0, 8000], [0, 0]], "exterior": True, "thickness_mm": 225, "height_mm": 2800, "openings": []},
                    {"id": "W-RIGHT", "points_mm": [[10000, 0], [10000, 8000]], "exterior": True, "thickness_mm": 225, "height_mm": 2800, "openings": []},
                    {"id": "W-INTERNAL", "points_mm": [[2000, 1000], [2000, 3000]], "exterior": False, "thickness_mm": 150, "height_mm": 2800},
                ],
            }]
        },
    }


def test_primary_entrance_resolves_four_facades_from_plan_geometry():
    result = resolve_architectural_facades(_project())
    assert result["status"] == "facades_resolved_from_reviewed_front"
    mapping = {item["wall_id"]: item["facade"] for item in result["assignments"]}
    assert mapping == {
        "W-FRONT": "front",
        "W-REAR": "rear",
        "W-LEFT": "left",
        "W-RIGHT": "right",
    }
    assert result["facade_summary"] == {"front": 1, "rear": 1, "left": 1, "right": 1}
    assert "facade" not in _project()["building"]["storeys"][0]["walls"][0]


def test_front_orientation_missing_asks_user_instead_of_guessing():
    project = _project()
    project.pop("front_reference")
    result = resolve_architectural_facades(project)
    assert result["status"] == "front_orientation_confirmation_required"
    assert "Which exterior door" in result["question"]


def test_random_door_is_not_assumed_to_be_the_primary_entrance():
    project = _project()
    project["front_reference"]["primary_entrance"]["review_state"] = "extracted_unverified"
    with pytest.raises(FacadeOrientationError, match="user_confirmed or source_verified"):
        resolve_architectural_facades(project)


def test_primary_entrance_must_reference_a_door_on_an_exterior_wall():
    project = _project()
    project["front_reference"]["primary_entrance"]["opening_id"] = "NOT-THERE"
    with pytest.raises(FacadeOrientationError, match="must reference a door"):
        resolve_architectural_facades(project)


def test_facade_assignment_is_reused_for_upper_storeys():
    project = _project()
    upper = {
        "storey_id": "FF",
        "name": "First floor",
        "elevation_mm": 3000,
        "height_mm": 3000,
        "walls": [
            {"id": "W-FRONT-FF", "points_mm": [[0, 0], [10000, 0]], "exterior": True, "openings": []},
            {"id": "W-REAR-FF", "points_mm": [[10000, 8000], [0, 8000]], "exterior": True, "openings": []},
            {"id": "W-LEFT-FF", "points_mm": [[0, 8000], [0, 0]], "exterior": True, "openings": []},
            {"id": "W-RIGHT-FF", "points_mm": [[10000, 0], [10000, 8000]], "exterior": True, "openings": []},
        ],
    }
    project["building"]["storeys"].append(upper)
    result = resolve_architectural_facades(project)
    assert result["facade_summary"] == {"front": 2, "rear": 2, "left": 2, "right": 2}


def test_existing_conflicting_facade_label_is_not_silently_overwritten():
    project = _project()
    project["building"]["storeys"][0]["walls"][0]["facade"] = "rear"
    result = resolve_architectural_facades(project)
    assert result["status"] == "facade_assignment_conflicts"
    assert result["conflicts"]


def test_explicit_user_confirmed_front_vector_supports_walls_with_normals():
    project = _project()
    project.pop("front_reference")
    project["front_reference"] = {
        "outward_vector": [0, -1],
        "review_state": "user_confirmed",
    }
    project["building"].pop("footprint_polygon_mm")
    for wall, normal in zip(
        project["building"]["storeys"][0]["walls"][:4],
        ([0, -1], [0, 1], [-1, 0], [1, 0]),
    ):
        wall["outward_normal"] = normal
    result = resolve_architectural_facades(project)
    assert result["status"] == "facades_resolved_from_reviewed_front"


def test_diagonal_or_irregular_facade_is_reported_not_forced_into_a_side():
    project = _project()
    project["building"]["storeys"][0]["walls"][0]["points_mm"] = [[0, 0], [10000, 8000]]
    project["front_reference"] = {"outward_vector": [0, -1], "review_state": "user_confirmed"}
    project["building"]["storeys"][0]["walls"][0]["outward_normal"] = [0.6, -0.8]
    result = resolve_architectural_facades(project, minimum_alignment=0.90)
    assert result["status"] == "facade_assignment_partial"
    assert "GF:W-FRONT" in result["unclassified_wall_ids"]


def test_overwrite_existing_requires_explicit_flag():
    project = _project()
    project["building"]["storeys"][0]["walls"][0]["facade"] = "rear"
    result = resolve_architectural_facades(project, overwrite_existing=True)
    assert result["status"] == "facades_resolved_from_reviewed_front"
    assert result["project"]["building"]["storeys"][0]["walls"][0]["facade"] == "front"


def test_reviewed_plan_orientation_flows_into_bim_and_four_elevation_generation():
    project = _project()
    project["views"] = [{
        "view_id": "A-101",
        "view_type": "floor_plan",
        "title": "Ground floor plan",
        "storey_ids": ["GF"],
        "scope": "single_storey",
        "scope_evidence": [{"evidence_id": "A-101-level-0", "kind": "level_marker"}],
        "review_state": "user_confirmed",
        "source_reference": "A-101 REV A",
    }]
    resolved = resolve_architectural_facades(project)
    assert resolved["status"] == "facades_resolved_from_reviewed_front"

    model = build_architectural_bim(resolved["project"])
    assert model.status == "model_generated_with_view_review_required"
    assert len(model.elements) >= 4
    assert {wall.properties["facade"] for wall in model.elements if wall.ifc_class == "IfcWall" and wall.properties["exterior"] is True} == {
        "front", "rear", "left", "right"
    }

    elevations = generate_four_facade_elevations(resolved["project"])
    assert set(elevations["facades"]) == {"front", "rear", "left", "right"}
    assert all(item["status"] == "elevation_generated" for item in elevations["facades"].values())
    assert elevations["facades"]["front"]["opening_count"] == 1
