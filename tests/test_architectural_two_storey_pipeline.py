import json
from pathlib import Path

from aster_core.architectural_bim import build_architectural_bim, export_glb
from aster_core.architectural_elevations import generate_four_facade_elevations
from aster_core.architectural_facade_orientation import resolve_architectural_facades


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "architectural_two_storey_house_facade_demo.json"


def test_two_storey_architectural_package_resolves_facades_builds_bim_and_checks_elevations(tmp_path):
    source = json.loads(SAMPLE.read_text(encoding="utf-8"))
    resolved = resolve_architectural_facades(source)
    assert resolved["status"] == "facades_resolved_from_reviewed_front"
    assert resolved["facade_summary"] == {"front": 2, "rear": 2, "left": 2, "right": 2}

    model = build_architectural_bim(resolved["project"])
    assert model.status == "model_generated"
    assert len(model.storeys) == 2
    assert all(item["status"] == "matched" for item in model.elevation_checks)
    classes = {item.ifc_class for item in model.elements}
    assert {"IfcWall", "IfcDoor", "IfcWindow", "IfcSlab", "IfcSpace"}.issubset(classes)

    elevations = generate_four_facade_elevations(resolved["project"])
    assert set(elevations["facades"]) == {"front", "rear", "left", "right"}
    assert all(item["status"] == "elevation_generated" for item in elevations["facades"].values())
    assert elevations["facades"]["front"]["opening_count"] == 4

    glb = export_glb(model, tmp_path / "two-storey-house.glb")
    raw_glb = glb.read_bytes()
    assert raw_glb[:4] == b"glTF"
    assert len(raw_glb) > 1000
