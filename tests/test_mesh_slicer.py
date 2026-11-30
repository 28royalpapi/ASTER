import struct

import pytest

from aster_core.mesh_slicer import TriangleMesh, slice_mesh, slice_mesh_at_planes
from aster_core.mesh_io import load_mesh, load_obj, load_stl


def cube_mesh():
    vertices = [
        (0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
        (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)
    ]
    faces = [
        (0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7),
        (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
        (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)
    ]
    return TriangleMesh.from_data(vertices, faces)


def test_horizontal_mesh_slice_joins_closed_cube_contour():
    result = slice_mesh_at_planes(cube_mesh(), [0.5])
    assert len(result) == 1
    assert len(result[0].closed_contours) == 1
    assert result[0].open_paths == ()
    contour = result[0].closed_contours[0]
    assert contour[0] == contour[-1]
    assert len(contour) >= 5


def test_layer_plane_generator_creates_expected_heights():
    slices = slice_mesh(cube_mesh(), 0.25)
    assert [item.z_mm for item in slices] == [0.25, 0.5, 0.75, 1.0]


def test_open_triangle_section_is_reported_as_open_path():
    mesh = TriangleMesh.from_data(
        [(0, 0, 0), (1, 0, 0), (0, 1, 1)],
        [(0, 1, 2)]
    )
    result = slice_mesh_at_planes(mesh, [0.5])
    assert len(result[0].open_paths) == 1
    assert result[0].closed_contours == ()
    assert "Open section paths" in result[0].warning


def test_mesh_rejects_out_of_range_vertex_indices():
    with pytest.raises(ValueError, match="invalid vertex"):
        TriangleMesh.from_data([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 3)])


def test_obj_import_requires_explicit_unit_scale_and_triangulates(tmp_path):
    path = tmp_path / "panel.obj"
    path.write_text(
        "v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nf 1 2 3 4\n",
        encoding="utf-8"
    )
    with pytest.raises(ValueError, match="unit_scale_to_mm"):
        load_obj(path, unit_scale_to_mm=0)
    mesh = load_obj(path, unit_scale_to_mm=1000)
    assert len(mesh.vertices) == 4
    assert len(mesh.triangles) == 2
    assert mesh.bounds[1][0] == 1000


def test_ascii_stl_import_converts_units(tmp_path):
    path = tmp_path / "triangle.stl"
    path.write_text(
        "solid a\n facet normal 0 0 1\n outer loop\n"
        "vertex 0 0 0\nvertex 1 0 0\nvertex 0 1 0\n"
        "endloop\n endfacet\nendsolid a\n",
        encoding="utf-8"
    )
    mesh = load_stl(path, unit_scale_to_mm=1000)
    assert len(mesh.triangles) == 1
    assert mesh.bounds[1][0] == 1000


def test_binary_stl_import_deduplicates_vertices(tmp_path):
    path = tmp_path / "triangle-binary.stl"
    header = b"ASTER TEST".ljust(80, b" ")
    face = struct.pack(
        "<12fH",
        0, 0, 1,
        0, 0, 0,
        1, 0, 0,
        0, 1, 0,
        0
    )
    path.write_bytes(header + struct.pack("<I", 1) + face)
    mesh = load_mesh(path, unit_scale_to_mm=1000)
    assert len(mesh.triangles) == 1
    assert len(mesh.vertices) == 3
    assert mesh.bounds[1][0] == 1000
