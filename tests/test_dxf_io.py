import pytest

from aster_core.dxf_io import DxfImportError, import_dxf


def _write_dxf(path, units_code=4):
    contents = f"""0
SECTION
2
HEADER
9
$INSUNITS
70
{units_code}
0
ENDSEC
0
SECTION
2
ENTITIES
0
LWPOLYLINE
5
A10
8
WALLS
90
4
70
1
10
0
20
0
10
4000
20
0
10
4000
20
200
10
0
20
200
0
LINE
5
B20
8
GRID
10
0
20
0
11
4000
21
0
0
ARC
8
UNSUPPORTED
10
10
20
10
40
2
0
ENDSEC
0
EOF
"""
    path.write_text(contents, encoding="utf-8")


def test_import_dxf_reads_closed_wall_polyline_and_layers(tmp_path):
    path = tmp_path / "plan.dxf"
    _write_dxf(path, units_code=4)
    result = import_dxf(path)
    assert result.source_units_code == 4
    assert result.unit_scale_to_mm == 1
    assert len(result.curves) == 2
    wall = next(item for item in result.curves if item.entity_type == "LWPOLYLINE")
    assert wall.layer == "WALLS"
    assert wall.closed is True
    assert wall.points_mm[0] == wall.points_mm[-1]
    assert wall.points_mm[1] == (4000, 0)
    assert result.skipped_entity_types == ("ARC",)


def test_import_dxf_converts_inches_and_requires_explicit_scale_for_unitless(tmp_path):
    path = tmp_path / "inch-plan.dxf"
    _write_dxf(path, units_code=1)
    result = import_dxf(path)
    wall = result.curves[0]
    assert result.unit_scale_to_mm == 25.4
    assert wall.points_mm[1] == (101600, 0)

    unitless = tmp_path / "unitless.dxf"
    _write_dxf(unitless, units_code=0)
    with pytest.raises(DxfImportError, match="supply unit_scale_to_mm"):
        import_dxf(unitless)
    overridden = import_dxf(unitless, unit_scale_to_mm=10)
    assert overridden.unit_scale_to_mm == 10
    assert overridden.curves[0].points_mm[1] == (40000, 0)


def test_import_dxf_rejects_malformed_polyline_vertex(tmp_path):
    path = tmp_path / "bad.dxf"
    path.write_text(
        "0\nSECTION\n2\nENTITIES\n0\nLWPOLYLINE\n8\nWALLS\n10\n0\n0\nENDSEC\n0\nEOF\n",
        encoding="utf-8"
    )
    with pytest.raises(DxfImportError):
        import_dxf(path, unit_scale_to_mm=1)
