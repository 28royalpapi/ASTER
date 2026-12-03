import json
import struct
from pathlib import Path

import pytest

from aster_core.architectural_bim import (
    ArchitecturalModelError,
    build_architectural_bim,
    export_glb,
    load_architectural_project,
)


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "architectural_two_storey_house.json"


def test_two_storey_architectural_package_generates_semantic_3d_bim():
    raw = load_architectural_project(SAMPLE)
    model = build_architectural_bim(raw)
    assert model.status == "model_generated"
    assert [x["storey_id"] for x in model.storeys] == ["GF", "FF"]
    assert len(model.elements) >= 20
    classes = {x.ifc_class for x in model.elements}
    assert {"IfcWall", "IfcDoor", "IfcWindow", "IfcSlab", "IfcSpace", "IfcRoof"}.issubset(classes)
    spaces = [x for x in model.elements if x.ifc_class == "IfcSpace"]
    assert len(spaces) == 8
    assert all(x.properties["floor_area_m2"] > 0 for x in spaces)
    assert all(x.properties["volume_m3"] > 0 for x in spaces)
    assert all(model.facades[x]["coverage"] == "evidence_linked" for x in ("front", "rear", "left", "right"))
    assert len(model.structural_candidates) == 42
    assert any("not been performed" in warning for warning in model.warnings)


def test_wall_openings_create_door_and_window_objects_and_cut_wall_mesh():
    raw = load_architectural_project(SAMPLE)
    model = build_architectural_bim(raw)
    front = next(x for x in model.elements if x.element_id == "GF:GF-W-FRONT")
    door = next(x for x in model.elements if x.element_id == "GF:GF-W-FRONT:GF-FRONT-D1")
    window = next(x for x in model.elements if x.element_id == "GF:GF-W-FRONT:GF-FRONT-W1")
    assert front.properties["openings"]
    assert front.triangles_mm
    assert door.ifc_class == "IfcDoor"
    assert window.ifc_class == "IfcWindow"


def test_repeat_floor_reuses_geometry_but_places_it_at_new_storey_elevation():
    raw = {
        "schema_version":"1.0.0", "project_id":"repeat", "project_name":"Repeat test", "units":"mm",
        "building":{"storey_confirmation":"multi_storey_confirmed","storeys":[
            {"storey_id":"GF","name":"Ground","elevation_mm":0,"height_mm":3000,
             "walls":[{"id":"W1","points_mm":[[0,0],[4000,0]],"thickness_mm":225,"height_mm":2800}],
             "slabs":[{"id":"S1","polygon_mm":[[0,0],[4000,0],[4000,4000],[0,4000]],"thickness_mm":150}]},
            {"storey_id":"FF","name":"First","elevation_mm":3000,"height_mm":3000,"repeated_from_storey_id":"GF"}
        ]},
        "views":[
            {"view_id":"GF-P","view_type":"floor_plan","storey_ids":["GF"],"scope":"single_storey","scope_evidence":[{"evidence_id":"g","kind":"level_marker"}]},
            {"view_id":"FF-P","view_type":"floor_plan","storey_ids":["FF"],"scope":"single_storey","scope_evidence":[{"evidence_id":"f","kind":"level_marker"}]}
        ]
    }
    model = build_architectural_bim(raw)
    lower = next(x for x in model.elements if x.element_id=="GF:W1")
    upper = next(x for x in model.elements if x.element_id=="FF:W1")
    assert min(p[2] for triangle in lower.triangles_mm for p in triangle) == 0
    assert min(p[2] for triangle in upper.triangles_mm for p in triangle) == 3000


def test_single_floor_without_user_confirmation_stays_pending():
    raw = {
        "schema_version":"1.0.0", "project_id":"one", "project_name":"One floor", "units":"mm",
        "building":{"storeys":[
            {"storey_id":"GF","name":"Ground","elevation_mm":0,"height_mm":3000,
             "walls":[{"id":"W","points_mm":[[0,0],[4000,0]],"thickness_mm":225,"height_mm":2800}]}
        ]},
        "views":[{"view_id":"P","view_type":"floor_plan","storey_ids":["GF"],"scope":"single_storey","scope_evidence":[{"evidence_id":"LVL","kind":"level_marker"}]}]
    }
    model = build_architectural_bim(raw)
    assert model.status == "storey_confirmation_required"
    assert any("whether the supplied plan is the whole building" in x for x in model.warnings)


def test_opening_outside_wall_is_rejected():
    raw = load_architectural_project(SAMPLE)
    raw["building"]["storeys"][0]["walls"][0]["openings"][0]["offset_mm"] = 9800
    with pytest.raises(ArchitecturalModelError, match="extends beyond host wall"):
        build_architectural_bim(raw)


def test_floor_plan_must_link_to_exactly_one_storey():
    raw = load_architectural_project(SAMPLE)
    raw["views"][0]["storey_ids"] = ["GF", "FF"]
    with pytest.raises(ArchitecturalModelError, match="requires exactly one storey"):
        build_architectural_bim(raw)


def test_glb_export_has_valid_magic_version_and_declared_length(tmp_path):
    model = build_architectural_bim(load_architectural_project(SAMPLE))
    output = export_glb(model, tmp_path / "building.glb")
    raw = output.read_bytes()
    magic, version, length = struct.unpack("<4sII", raw[:12])
    assert magic == b"glTF"
    assert version == 2
    assert length == len(raw)
    first_chunk_length, first_chunk_type = struct.unpack("<I4s", raw[12:20])
    assert first_chunk_type == b"JSON"
    gltf = json.loads(raw[20:20 + first_chunk_length].decode("utf-8"))
    assert len(gltf["nodes"]) == len(model.elements)
    assert len(gltf["materials"]) >= 8
    assert all("ifc_class" in node["extras"] for node in gltf["nodes"])


def test_all_four_elevations_are_checked_against_floor_plan_openings_and_levels():
    model = build_architectural_bim(load_architectural_project(SAMPLE))
    assert len(model.elevation_checks) == 4
    assert {item["facade"] for item in model.elevation_checks} == {"front", "rear", "left", "right"}
    assert all(item["status"] == "matched" for item in model.elevation_checks)
    assert all(model.facades[side]["cross_check_status"] == "matched" for side in ("front", "rear", "left", "right"))
    assert model.status == "model_generated"


def test_elevation_opening_conflict_blocks_view_verified_model_status():
    raw = load_architectural_project(SAMPLE)
    front = next(view for view in raw["views"] if view.get("orientation") == "front")
    front["opening_observations"][0]["width_mm"] += 100
    model = build_architectural_bim(raw)
    check = next(item for item in model.elevation_checks if item["facade"] == "front")
    assert check["status"] == "incomplete_or_mismatch"
    assert any("width_mm differs" in item for item in check["mismatches"])
    assert model.status == "model_generated_with_view_review_required"
