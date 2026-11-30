"""Pure-Python horizontal mesh slicing for ASTER's local construction kernel.

The implementation is ASTER-native and dependency-free. Its scope is planar
triangle-mesh sectioning; it is not yet a robust general CAD/solid modeller.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Iterable, Sequence


Point3 = tuple[float, float, float]
Point2 = tuple[float, float]


@dataclass(frozen=True)
class TriangleMesh:
    vertices: tuple[Point3, ...]
    triangles: tuple[tuple[int, int, int], ...]

    @classmethod
    def from_data(
        cls,
        vertices: Iterable[Sequence[float]],
        triangles: Iterable[Sequence[int]],
    ) -> "TriangleMesh":
        points = tuple(tuple(float(v) for v in point) for point in vertices)
        faces = tuple(tuple(int(v) for v in face) for face in triangles)
        if any(len(point) != 3 or not all(isfinite(v) for v in point) for point in points):
            raise ValueError("Every mesh vertex must contain three finite coordinates")
        if any(len(face) != 3 for face in faces):
            raise ValueError("Only triangular mesh faces are supported")
        if not points or not faces:
            raise ValueError("Mesh must contain vertices and triangle faces")
        for face in faces:
            if any(index < 0 or index >= len(points) for index in face):
                raise ValueError("Mesh face references an invalid vertex index")
            if len(set(face)) != 3:
                raise ValueError("Degenerate triangle contains repeated vertex indices")
        return cls(points, faces)

    @property
    def bounds(self) -> tuple[Point3, Point3]:
        return (
            tuple(min(point[i] for point in self.vertices) for i in range(3)),
            tuple(max(point[i] for point in self.vertices) for i in range(3)),
        )


@dataclass(frozen=True)
class MeshSlice:
    layer_index: int
    z_mm: float
    closed_contours: tuple[tuple[Point2, ...], ...]
    open_paths: tuple[tuple[Point2, ...], ...]
    segment_count: int
    warning: str | None = None


def _unique_points(points: list[Point2], tolerance_mm: float) -> list[Point2]:
    result: list[Point2] = []
    for point in points:
        if not any(
            abs(point[0] - existing[0]) <= tolerance_mm
            and abs(point[1] - existing[1]) <= tolerance_mm
            for existing in result
        ):
            result.append(point)
    return result


def _triangle_plane_segment(
    vertices: tuple[Point3, Point3, Point3],
    z: float,
    tolerance_mm: float,
) -> tuple[Point2, Point2] | None:
    intersections: list[Point2] = []
    for start, end in ((0, 1), (1, 2), (2, 0)):
        a, b = vertices[start], vertices[end]
        da, db = a[2] - z, b[2] - z
        a_on = abs(da) <= tolerance_mm
        b_on = abs(db) <= tolerance_mm

        if a_on and b_on:
            intersections.extend(((a[0], a[1]), (b[0], b[1])))
        elif a_on:
            intersections.append((a[0], a[1]))
        elif b_on:
            intersections.append((b[0], b[1]))
        elif (da < 0 < db) or (db < 0 < da):
            ratio = (z - a[2]) / (b[2] - a[2])
            intersections.append((
                a[0] + ratio * (b[0] - a[0]),
                a[1] + ratio * (b[1] - a[1]),
            ))

    unique = _unique_points(intersections, tolerance_mm)
    if len(unique) != 2:
        # A triangle fully coplanar with the section creates ambiguous
        # duplicate edges and is intentionally omitted from this simple kernel.
        return None
    return unique[0], unique[1]


def _join_segments(
    segments: list[tuple[Point2, Point2]],
    tolerance_mm: float,
) -> tuple[tuple[tuple[Point2, ...], ...], tuple[tuple[Point2, ...], ...]]:
    """Join section segments into open chains and closed contours."""
    def key(point: Point2) -> tuple[int, int]:
        return (round(point[0] / tolerance_mm), round(point[1] / tolerance_mm))

    point_by_key: dict[tuple[int, int], Point2] = {}
    edges: list[tuple[tuple[int, int], tuple[int, int]]] = []
    seen: set[tuple[tuple[int, int], tuple[int, int]]] = set()
    for first, second in segments:
        a, b = key(first), key(second)
        if a == b:
            continue
        edge = tuple(sorted((a, b)))
        if edge in seen:
            continue
        seen.add(edge)
        edges.append((a, b))
        point_by_key.setdefault(a, first)
        point_by_key.setdefault(b, second)

    adjacency: dict[tuple[int, int], list[tuple[int, tuple[int, int]]]] = {}
    for edge_index, (a, b) in enumerate(edges):
        adjacency.setdefault(a, []).append((edge_index, b))
        adjacency.setdefault(b, []).append((edge_index, a))

    unused = set(range(len(edges)))
    closed: list[tuple[Point2, ...]] = []
    opened: list[tuple[Point2, ...]] = []

    while unused:
        candidates = [
            node for node, neighbours in adjacency.items()
            if len(neighbours) != 2 and any(edge in unused for edge, _ in neighbours)
        ]
        if candidates:
            start = candidates[0]
        else:
            edge_index = next(iter(unused))
            start = edges[edge_index][0]

        path_keys = [start]
        current = start
        while True:
            options = [
                (edge_index, neighbour)
                for edge_index, neighbour in adjacency[current]
                if edge_index in unused
            ]
            if not options:
                break
            edge_index, neighbour = options[0]
            unused.remove(edge_index)
            path_keys.append(neighbour)
            current = neighbour
            if current == start:
                break
            if len(adjacency.get(current, ())) != 2:
                break

        path = tuple(point_by_key[item] for item in path_keys)
        if len(path) >= 3 and path_keys[0] == path_keys[-1]:
            closed.append(path)
        elif len(path) >= 2:
            opened.append(path)

    return tuple(closed), tuple(opened)


def slice_mesh_at_planes(
    mesh: TriangleMesh,
    planes_z_mm: Sequence[float],
    *,
    tolerance_mm: float = 1e-6,
) -> tuple[MeshSlice, ...]:
    """Section a triangular mesh with horizontal planes and join the contours."""
    if tolerance_mm <= 0:
        raise ValueError("tolerance_mm must be positive")
    if not planes_z_mm or any(not isfinite(float(z)) for z in planes_z_mm):
        raise ValueError("At least one finite slicing plane is required")

    results: list[MeshSlice] = []
    for layer_index, z_value in enumerate(planes_z_mm):
        z = float(z_value)
        segments: list[tuple[Point2, Point2]] = []
        for face in mesh.triangles:
            triangle = tuple(mesh.vertices[index] for index in face)
            segment = _triangle_plane_segment(triangle, z, tolerance_mm)
            if segment is not None:
                segments.append(segment)
        closed, opened = _join_segments(segments, tolerance_mm)
        warning = None
        if opened:
            warning = "Open section paths were found; check mesh watertightness, topology and plane degeneracies."
        if not closed and not opened:
            warning = "No section contours were generated at this plane."
        results.append(MeshSlice(
            layer_index=layer_index,
            z_mm=z,
            closed_contours=closed,
            open_paths=opened,
            segment_count=len(segments),
            warning=warning,
        ))
    return tuple(results)


def make_layer_planes(
    mesh: TriangleMesh,
    layer_height_mm: float,
    *,
    first_layer_height_mm: float | None = None,
) -> tuple[float, ...]:
    """Create absolute Z planes using a constant or distinct first-layer height."""
    if layer_height_mm <= 0:
        raise ValueError("layer_height_mm must be positive")
    first = first_layer_height_mm if first_layer_height_mm is not None else layer_height_mm
    if first <= 0:
        raise ValueError("first_layer_height_mm must be positive")
    lower, upper = mesh.bounds[0][2], mesh.bounds[1][2]
    planes: list[float] = []
    z = lower + first
    while z <= upper + 1e-9:
        planes.append(min(z, upper))
        z += layer_height_mm
    if not planes and upper > lower:
        planes.append((lower + upper) / 2)
    return tuple(planes)


def slice_mesh(
    mesh: TriangleMesh,
    layer_height_mm: float,
    *,
    first_layer_height_mm: float | None = None,
    tolerance_mm: float = 1e-6,
) -> tuple[MeshSlice, ...]:
    planes = make_layer_planes(
        mesh, layer_height_mm, first_layer_height_mm=first_layer_height_mm
    )
    return slice_mesh_at_planes(mesh, planes, tolerance_mm=tolerance_mm)
