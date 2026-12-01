import json
from pathlib import Path

from aster_core.quantity_takeoff import build_quantity_takeoff


def test_material_takeoff_demo_covers_conventional_and_printed_materials():
    root = Path(__file__).resolve().parents[1]
    example = json.loads((root / "examples" / "material_takeoff_demo.json").read_text(encoding="utf-8"))
    report = build_quantity_takeoff(example["quantity_takeoff"])
    assert report.status == "available"
    assert report.prices_included is False
    material_ids = {item.material_id for item in report.materials}
    assert "cement:50kg" in material_ids
    assert "reinforcement:Y16" in material_ids
    assert "reinforcement:R8" in material_ids
    assert "printed:binder-blend" in material_ids
    assert "printed:graded-fine-aggregate" in material_ids
    assert "printed:mixing-water" in material_ids
    assert "printed:admixture-system" in material_ids
