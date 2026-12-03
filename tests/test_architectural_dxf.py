
import json
from pathlib import Path

from aster_core.architectural_bim import build_architectural_bim
from aster_core.architectural_dxf import import_architectural_dxf_config


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "examples" / "dxf_architectural_import.json"


def test_layer_mapped_dxf_import_generates_wall_space_slab_and_facade_model():
    raw = import_architectural_dxf_config(CONFIG)
    model = build_architectural_bim(raw)
    assert model.project_id == "aster-dxf-one-storey-demo"
    assert model.status == "model_generated"
    assert len([x for x in model.elements if x.ifc_class == "IfcWall"]) == 4
    assert len([x for x in model.elements if x.ifc_class == "IfcSpace"]) == 1
    assert len([x for x in model.elements if x.ifc_class == "IfcSlab"]) == 1
    assert len(model.structural_candidates) == 21
    assert all(model.facades[x]["cross_check_status"] == "matched" for x in ("front", "rear", "left", "right"))
    assert len(raw["source_register"][0]["sha256"]) == 64


def test_dxf_import_keeps_unmapped_layers_as_warnings_not_guessed_elements(tmp_path):
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    dxf = (ROOT / "examples" / "minimal_architectural_plan.dxf").read_text(encoding="utf-8")
    dxf = dxf.replace("A-SPACE-LIVING", "A-UNMAPPED-SPACE")
    dxf_path = tmp_path / "unmapped.dxf"
    dxf_path.write_text(dxf, encoding="utf-8")
    config["building"]["storeys"][0]["dxf_path"] = str(dxf_path)
    config["building"]["storeys"][0]["space_layer_rules"] = []
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    raw = import_architectural_dxf_config(config_path)
    assert any("A-UNMAPPED-SPACE" in item for item in raw["import_warnings"])
    assert raw["building"]["storeys"][0]["spaces"] == []


def test_dxf_import_rejects_unitless_drawing_without_explicit_scale(tmp_path):
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    dxf = (ROOT / "examples" / "minimal_architectural_plan.dxf").read_text(encoding="utf-8")
    dxf = dxf.replace("70\n4\n0\nENDSEC", "70\n0\n0\nENDSEC", 1)
    dxf_path = tmp_path / "unitless.dxf"
    dxf_path.write_text(dxf, encoding="utf-8")
    config["building"]["storeys"][0]["dxf_path"] = str(dxf_path)
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    from aster_core.architectural_dxf import ArchitecturalDxfImportError
    import pytest
    with pytest.raises(ArchitecturalDxfImportError, match="unitless/unsupported"):
        import_architectural_dxf_config(config_path)
