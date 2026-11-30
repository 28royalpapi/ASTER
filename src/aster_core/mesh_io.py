"""Local OBJ/STL mesh import with explicit unit conversion."""
from __future__ import annotations

import struct
from pathlib import Path

from .mesh_slicer import TriangleMesh


def _scale(value: float, unit_scale_to_mm: float) -> float:
    return value * unit_scale_to_mm


def load_obj(path: str | Path, *, unit_scale_to_mm: float) -> TriangleMesh:
    if unit_scale_to_mm <= 0:
        raise ValueError("unit_scale_to_mm must be positive and explicitly supplied")
    vertices = []
    faces = []
    with Path(path).open("r", encoding="utf-8", errors="strict") as stream:
        for line_number, line in enumerate(stream, 1):
            tokens = line.strip().split()
            if not tokens or tokens[0].startswith("#"):
                continue
            if tokens[0] == "v":
                if len(tokens) < 4:
                    raise ValueError(f"OBJ line {line_number}: vertex needs x, y, z")
                vertices.append(tuple(_scale(float(x), unit_scale_to_mm) for x in tokens[1:4]))
            elif tokens[0] == "f":
                if len(tokens) < 4:
                    raise ValueError(f"OBJ line {line_number}: face needs at least 3 vertices")
                indices = []
                for token in tokens[1:]:
                    raw_index = int(token.split("/")[0])
                    indices.append(raw_index - 1 if raw_index > 0 else len(vertices) + raw_index)
                for index in range(1, len(indices) - 1):
                    faces.append((indices[0], indices[index], indices[index + 1]))
    return TriangleMesh.from_data(vertices, faces)


def load_stl(path: str | Path, *, unit_scale_to_mm: float) -> TriangleMesh:
    if unit_scale_to_mm <= 0:
        raise ValueError("unit_scale_to_mm must be positive and explicitly supplied")
    raw = Path(path).read_bytes()
    vertices = []
    faces = []
    vertex_index: dict[tuple[float, float, float], int] = {}

    def add_vertex(point: tuple[float, float, float]) -> int:
        scaled = tuple(_scale(value, unit_scale_to_mm) for value in point)
        key = tuple(round(value, 9) for value in scaled)
        if key not in vertex_index:
            vertex_index[key] = len(vertices)
            vertices.append(scaled)
        return vertex_index[key]

    # Binary STL is unambiguous when file length matches the triangle count.
    if len(raw) >= 84:
        triangle_count = struct.unpack_from("<I", raw, 80)[0]
        if 84 + triangle_count * 50 == len(raw):
            offset = 84
            for _ in range(triangle_count):
                values = struct.unpack_from("<12fH", raw, offset)
                face = tuple(add_vertex(tuple(values[3 + i:6 + i])) for i in (0, 3, 6))
                faces.append(face)
                offset += 50
            return TriangleMesh.from_data(vertices, faces)

    # ASCII STL fallback.
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("STL file is neither valid binary nor UTF-8 ASCII STL") from exc
    current = []
    for line_number, line in enumerate(text.splitlines(), 1):
        fields = line.strip().split()
        if fields and fields[0].lower() == "vertex":
            if len(fields) != 4:
                raise ValueError(f"STL line {line_number}: vertex needs x, y, z")
            current.append(tuple(float(x) for x in fields[1:4]))
            if len(current) == 3:
                faces.append(tuple(add_vertex(point) for point in current))
                current = []
    if current:
        raise ValueError("ASCII STL ended with an incomplete triangle")
    return TriangleMesh.from_data(vertices, faces)


def load_mesh(path: str | Path, *, unit_scale_to_mm: float) -> TriangleMesh:
    suffix = Path(path).suffix.casefold()
    if suffix == ".obj":
        return load_obj(path, unit_scale_to_mm=unit_scale_to_mm)
    if suffix == ".stl":
        return load_stl(path, unit_scale_to_mm=unit_scale_to_mm)
    raise ValueError(f"Unsupported mesh format: {suffix or 'no extension'}")
