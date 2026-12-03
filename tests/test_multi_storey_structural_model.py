from __future__ import annotations

import pytest

from aster_core.multi_storey_structural_model import (
    MultiStoreyStructuralError,
    build_multi_storey_structural_model,
)


def _tower(storey_count: int = 40, *, floor_system: str = "beam_slab"):
    storeys = [
        {
            "storey_id": f"L{index + 1:02d}",
            "elevation_mm": index * 3200,
            "height_mm": 3200,
        }
        for index in range(storey_count)
    ]
    project = {
        "schema_version": "1.0.0",
        "units": "mm",
        "project_id": f"tower-{storey_count}",
        "building": {
            "storey_confirmation": "multi_storey_confirmed",
            "storeys": storeys,
        },
        "structural_grid": {
            "x_axes_mm": [0, 8000, 16000],
            "y_axes_mm": [0, 8000, 16000],
        },
    }
    columns = []
    beams = []
    slabs = []
    for storey in storeys:
        sid = storey["storey_id"]
        columns.append({
            "storey_id": sid,
            "default_section": {
                "section_id": "C600" if sid in {"L01", "L02"} else "C450",
                "shape": "square",
                "width_mm": 600 if sid in {"L01", "L02"} else 450,
                "concrete_density_kn_m3": 25,
                "property_status": "illustrative",
                "source_reference": "synthetic tower example: section schedule",
            },
            "overrides": [],
        })
        beams.append({
            "storey_id": sid,
            "section": {
                "section_id": "B300x600",
                "shape": "rectangular",
                "width_mm": 300,
                "depth_mm": 600,
                "concrete_density_kn_m3": 25,
                "property_status": "illustrative",
                "source_reference": "synthetic tower example: beam schedule",
            },
        })
        slabs.append({
            "storey_id": sid,
            "thickness_mm": 180,
            "concrete_density_kn_m3": 25,
            "finishes_kn_m2": 1.5,
            "ceiling_services_kn_m2": 0.5,
            "partitions_kn_m2": 1.0,
            "other_permanent_kn_m2": 0.5,
            "imposed_kn_m2": 3.0,
            "property_status": "illustrative",
            "source_reference": "synthetic tower example: floor load schedule",
        })
    spec = {
        "schema_version": "1.0.0",
        "floor_system": floor_system,
        "column_sections_by_storey": columns,
        "beam_sections_by_storey": beams if floor_system == "beam_slab" else [],
        "slab_loads_by_storey": slabs,
    }
    return project, spec


def test_builds_forty_storey_tower_and_balances_characteristic_gravity_ledger():
    project, spec = _tower(40)
    model = build_multi_storey_structural_model(project, spec)

    assert model["storey_count"] == 40
    assert model["element_counts"] == {
        "column_segments": 360,
        "beam_spans": 480,
        "slab_panels": 160,
        "total_structural_elements": 1000,
    }
    assert model["calculation_book"]["global_equilibrium_check"]["status"] == "passed"
    assert abs(model["calculation_book"]["global_equilibrium_check"]["Gk_residual_kn"]) < 1e-6
    assert abs(model["calculation_book"]["global_equilibrium_check"]["Qk_residual_kn"]) < 1e-6

    base = [
        item for item in model["column_gravity_load_takedown"]
        if item["storey_id"] == "L01"
    ]
    roof = [
        item for item in model["column_gravity_load_takedown"]
        if item["storey_id"] == "L40"
    ]
    assert len(base) == 9
    assert len(roof) == 9
    assert max(item["cumulative_Gk_plus_Qk_at_bottom_kn"] for item in base) > max(
        item["cumulative_Gk_plus_Qk_at_bottom_kn"] for item in roof
    )
    assert all(item["reinforcement_design_status"] == "not_calculated" for item in model["slabs"])
    assert all(item["resistance_check_status"] == "not_calculated" for item in model["columns"])


def test_supports_circular_column_override_and_section_changes_by_storey():
    project, spec = _tower(3)
    spec["column_sections_by_storey"][2]["overrides"] = [{
        "x_grid_index": 1,
        "y_grid_index": 1,
        "section": {
            "section_id": "CIRC450",
            "shape": "circular",
            "diameter_mm": 450,
            "concrete_density_kn_m3": 25,
            "property_status": "verified",
            "source_reference": "reviewed column schedule C7",
        },
    }]
    model = build_multi_storey_structural_model(project, spec)
    member = next(item for item in model["columns"] if item["member_id"] == "COL-L03-X01-Y01")
    assert member["section"]["shape"] == "circular"
    assert member["section"]["section_id"] == "CIRC450"
    assert member["section"]["area_mm2"] == pytest.approx(3.141592653589793 * 450**2 / 4)


def test_flat_slab_system_does_not_fabricate_beams():
    project, spec = _tower(2, floor_system="flat_slab")
    model = build_multi_storey_structural_model(project, spec)
    assert model["element_counts"]["beam_spans"] == 0
    assert model["element_counts"]["column_segments"] == 18
    assert all(item["reinforcement_design_status"] == "not_calculated" for item in model["slabs"])


def test_rejects_unresolved_vertical_discontinuity():
    project, spec = _tower(3)
    project["building"]["storeys"][1]["elevation_mm"] += 150
    with pytest.raises(MultiStoreyStructuralError, match="vertical discontinuity"):
        build_multi_storey_structural_model(project, spec)


def test_rejects_more_storeys_than_configured_limit():
    project, spec = _tower(41)
    with pytest.raises(MultiStoreyStructuralError, match="configured ASTER limit"):
        build_multi_storey_structural_model(project, spec, max_storeys=40)


def test_rejects_missing_storey_section_or_load_inputs():
    project, spec = _tower(2)
    spec["column_sections_by_storey"].pop()
    with pytest.raises(MultiStoreyStructuralError, match="must match the confirmed storeys"):
        build_multi_storey_structural_model(project, spec)


def test_prints_preliminary_calculation_book_pdf(tmp_path):
    from aster_core.multi_storey_calculation_book_pdf import render_calculation_book_pdf

    project, spec = _tower(3)
    model = build_multi_storey_structural_model(project, spec)
    output = render_calculation_book_pdf(model, tmp_path / "tower-calculations.pdf")
    assert output.exists()
    assert output.read_bytes().startswith(b"%PDF-")


def test_committed_forty_storey_example_files_generate_expected_inventory():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    project = json.loads(
        (root / "examples/multi_storey_40_storey_structural_demo_project.json").read_text(encoding="utf-8")
    )
    spec = json.loads(
        (root / "examples/multi_storey_40_storey_structural_demo_spec.json").read_text(encoding="utf-8")
    )
    model = build_multi_storey_structural_model(project, spec)
    assert model["storey_count"] == 40
    assert model["element_counts"]["total_structural_elements"] == 1000
    assert model["calculation_book"]["global_equilibrium_check"]["status"] == "passed"
    assert all(
        item["property_status"] == "illustrative"
        for item in (column["section"] for column in model["columns"])
    )
