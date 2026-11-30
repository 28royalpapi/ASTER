import pytest

from aster_core.dxf_io import PlanCurve, PlanImport
from aster_core.dxf_mapping import DxfLayerRule, map_dxf_layers


def test_dxf_mapping_requires_explicit_wall_rule_and_keeps_unmapped_layers():
    imported = PlanImport(
        source_path="plan.dxf", source_units_code=4, unit_scale_to_mm=1,
        curves=(
            PlanCurve("wall-1", "LWPOLYLINE", "A-WALL", ((0, 0), (5000, 0)), False, 4, "wall-1"),
            PlanCurve("door-1", "LWPOLYLINE", "A-DOOR", ((1000, 0), (1900, 0)), False, 4, "door-1"),
        ),
        skipped_entity_types=(), warnings=()
    )
    result = map_dxf_layers(imported, (
        DxfLayerRule("A-WALL", "wall_centerline", wall_height_mm=3000),
        DxfLayerRule("A-DOOR", "reference"),
    ))
    assert len(result.wall_paths) == 1
    assert result.wall_paths[0].height_mm == 3000
    assert result.reference_curves == ("door-1",)
    assert result.unmapped_layers == ()


def test_dxf_mapping_does_not_guess_wall_height_or_thickness():
    with pytest.raises(ValueError, match="positive wall_height_mm"):
        DxfLayerRule("WALLS", "wall_centerline")
    with pytest.raises(ValueError, match="centreline"):
        DxfLayerRule("WALLS", "wall_centerline", wall_height_mm=3000, source_line_basis="outside_face")


def test_dxf_mapping_reports_unmapped_layer_instead_of_guessing():
    imported = PlanImport(
        source_path="plan.dxf", source_units_code=4, unit_scale_to_mm=1,
        curves=(PlanCurve("x-1", "LINE", "LAYER-UNKNOWN", ((0, 0), (1, 1)), False, 4, None),),
        skipped_entity_types=(), warnings=()
    )
    result = map_dxf_layers(imported, ())
    assert result.wall_paths == ()
    assert result.unmapped_layers == ("LAYER-UNKNOWN",)
