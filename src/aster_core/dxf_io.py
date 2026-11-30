"""Offline, dependency-free reader for a conservative DXF floor-plan subset.

Supports ASCII DXF LINE and LWPOLYLINE entities, layer names, closed flags and
drawing units from $INSUNITS (or an explicit override). It preserves imported
curves; it does not infer wall thickness, structural roles or buildable solids.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


INSUNITS_TO_MM = {
    0: None,   # unitless: caller must override
    1: 25.4,   # inches
    2: 304.8,  # feet
    4: 1.0,    # millimetres
    5: 10.0,   # centimetres
    6: 1000.0, # metres
    8: 1000000.0, # kilometres
    9: 0.001,  # microns
    10: 914.4, # yards
}


@dataclass(frozen=True)
class PlanCurve:
    entity_id: str
    entity_type: str
    layer: str
    points_mm: tuple[tuple[float, float], ...]
    closed: bool
    source_units_code: int
    source_handle: str | None


@dataclass(frozen=True)
class PlanImport:
    source_path: str
    source_units_code: int
    unit_scale_to_mm: float
    curves: tuple[PlanCurve, ...]
    skipped_entity_types: tuple[str, ...]
    warnings: tuple[str, ...]


class DxfImportError(ValueError):
    pass


def _pairs(text: str) -> list[tuple[int, str]]:
    lines = text.splitlines()
    if len(lines) % 2:
        raise DxfImportError("ASCII DXF has an unmatched final group-code/value line")
    result = []
    for i in range(0, len(lines), 2):
        try:
            code = int(lines[i].strip())
        except ValueError as exc:
            raise DxfImportError(f"Invalid DXF group code at line {i + 1}") from exc
        result.append((code, lines[i + 1].strip()))
    return result


def _read_insunits(pairs: list[tuple[int, str]]) -> int:
    in_header = False
    waiting_for_insunits = False
    for code, value in pairs:
        if code == 0 and value.upper() == "SECTION":
            in_header = False
            waiting_for_insunits = False
        elif code == 2 and value.upper() == "HEADER":
            in_header = True
        elif in_header and code == 9 and value.upper() == "$INSUNITS":
            waiting_for_insunits = True
        elif in_header and waiting_for_insunits and code == 70:
            try:
                return int(value)
            except ValueError as exc:
                raise DxfImportError("DXF $INSUNITS value is not an integer") from exc
    return 0


def _entity_records(pairs: list[tuple[int, str]]) -> list[list[tuple[int, str]]]:
    in_entities = False
    records: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] | None = None
    for pair in pairs:
        code, value = pair
        if code == 0 and value.upper() == "SECTION":
            in_entities = False
            continue
        if code == 2 and value.upper() == "ENTITIES":
            in_entities = True
            continue
        if in_entities and code == 0:
            if value.upper() == "ENDSEC":
                if current:
                    records.append(current)
                current = None
                in_entities = False
                continue
            if current:
                records.append(current)
            current = [pair]
        elif in_entities and current is not None:
            current.append(pair)
    if current:
        records.append(current)
    return records


def _read_lwpolyline(record: list[tuple[int, str]], scale: float, units: int, idx: int) -> PlanCurve:
    layer = "0"
    handle = None
    closed = False
    points = []
    pending_x = None
    for code, value in record[1:]:
        if code == 8:
            layer = value
        elif code == 5:
            handle = value
        elif code == 70:
            closed = bool(int(value) & 1)
        elif code == 10:
            if pending_x is not None:
                raise DxfImportError("LWPOLYLINE vertex is missing a Y coordinate")
            pending_x = float(value)
        elif code == 20:
            if pending_x is None:
                raise DxfImportError("LWPOLYLINE has a Y coordinate without X")
            points.append((pending_x * scale, float(value) * scale))
            pending_x = None
    if pending_x is not None:
        raise DxfImportError("LWPOLYLINE ends with an incomplete vertex")
    if len(points) < 2:
        raise DxfImportError("LWPOLYLINE has fewer than two vertices")
    if closed and points[0] != points[-1]:
        points.append(points[0])
    return PlanCurve(handle or f"lwpolyline-{idx}", "LWPOLYLINE", layer, tuple(points), closed, units, handle)


def _read_line(record: list[tuple[int, str]], scale: float, units: int, idx: int) -> PlanCurve:
    fields: dict[int, list[str]] = {}
    for code, value in record[1:]:
        fields.setdefault(code, []).append(value)
    try:
        x1, y1 = float(fields[10][0]), float(fields[20][0])
        x2, y2 = float(fields[11][0]), float(fields[21][0])
    except (KeyError, IndexError, ValueError) as exc:
        raise DxfImportError("LINE entity is missing valid start/end XY coordinates") from exc
    layer = fields.get(8, ["0"])[0]
    handle = fields.get(5, [None])[0]
    return PlanCurve(
        handle or f"line-{idx}", "LINE", layer,
        ((x1 * scale, y1 * scale), (x2 * scale, y2 * scale)),
        False, units, handle,
    )


def import_dxf(
    path: str | Path,
    *,
    unit_scale_to_mm: float | None = None,
) -> PlanImport:
    source = Path(path)
    try:
        text = source.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise DxfImportError(f"Cannot read ASCII DXF: {exc}") from exc
    pairs = _pairs(text)
    units = _read_insunits(pairs)
    scale = unit_scale_to_mm if unit_scale_to_mm is not None else INSUNITS_TO_MM.get(units)
    if scale is None or scale <= 0:
        raise DxfImportError("DXF units are unitless/unsupported; supply unit_scale_to_mm explicitly")
    records = _entity_records(pairs)
    curves: list[PlanCurve] = []
    skipped: set[str] = set()
    for index, record in enumerate(records):
        if not record:
            continue
        kind = record[0][1].upper()
        if kind == "LINE":
            curves.append(_read_line(record, scale, units, index))
        elif kind == "LWPOLYLINE":
            curves.append(_read_lwpolyline(record, scale, units, index))
        else:
            skipped.add(kind)
    warnings = []
    if skipped:
        warnings.append("Unsupported DXF entities were skipped: " + ", ".join(sorted(skipped)))
    if not curves:
        warnings.append("No supported LINE or LWPOLYLINE entities were imported.")
    return PlanImport(
        source_path=str(source),
        source_units_code=units,
        unit_scale_to_mm=scale,
        curves=tuple(curves),
        skipped_entity_types=tuple(sorted(skipped)),
        warnings=tuple(warnings),
    )
