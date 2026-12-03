"""Conservative PDFium vector-path extraction for architectural drawing evidence.

The output is raw vector candidate geometry in PDF page coordinates (points).
It is not wall/door/window recognition, CAD geometry or a scaled BIM model.
"""
from __future__ import annotations

import ctypes
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence


def _matrix_values(matrix: Any) -> tuple[float, float, float, float, float, float]:
    values = matrix.get() if hasattr(matrix, "get") else matrix
    if not isinstance(values, (list, tuple)) or len(values) != 6:
        raise ValueError("PDFium page-object transform must contain six matrix values")
    result = tuple(float(value) for value in values)
    if not all(math.isfinite(value) for value in result):
        raise ValueError("PDFium page-object transform contains non-finite values")
    return result  # type: ignore[return-value]


def _multiply_row_vector_matrices(
    first: tuple[float, float, float, float, float, float],
    second: tuple[float, float, float, float, float, float],
) -> tuple[float, float, float, float, float, float]:
    """Compose PDF row-vector transforms: point * first * second."""
    a1, b1, c1, d1, e1, f1 = first
    a2, b2, c2, d2, e2, f2 = second
    return (
        a1*a2 + b1*c2,
        a1*b2 + b1*d2,
        c1*a2 + d1*c2,
        c1*b2 + d1*d2,
        e1*a2 + f1*c2 + e2,
        e1*b2 + f1*d2 + f2,
    )


def _composite_object_transform(obj: Any) -> tuple[float, float, float, float, float, float]:
    """Compose a nested Form XObject chain into root page coordinates."""
    composite = _matrix_values(obj.get_matrix())
    parent = getattr(obj, "container", None)
    seen: set[int] = {id(obj)}
    while parent is not None:
        if id(parent) in seen:
            raise ValueError("cyclic PDF Form XObject container chain")
        seen.add(id(parent))
        composite = _multiply_row_vector_matrices(composite, _matrix_values(parent.get_matrix()))
        parent = getattr(parent, "container", None)
    return composite


def _pdf_matrix_point(
    matrix: tuple[float, float, float, float, float, float],
    x: float,
    y: float,
) -> tuple[float, float]:
    a, b, c, d, e, f = matrix
    return (a*x + c*y + e, b*x + d*y + f)


def _get_pdfium_path_api(pdfium_module: Any) -> dict[str, Any] | None:
    raw = getattr(pdfium_module, "raw", None)
    if raw is None:
        return None
    names = (
        "FPDFPath_CountSegments",
        "FPDFPath_GetPathSegment",
        "FPDFPathSegment_GetPoint",
        "FPDFPathSegment_GetType",
        "FPDFPathSegment_GetClose",
    )
    funcs = {name: getattr(raw, name, None) for name in names}
    if any(not callable(value) for value in funcs.values()):
        return None
    return {
        **funcs,
        "move": int(getattr(raw, "FPDF_SEGMENT_MOVETO", 2)),
        "line": int(getattr(raw, "FPDF_SEGMENT_LINETO", 0)),
        "bezier": int(getattr(raw, "FPDF_SEGMENT_BEZIERTO", 1)),
        "path_type": int(getattr(raw, "FPDF_PAGEOBJ_PATH", 2)),
    }


def _read_segment(raw_api: Mapping[str, Any], segment: Any) -> tuple[int, tuple[float, float], bool]:
    x = ctypes.c_float()
    y = ctypes.c_float()
    ok = raw_api["FPDFPathSegment_GetPoint"](segment, ctypes.byref(x), ctypes.byref(y))
    if not ok:
        raise ValueError("FPDFPathSegment_GetPoint failed")
    kind = int(raw_api["FPDFPathSegment_GetType"](segment))
    closed = bool(raw_api["FPDFPathSegment_GetClose"](segment))
    point = (float(x.value), float(y.value))
    if not all(math.isfinite(value) for value in point):
        raise ValueError("PDFium returned non-finite path coordinates")
    return kind, point, closed


def _cubic_bezier(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    subdivisions: int,
) -> list[tuple[float, float]]:
    points = []
    for step in range(1, subdivisions + 1):
        t = step / subdivisions
        u = 1.0 - t
        x = u**3 * p0[0] + 3*u*u*t*p1[0] + 3*u*t*t*p2[0] + t**3*p3[0]
        y = u**3 * p0[1] + 3*u*u*t*p1[1] + 3*u*t*t*p2[1] + t**3*p3[1]
        points.append((x, y))
    return points


def _extract_one_path(
    obj: Any,
    raw_api: Mapping[str, Any],
    *,
    page_number: int,
    object_index: int,
    max_segments_per_object: int,
    bezier_subdivisions: int,
) -> tuple[list[dict[str, Any]], int, list[str]]:
    warnings: list[str] = []
    count = int(raw_api["FPDFPath_CountSegments"](obj))
    if count < 0:
        raise ValueError("FPDFPath_CountSegments returned a negative count")
    if count == 0:
        return [], 0, warnings
    if count > max_segments_per_object:
        raise ValueError(f"path has {count} segments, above per-object cap {max_segments_per_object}")

    try:
        matrix = _composite_object_transform(obj)
    except Exception as exc:
        raise ValueError(f"cannot compose page/Form XObject transform: {type(exc).__name__}: {exc}") from exc

    local_segments = []
    for index in range(count):
        handle = raw_api["FPDFPath_GetPathSegment"](obj, index)
        if not handle:
            raise ValueError(f"PDFium returned a null path-segment handle at index {index}")
        local_segments.append(_read_segment(raw_api, handle))

    move_type = raw_api["move"]
    line_type = raw_api["line"]
    bezier_type = raw_api["bezier"]
    subpaths: list[dict[str, Any]] = []
    current: list[tuple[float, float]] = []
    current_closed = False
    consumed_segments = 0

    def flush() -> None:
        nonlocal current, current_closed
        if len(current) >= 2:
            page_points = [_pdf_matrix_point(matrix, x, y) for x, y in current]
            subpaths.append({
                "subpath_id": f"p{page_number:04d}-obj{object_index:06d}-sub{len(subpaths)+1:03d}",
                "closed": current_closed,
                "points_page_pt": [[round(x, 5), round(y, 5)] for x, y in page_points],
                "point_count": len(page_points),
                "coordinate_space": "pdf_page_points_origin_bottom_left",
            })
        elif current:
            warnings.append(f"object_{object_index}: discarded path subpath with fewer than two points")
        current = []
        current_closed = False

    index = 0
    while index < len(local_segments):
        kind, point, closes = local_segments[index]
        consumed_segments += 1
        if kind == move_type:
            flush()
            current = [point]
        elif kind == line_type:
            if not current:
                warnings.append(f"object_{object_index}: line segment before move-to; started a new candidate path")
                current = [point]
            else:
                current.append(point)
            current_closed = current_closed or closes
        elif kind == bezier_type:
            if not current:
                warnings.append(f"object_{object_index}: Bezier segment before move-to was skipped")
                index += 1
                continue
            if index + 2 >= len(local_segments) or any(
                local_segments[j][0] != bezier_type for j in range(index, index + 3)
            ):
                warnings.append(f"object_{object_index}: malformed Bezier triplet was skipped")
                index += 1
                continue
            p1 = point
            p2 = local_segments[index + 1][1]
            p3 = local_segments[index + 2][1]
            endpoint_close = local_segments[index + 2][2]
            current.extend(_cubic_bezier(current[-1], p1, p2, p3, bezier_subdivisions))
            current_closed = current_closed or endpoint_close
            consumed_segments += 2
            index += 2
        else:
            warnings.append(f"object_{object_index}: unknown PDFium path segment type {kind}")
        if closes:
            current_closed = True
            if current and len(current) > 2 and current[-1] != current[0]:
                current.append(current[0])
            flush()
        index += 1
    flush()

    all_page_points = [
        (point[0], point[1])
        for subpath in subpaths
        for point in subpath["points_page_pt"]
    ]
    bounds = None
    if all_page_points:
        bounds = [
            min(point[0] for point in all_page_points),
            min(point[1] for point in all_page_points),
            max(point[0] for point in all_page_points),
            max(point[1] for point in all_page_points),
        ]
    for subpath in subpaths:
        subpath["source_page_number"] = page_number
        subpath["source_object_index"] = object_index
        subpath["source_object_type"] = "path"
        subpath["source_bounds_page_pt"] = bounds
        subpath["source_transform"] = list(matrix)
    return subpaths, consumed_segments, warnings


def extract_pdfium_vector_page(
    pdf_page: Any,
    pdfium_module: Any,
    output_path: str | Path,
    *,
    page_number: int,
    max_path_objects: int = 20_000,
    max_segments_per_object: int = 20_000,
    max_total_segments: int = 200_000,
    max_total_vertices: int = 1_000_000,
    bezier_subdivisions: int = 8,
) -> dict[str, Any]:
    """Extract vector path subpaths into a JSON sidecar, with strict work limits."""
    if max_path_objects < 1 or max_segments_per_object < 1 or max_total_segments < 1 or max_total_vertices < 1:
        raise ValueError("vector extraction caps must all be positive")
    if not 1 <= bezier_subdivisions <= 32:
        raise ValueError("bezier_subdivisions must be between 1 and 32")
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    path_type_fallback = int(getattr(getattr(pdfium_module, "raw", None), "FPDF_PAGEOBJ_PATH", 2))
    try:
        path_objects = [obj for obj in pdf_page.get_objects() if int(obj.type) == path_type_fallback]
    except Exception as exc:
        path_objects = []
        object_enumeration_error = f"{type(exc).__name__}: {exc}"
    else:
        object_enumeration_error = None
    api = _get_pdfium_path_api(pdfium_module)

    if api is None:
        payload = {
            "schema_version": "1.0.0",
            "page_number": page_number,
            "status": "unsupported_pdfium_api",
            "coordinate_space": "pdf_page_points_origin_bottom_left",
            "paths": [],
            "path_object_count": len(path_objects),
            "subpath_count": 0,
            "segment_count": 0,
            "vertex_count": 0,
            "warnings": ["Required PDFium raw path-segment functions are not available in this build."] + ([f"Page-object enumeration failed: {object_enumeration_error}"] if object_enumeration_error else []),
        }
        target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return payload

    path_objects = [obj for obj in path_objects if int(obj.type) == api["path_type"]]
    paths: list[dict[str, Any]] = []
    warnings: list[str] = []
    segment_total = 0
    vertex_total = 0
    status = "extracted"

    for object_index, obj in enumerate(path_objects):
        if object_index >= max_path_objects:
            status = "partial_path_object_limit"
            warnings.append(f"Path object cap reached ({max_path_objects}); remaining objects were not extracted.")
            break
        try:
            extracted, count, object_warnings = _extract_one_path(
                obj, api, page_number=page_number, object_index=object_index,
                max_segments_per_object=max_segments_per_object,
                bezier_subdivisions=bezier_subdivisions,
            )
        except Exception as exc:
            warnings.append(f"object_{object_index}: extraction failed ({type(exc).__name__}: {exc})")
            continue
        if segment_total + count > max_total_segments:
            status = "partial_segment_limit"
            warnings.append(f"Total vector segment cap reached ({max_total_segments}); remaining path objects were not extracted.")
            break
        candidate_vertices = sum(len(path["points_page_pt"]) for path in extracted)
        if vertex_total + candidate_vertices > max_total_vertices:
            status = "partial_vertex_limit"
            warnings.append(f"Total vector vertex cap reached ({max_total_vertices}); remaining path objects were not extracted.")
            break
        paths.extend(extracted)
        segment_total += count
        vertex_total += candidate_vertices
        warnings.extend(object_warnings)

    if not paths and not path_objects:
        status = "no_vector_paths"
    elif not paths and status == "extracted":
        status = "no_extractable_paths"
    payload = {
        "schema_version": "1.0.0",
        "page_number": page_number,
        "status": status,
        "coordinate_space": "pdf_page_points_origin_bottom_left",
        "bezier_subdivisions": bezier_subdivisions,
        "path_object_count": len(path_objects),
        "subpath_count": len(paths),
        "segment_count": segment_total,
        "vertex_count": vertex_total,
        "scale_status": "unknown; user calibration or dimension-based verification required",
        "paths": paths,
        "warnings": warnings,
        "limitations": [
            "These are raw vector path candidates, not semantically classified walls, doors, windows, rooms or structural members.",
            "PDF page points are not millimetres. Do not infer real dimensions from page coordinates without scale calibration.",
            "Stroke patterns, clipping masks, layer semantics, text glyph outlines and filled-region interpretation are not reconstructed as BIM semantics.",
            "Complex clipping paths, transparency, form objects and raster images may alter visible appearance without being represented by these path polylines.",
        ],
    }
    target.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return payload
