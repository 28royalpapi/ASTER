"""Source-aware architectural CAD interpretation for ASTER.

This first increment reads editable DXF modelspace using ezdxf. It extracts
view titles, storey labels, grid-bubble coordinates, elevation callouts, room
labels and layer-derived architectural/structural candidates. It intentionally
does not convert an architectural wall into a structural wall, infer columns
from decorative symbols, or produce a design-ready structural model.

The layer and geometry evidence is retained so a later vision/agent layer can
explain why a candidate was proposed and where it came from.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
from math import hypot
from pathlib import Path
import re
from typing import Any, Iterable, Mapping


SCHEMA_ID = "aster_architecture_drawing_report_v1"
PROJECT_SCHEMA_ID = "aster_architecture_project_report_v1"


class ArchitectureDrawingError(ValueError):
    """Invalid or unsupported architectural drawing input."""


@dataclass(frozen=True)
class EntityRecord:
    handle: str
    entity_type: str
    layer: str
    role: str
    bbox_mm: tuple[float, float, float, float] | None
    text: str | None = None
    position_mm: tuple[float, float] | None = None
    block_name: str | None = None
    source_instance_handle: str | None = None


@dataclass(frozen=True)
class TextRecord:
    handle: str
    layer: str
    text: str
    x_mm: float
    y_mm: float
    source_instance_handle: str | None = None
    source_layout: str = "Model"


@dataclass(frozen=True)
class ViewTitle:
    handle: str
    title: str
    view_type: str
    storey: str | None
    x_mm: float
    y_mm: float
    source_layout: str = "Model"


_ALPHA_GRID = re.compile(r"^[A-Z]$", re.I)
_NUMERIC_GRID = re.compile(r"^\d{1,2}$")
_ROOM_EXCLUSIONS = {
    "GROUND FLOOR PLAN", "FIRST FLOOR PLAN", "SECOND FLOOR PLAN",
    "THIRD FLOOR PLAN", "ROOF PLAN", "FRONT ELEVATION",
    "SIDE ELEVATION", "SECTION A-A", "SECTION B-B", "SECTION C-C",
    "NOTES", "SCALE 1:100", "N", "UP", "DN",
}
_LEVELS = [
    ("basement", re.compile(r"\b(?:basement|lower ground|sub[- ]?basement)\b", re.I)),
    ("ground", re.compile(r"\b(?:ground[- ]floor|ground level|GF)\b", re.I)),
    ("mezzanine", re.compile(r"\b(?:mezzanine|mezz)\b", re.I)),
    ("first", re.compile(r"\b(?:first[- ]floor|1st floor|FF)\b", re.I)),
    ("second", re.compile(r"\b(?:second[- ]floor|2nd floor)\b", re.I)),
    ("third", re.compile(r"\b(?:third[- ]floor|3rd floor)\b", re.I)),
    ("fourth", re.compile(r"\b(?:fourth[- ]floor|4th floor)\b", re.I)),
    ("fifth", re.compile(r"\b(?:fifth[- ]floor|5th floor)\b", re.I)),
    ("sixth", re.compile(r"\b(?:sixth[- ]floor|6th floor)\b", re.I)),
    ("seventh", re.compile(r"\b(?:seventh[- ]floor|7th floor)\b", re.I)),
    ("eighth", re.compile(r"\b(?:eighth[- ]floor|8th floor)\b", re.I)),
    ("ninth", re.compile(r"\b(?:ninth[- ]floor|9th floor)\b", re.I)),
    ("tenth", re.compile(r"\b(?:tenth[- ]floor|10th floor)\b", re.I)),
]
_LEVEL_ORDER = {name: i for i, (name, _) in enumerate(_LEVELS)}
_VIEW_PATTERNS = (
    ("roof_slab_plan", re.compile(r"\bROOF\s+SLAB\s+PLAN\b", re.I)),
    ("slab_reinforcement_plan", re.compile(r"\b(?:FIRST[- ]FLOOR\s+)?SLAB\s+REINFORCEMENT(?:\s+PLAN)?\b", re.I)),
    ("column_layout", re.compile(r"\bCOLUMN\s+LAYOUT\b", re.I)),
    ("beam_layout", re.compile(r"\b(?:FIRST[- ]FLOOR\s+)?BEAM\s+LAYOUT\b", re.I)),
    ("foundation_plan", re.compile(r"\bFOUNDATION\s+PLAN\b", re.I)),
    ("structural_details", re.compile(r"\bTYPICAL\s+DETAILS\b", re.I)),
    ("floor_plan", re.compile(r"\b(?:GROUND|FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH|EIGHTH|NINTH|TENTH|1ST|2ND|3RD|4TH|5TH)[- ]+FLOOR\s+PLAN\b", re.I)),
    ("roof_plan", re.compile(r"\bROOF\s+(?:FLOOR\s+)?PLAN\b", re.I)),
    ("elevation", re.compile(r"\b(?:FRONT|REAR|SIDE|NORTH|SOUTH|EAST|WEST)?\s*\(?[A-Z ]*\)?\s*ELEVATION\b", re.I)),
    ("section", re.compile(r"\bSECTION\s*[A-Z0-9-]*(?:\s*\([^)]*\))?\b", re.I)),
)
_ELEVATION_PATTERNS = (
    ("ground", re.compile(r"\b(?:GF|GROUND\s+FLOOR|GROUND\s+LEVEL)\s*(?:±|\+|=)?\s*(-?\d+(?:\.\d+)?)\b", re.I)),
    ("first", re.compile(r"\b(?:FF|FIRST\s+FLOOR|FIRST\s+FLOOR\s+LEVEL)\s*(?:±|\+|=)?\s*(-?\d+(?:\.\d+)?)\b", re.I)),
    ("second", re.compile(r"\b(?:SF|SECOND\s+FLOOR)\s*(?:±|\+|=)?\s*(-?\d+(?:\.\d+)?)\b", re.I)),
    ("eaves", re.compile(r"\bEAVES?\s*(?:±|\+|=)?\s*(-?\d+(?:\.\d+)?)\b", re.I)),
    ("ridge", re.compile(r"\bRIDGE\s*(?:±|\+|=)?\s*(-?\d+(?:\.\d+)?)\b", re.I)),
    ("parapet", re.compile(r"\bPARAPET\s*(?:±|\+|=)?\s*(-?\d+(?:\.\d+)?)\b", re.I)),
)


def _sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _clean_text(value: str) -> str:
    value = value.replace("\\P", " ").replace("\\~", " ")
    value = re.sub(r"\\[A-Za-z][^;]*;", " ", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def _entity_text(entity: Any) -> str | None:
    kind = entity.dxftype()
    if kind == "TEXT":
        return _clean_text(str(entity.dxf.text))
    if kind == "MTEXT":
        try:
            return _clean_text(entity.plain_text())
        except Exception:
            return _clean_text(str(entity.text))
    if kind == "ATTRIB":
        return _clean_text(str(entity.dxf.text))
    if kind == "DIMENSION":
        value = entity.dxf.get("text", "")
        return _clean_text(str(value)) if value else None
    return None


def _entity_position(entity: Any) -> tuple[float, float] | None:
    kind = entity.dxftype()
    try:
        if kind in {"TEXT", "MTEXT", "ATTRIB", "INSERT"}:
            point = entity.dxf.insert
        elif kind == "DIMENSION":
            point = entity.dxf.get("text_midpoint") or entity.dxf.get("defpoint")
        else:
            return None
        return (float(point.x), float(point.y))
    except Exception:
        return None


def _layer_role(layer: str) -> str:
    name = layer.upper().replace("_", "-")
    compact = re.sub(r"[^A-Z0-9]", "", name)
    if any(token in compact for token in ("COLUMN", "COLS", "STRUCTCOLUMN", "SCOL", "SUPPORT", "POST")):
        return "structural_column_candidate"
    if any(token in compact for token in ("BEAM", "STRUCTBEAM", "SBEAM")):
        return "structural_beam_candidate"
    if any(token in compact for token in ("STRUCTWALL", "SWALL", "SHEARWALL", "COREWALL")):
        return "structural_wall_candidate"
    if any(token in compact for token in ("SLAB", "STRUCTFLOOR", "SSLAB")):
        return "structural_slab_candidate"
    if any(token in compact for token in ("RBAR", "REBAR", "REINFORCEMENT")):
        return "reinforcement_bar_geometry"
    if any(token in compact for token in ("FOOTING", "FOUNDATION", "PADBASE")):
        return "foundation_element_candidate"
    if "GRID" in compact or "AXIS" in compact:
        return "grid_axis_geometry"
    if "GLAZ" in compact or "WINDOW" in compact:
        return "window_or_glazing_candidate"
    if "DOOR" in compact:
        return "door_opening_candidate"
    if "WALLPATT" in compact or "WALLHATCH" in compact:
        return "architectural_wall_hatch"
    if "WALL" in compact or "PARTITION" in compact:
        return "architectural_wall_candidate"
    if "FURN" in compact or "FURNITURE" in compact:
        return "furniture_symbol"
    if "DIM" in compact:
        return "dimension_annotation"
    if "FLOOR" in compact or "FLOR" in compact:
        return "architectural_floor_extent_candidate"
    if "TEXT" in compact or "NOTE" in compact or "AREA" in compact:
        return "annotation"
    if "BORDER" in compact or "TITLE" in compact:
        return "sheet_border_or_title"
    return "unclassified_cad_geometry"


def _iter_visible_entities(modelspace: Iterable[Any], *, maximum_block_depth: int = 8):
    """Yield modelspace entities plus transformed virtual entities from inserted blocks.

    A large number of architectural DXFs store the actual drawing inside one
    or more named block definitions. Reading modelspace alone then returns
    only an INSERT and misses the floor plan. Virtual entities are transformed
    into the insertion's world coordinates while the original handles and
    parent INSERT handle are retained for traceability.
    """
    def walk(entities: Iterable[Any], parent_instance_handle: str | None, depth: int):
        for entity in entities:
            yield entity, parent_instance_handle
            if entity.dxftype() != "INSERT" or depth >= maximum_block_depth:
                continue
            insert_handle = str(entity.dxf.get("handle", "")) or None
            context = (
                f"{parent_instance_handle}/{insert_handle}"
                if parent_instance_handle and insert_handle
                else insert_handle or parent_instance_handle
            )
            try:
                virtual = list(entity.virtual_entities())
            except Exception:
                continue
            yield from walk(virtual, context, depth + 1)
    yield from walk(modelspace, None, 0)


def _read_text_records(
    visible_entities,
    *,
    source_layout: str = "Model",
) -> list[TextRecord]:
    records: list[TextRecord] = []
    for entity, source_instance_handle in visible_entities:
        text = _entity_text(entity)
        position = _entity_position(entity)
        if text and position is not None:
            records.append(TextRecord(
                handle=str(entity.dxf.get("handle", "")),
                layer=str(entity.dxf.get("layer", "0")),
                text=text,
                x_mm=position[0],
                y_mm=position[1],
                source_instance_handle=source_instance_handle,
                source_layout=source_layout,
            ))
        if entity.dxftype() == "INSERT":
            try:
                for attrib in entity.attribs:
                    attrib_text = _entity_text(attrib)
                    attrib_pos = _entity_position(attrib)
                    if attrib_text and attrib_pos:
                        records.append(TextRecord(
                            handle=str(attrib.dxf.get("handle", "")),
                            layer=str(attrib.dxf.get("layer", entity.dxf.get("layer", "0"))),
                            text=attrib_text,
                            x_mm=attrib_pos[0],
                            y_mm=attrib_pos[1],
                            source_instance_handle=source_instance_handle,
                            source_layout=source_layout,
                        ))
            except Exception:
                pass
    return records


def _text_rows(
    texts: list[TextRecord],
    *,
    y_tolerance_mm: float = 35.0,
) -> list[list[TextRecord]]:
    """Group text labels into drawing-table rows by their CAD Y coordinate."""
    ordered = sorted(texts, key=lambda item: (-item.y_mm, item.x_mm))
    rows: list[list[TextRecord]] = []
    for item in ordered:
        if not rows:
            rows.append([item])
            continue
        centre = sum(value.y_mm for value in rows[-1]) / len(rows[-1])
        if abs(item.y_mm-centre) <= y_tolerance_mm:
            rows[-1].append(item)
        else:
            rows.append([item])
    for row in rows:
        row.sort(key=lambda item: item.x_mm)
    return rows


def _extract_schedule_tables(texts: list[TextRecord]) -> list[dict[str, Any]]:
    """Extract explicit text schedules using their native CAD coordinates.

    Schedules are found from heading/header positions, then rows are associated
    with the table's first column. The extractor does not infer missing values,
    create design schedules from graphics, or turn source text into approved
    engineering design.
    """
    heading_pattern = re.compile(
        r"\b(?:COLUMN|BEAM|FOOTING|SLAB\s+REINFORCEMENT)\s+SCHEDULE\b|"
        r"\bSLAB\s+REINFORCEMENT\s+KEY\b",
        re.I,
    )
    headings = [item for item in texts if heading_pattern.search(item.text)]
    results: list[dict[str, Any]] = []
    mark_pattern = re.compile(r"^(?:C\d+[A-Z]?|B\d+|TB\d+|RB|F\d+[A-Z]?|T\d+)$", re.I)

    for heading in headings:
        upper = heading.text.upper()
        kind = (
            "column" if "COLUMN" in upper else
            "beam" if "BEAM" in upper else
            "footing" if "FOOTING" in upper else
            "slab_reinforcement"
        )
        header_candidates = [
            item for item in texts
            if item.text.strip().upper() in {"MARK", "LAYER"}
            and item.y_mm < heading.y_mm
            and abs(item.x_mm-heading.x_mm) <= 2500.0
            and heading.y_mm-item.y_mm <= 3000.0
        ]
        if not header_candidates:
            continue
        header_anchor = min(
            header_candidates,
            key=lambda item: heading.y_mm-item.y_mm,
        )
        header_row = [
            item for item in texts
            if abs(item.y_mm-header_anchor.y_mm) <= 35.0
            and item.x_mm >= header_anchor.x_mm-100.0
            and item.x_mm <= header_anchor.x_mm+12000.0
        ]
        header_row.sort(key=lambda item: item.x_mm)
        # De-duplicate by column position and normalised label. Some CAD
        # exports duplicate display and attribute text at almost identical X.
        headers, header_x, seen_headers = [], [], set()
        for item in header_row:
            label = item.text.strip()
            key = (label.upper(), round(item.x_mm/50.0))
            if key in seen_headers:
                continue
            seen_headers.add(key)
            headers.append(label)
            header_x.append(item.x_mm)
        if len(headers) < 3:
            continue

        data_mark_items = [
            item for item in texts
            if mark_pattern.fullmatch(item.text.strip())
            and item.x_mm >= header_anchor.x_mm-100.0
            and item.x_mm <= header_anchor.x_mm+350.0
            and item.y_mm < header_anchor.y_mm-100.0
            and header_anchor.y_mm-item.y_mm <= 6500.0
        ]
        table_rows = []
        consumed_y: list[float] = []
        for mark_item in sorted(data_mark_items, key=lambda item: -item.y_mm):
            if any(abs(mark_item.y_mm-value) <= 35.0 for value in consumed_y):
                continue
            consumed_y.append(mark_item.y_mm)
            row_items = [
                item for item in texts
                if abs(item.y_mm-mark_item.y_mm) <= 35.0
                and item.x_mm >= header_anchor.x_mm-100.0
                and item.x_mm <= (header_x[-1]+1200.0)
            ]
            row_items.sort(key=lambda item: item.x_mm)
            by_column = {index: [] for index in range(len(headers))}
            for item in row_items:
                column_index = min(
                    range(len(header_x)),
                    key=lambda index: abs(item.x_mm-header_x[index]),
                )
                if abs(item.x_mm-header_x[column_index]) <= 1200.0:
                    by_column[column_index].append(item)
            cells = []
            for index, label in enumerate(headers):
                values = by_column[index]
                if not values:
                    continue
                cells.append({
                    "column": label,
                    "value": " ".join(value.text.strip() for value in values),
                    "source_entity_handles": [value.handle for value in values],
                    "source_layers": sorted({value.layer for value in values}),
                })
            first = cells[0]["value"].strip() if cells else ""
            if not first:
                continue
            table_rows.append({
                "mark_or_layer": first,
                "cells": cells,
                "source_entity_handles": [
                    handle for cell in cells for handle in cell["source_entity_handles"]
                ],
                "source_y_mm": round(mark_item.y_mm, 3),
            })
        results.append({
            "schedule_kind": kind,
            "heading": heading.text,
            "source_heading_handle": heading.handle,
            "source_layer": heading.layer,
            "header_columns": headers,
            "header_entity_handles": [item.handle for item in header_row],
            "rows": table_rows,
            "status": "text_schedule_extracted_from_dxf_requires_engineer_verification",
        })
    return results


def _member_mark_candidates(
    texts: list[TextRecord],
    *,
    view_type: str,
) -> list[dict[str, Any]]:
    """Identify explicit member marks in text without assigning design roles by geometry."""
    output = []
    for item in texts:
        if item.source_layout.casefold() not in {"model", "*model_space"}:
            continue
        text = item.text.strip().upper()
        patterns = (
            ("column_mark_candidate", r"^C\d+[A-Z]?$"),
            ("beam_mark_candidate", r"^(?:B\d+|TB\d+|RB\d+|RB)$"),
            ("footing_mark_candidate", r"^F\d+[A-Z]?$"),
            ("slab_reinforcement_layer_candidate", r"^(?:B1|B2|T1|T2|T\d+)$"),
        )
        for candidate_type, pattern in patterns:
            if re.fullmatch(pattern, text):
                if candidate_type == "slab_reinforcement_layer_candidate" and view_type not in {
                    "slab_reinforcement_plan", "roof_slab_plan", "structural_details"
                }:
                    continue
                if candidate_type == "footing_mark_candidate" and view_type not in {
                    "foundation_plan", "structural_details"
                }:
                    continue
                output.append({
                    "mark": text,
                    "candidate_type": candidate_type,
                    "source_entity_handle": item.handle,
                    "source_instance_handle": item.source_instance_handle,
                    "source_layer": item.layer,
                    "source_layout": item.source_layout,
                    "position_mm": [item.x_mm, item.y_mm],
                    "status": "explicit_source_text_mark_requires_schedule_or_engineer_confirmation",
                })
                break
    return output


def _view_titles(texts: list[TextRecord]) -> list[ViewTitle]:
    titles: list[ViewTitle] = []
    seen_titles: set[tuple[str, str, str | None, int, int]] = set()
    for item in texts:
        upper = item.text.upper()
        # Recognise sheet/view titles before applying any room-label exclusions.
        # A clean standalone "GROUND FLOOR PLAN" is a valid title, not a room name.
        for view_type, pattern in _VIEW_PATTERNS:
            match = pattern.search(upper)
            if not match:
                continue
            title = match.group(0).strip()
            storey = None
            for name, level_pattern in _LEVELS:
                if level_pattern.search(upper):
                    storey = name
                    break
            key = (
                view_type,
                re.sub(r"\s+", " ", title.upper()).strip(),
                storey,
                round(item.x_mm/25.0),
                round(item.y_mm/25.0),
            )
            if key not in seen_titles:
                titles.append(ViewTitle(
                    handle=item.handle,
                    title=title,
                    view_type=view_type,
                    storey=storey,
                    x_mm=item.x_mm,
                    y_mm=item.y_mm,
                    source_layout=item.source_layout,
                ))
                seen_titles.add(key)
            break
    return titles


def _elevation_markers(texts: list[TextRecord]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    seen = set()
    for item in texts:
        for name, pattern in _ELEVATION_PATTERNS:
            match = pattern.search(item.text)
            if not match:
                continue
            value = float(match.group(1))
            # Explicit level notation in these drawing sets is metres; dimensions
            # labelled as whole millimetres are intentionally not normalised here.
            marker = {
                "name": name,
                "elevation_m": value,
                "raw_text": item.text,
                "source_entity_handle": item.handle,
                "source_layer": item.layer,
            }
            key = (name, round(value, 4), item.handle)
            if key not in seen:
                results.append(marker)
                seen.add(key)
    return results


def _grid_labels(texts: list[TextRecord], bounds: tuple[float, float, float, float] | None) -> dict[str, Any]:
    if bounds is None:
        return {"letter_axes": [], "number_axes": [], "status": "no_geometry_bounds"}
    min_x, min_y, max_x, max_y = bounds
    span = max(max_x-min_x, max_y-min_y)
    margin = max(1500.0, span * 0.55)
    candidates = [
        item for item in texts
        if item.source_layout.casefold() in {"model", "*model_space"}
        and min_x-margin <= item.x_mm <= max_x+margin
        and min_y-margin <= item.y_mm <= max_y+margin
    ]
    letters: dict[str, list[TextRecord]] = defaultdict(list)
    numbers: dict[str, list[TextRecord]] = defaultdict(list)
    for item in candidates:
        token = item.text.strip().upper()
        # Axis lettering can run in either global direction. Some structural
        # plans use A-D vertically and 1-3 horizontally; architectural plans
        # often use the reverse. ASTER tests both axes instead of assuming it.
        if _ALPHA_GRID.fullmatch(token):
            letters[token].append(item)
        elif _NUMERIC_GRID.fullmatch(token):
            numbers[token].append(item)

    def coordinate_groups(values: list[TextRecord], axis: str) -> list[dict[str, Any]]:
        key = "x_mm" if axis == "x" else "y_mm"
        ordered = sorted(values, key=lambda item: getattr(item, key))
        groups: list[list[TextRecord]] = []
        for item in ordered:
            coordinate = getattr(item, key)
            centre = (
                sum(getattr(previous, key) for previous in groups[-1])/len(groups[-1])
                if groups else None
            )
            if not groups or abs(coordinate-centre) > 100.0:
                groups.append([item])
            else:
                groups[-1].append(item)
        return [
            {
                "position_mm": round(sum(getattr(item, key) for item in group)/len(group), 3),
                "observations": len(group),
                "source_entity_handles": sorted({item.handle for item in group if item.handle}),
                "source_instance_handles": sorted({
                    item.source_instance_handle for item in group if item.source_instance_handle
                }),
            }
            for group in groups
        ]

    def choose_monotonic(
        source: dict[str, list[TextRecord]], label: str, axis: str
    ) -> tuple[list[dict[str, Any]], str, tuple[int, int, float]]:
        tokens = (
            sorted(source, key=lambda token: ord(token))
            if label == "letters"
            else sorted(source, key=lambda token: int(token))
        )
        options = {token: coordinate_groups(source[token], axis) for token in tokens}
        best: list[dict[str, Any]] = []
        best_score = (-1, -1, -1.0)
        best_direction = "increasing"

        def search(direction: int, index: int, last_position: float | None,
                   selected: list[dict[str, Any]], observation_total: int) -> None:
            nonlocal best, best_score, best_direction
            if index >= len(tokens):
                spread = (
                    abs(selected[-1]["position_mm"]-selected[0]["position_mm"])
                    if len(selected) > 1 else 0.0
                )
                score = (len(selected), observation_total, spread)
                if score > best_score:
                    best = list(selected)
                    best_score = score
                    best_direction = "increasing" if direction == 1 else "decreasing"
                return
            token = tokens[index]
            # Skip an ambiguous label rather than forcing the wrong axis.
            search(direction, index+1, last_position, selected, observation_total)
            for candidate in options[token]:
                position = candidate["position_mm"]
                if last_position is None or direction*(position-last_position) > 100.0:
                    selected.append({
                        "label": token,
                        "position_mm": position,
                        "observed_bubbles": candidate["observations"],
                        "source_entity_handles": candidate["source_entity_handles"],
                        "source_instance_handles": candidate["source_instance_handles"],
                        "source": "repeated_axis_label_candidates_resolved_by_monotonic_coordinate_sequence",
                    })
                    search(
                        direction, index+1, position, selected,
                        observation_total+candidate["observations"],
                    )
                    selected.pop()

        search(1, 0, None, [], 0)
        ascending = list(best)
        ascending_score = best_score
        best = []
        best_score = (-1, -1, -1.0)
        search(-1, 0, None, [], 0)
        if ascending_score >= best_score:
            return ascending, "increasing", ascending_score
        return best, "decreasing", best_score

    letter_x, letter_x_dir, letter_x_score = choose_monotonic(letters, "letters", "x")
    letter_y, letter_y_dir, letter_y_score = choose_monotonic(letters, "letters", "y")
    number_x, number_x_dir, number_x_score = choose_monotonic(numbers, "numbers", "x")
    number_y, number_y_dir, number_y_score = choose_monotonic(numbers, "numbers", "y")

    # Compare the two orthogonal grid interpretations: letters-X/numbers-Y
    # or letters-Y/numbers-X. Prefer coverage, repeated observations, then
    # physical span. Ties default to the conventional X-letter/Y-number case.
    conventional_score = (
        letter_x_score[0]+number_y_score[0],
        letter_x_score[1]+number_y_score[1],
        letter_x_score[2]+number_y_score[2],
    )
    transposed_score = (
        letter_y_score[0]+number_x_score[0],
        letter_y_score[1]+number_x_score[1],
        letter_y_score[2]+number_x_score[2],
    )
    if transposed_score > conventional_score:
        letter_axes, number_axes = letter_y, number_x
        letter_direction, number_direction = letter_y_dir, number_x_dir
        letter_dimension, number_dimension = "y", "x"
        x_axes, y_axes = number_axes, letter_axes
    else:
        letter_axes, number_axes = letter_x, number_y
        letter_direction, number_direction = letter_x_dir, number_y_dir
        letter_dimension, number_dimension = "x", "y"
        x_axes, y_axes = letter_axes, number_axes

    return {
        "letter_axes": letter_axes,
        "number_axes": number_axes,
        "letter_axis_dimension": letter_dimension,
        "number_axis_dimension": number_dimension,
        "x_spacing_mm": [
            round(abs(x_axes[i+1]["position_mm"]-x_axes[i]["position_mm"]), 3)
            for i in range(len(x_axes)-1)
        ],
        "y_spacing_mm": [
            round(abs(y_axes[i+1]["position_mm"]-y_axes[i]["position_mm"]), 3)
            for i in range(len(y_axes)-1)
        ],
        "letter_axis_coordinate_direction": letter_direction,
        "number_axis_coordinate_direction": number_direction,
        "status": "candidate_grid_extracted_from_text_positions_not_verified_grid_design",
    }


def _bbox_for(entity: Any, bbox_module: Any) -> tuple[float, float, float, float] | None:
    try:
        box = bbox_module.extents([entity], fast=True)
        if not box.has_data:
            return None
        return (
            float(box.extmin.x), float(box.extmin.y),
            float(box.extmax.x), float(box.extmax.y),
        )
    except Exception:
        return None


def _distance_to_bbox(x: float, y: float, bounds: tuple[float, float, float, float]) -> float:
    min_x, min_y, max_x, max_y = bounds
    dx = max(min_x-x, 0.0, x-max_x)
    dy = max(min_y-y, 0.0, y-max_y)
    return hypot(dx, dy)


def _clusters(
    records: list[EntityRecord],
    *,
    gap_mm: float = 500.0,
) -> list[dict[str, Any]]:
    """Find spatially separate geometry groups; helps split side-by-side floor plans."""
    geometry = [r for r in records if r.bbox_mm is not None and r.role not in {
        "annotation", "dimension_annotation", "sheet_border_or_title", "furniture_symbol"
    }]
    if not geometry:
        return []
    n = len(geometry)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    order = sorted(range(n), key=lambda index: geometry[index].bbox_mm[0])
    active: list[int] = []
    for index in order:
        current = geometry[index].bbox_mm
        active = [
            j for j in active
            if geometry[j].bbox_mm[2] >= current[0]-gap_mm
        ]
        for j in active:
            other = geometry[j].bbox_mm
            y_gap = max(other[1]-current[3], current[1]-other[3], 0.0)
            if y_gap <= gap_mm:
                union(index, j)
        active.append(index)

    groups: dict[int, list[EntityRecord]] = defaultdict(list)
    for i, record in enumerate(geometry):
        groups[find(i)].append(record)
    results = []
    for items in groups.values():
        bounds = (
            min(item.bbox_mm[0] for item in items),
            min(item.bbox_mm[1] for item in items),
            max(item.bbox_mm[2] for item in items),
            max(item.bbox_mm[3] for item in items),
        )
        results.append({"bounds_mm": bounds, "entities": items})
    return sorted(results, key=lambda item: (item["bounds_mm"][0], item["bounds_mm"][1]))


def _layer_inventory(records: list[EntityRecord]) -> dict[str, Any]:
    entity_counts = Counter(record.entity_type for record in records)
    layer_counts = Counter(record.layer for record in records)
    role_counts = Counter(record.role for record in records)
    return {
        "entity_type_counts": dict(sorted(entity_counts.items())),
        "layer_entity_counts": dict(sorted(layer_counts.items())),
        "candidate_role_entity_counts": dict(sorted(role_counts.items())),
    }


def _view_record(
    title: ViewTitle,
    clusters: list[dict[str, Any]],
    records: list[EntityRecord],
    texts: list[TextRecord],
) -> dict[str, Any]:
    if clusters:
        cluster = min(
            clusters,
            key=lambda item: _distance_to_bbox(title.x_mm, title.y_mm, item["bounds_mm"]),
        )
        bounds = cluster["bounds_mm"]
        span = max(bounds[2]-bounds[0], bounds[3]-bounds[1])
        margin = max(2500.0, span * 0.55)
        attached = [
            record for record in records
            if record.bbox_mm is not None and
            _distance_to_bbox(
                (record.bbox_mm[0]+record.bbox_mm[2])/2,
                (record.bbox_mm[1]+record.bbox_mm[3])/2,
                bounds,
            ) <= margin
        ]
        nearby_text = [
            item for item in texts
            if _distance_to_bbox(item.x_mm, item.y_mm, bounds) <= margin
        ]
        region = list(bounds)
    else:
        attached = records
        nearby_text = texts
        region = None

    grid = _grid_labels(nearby_text, tuple(region) if region else None)
    room_labels = []
    for item in nearby_text:
        text = item.text.strip()
        upper = text.upper()
        if (
            item.layer.upper() in {"A-TEXT", "A-AREA", "A-ROOM", "A-FLOR"}
            and len(text) > 2
            and upper not in _ROOM_EXCLUSIONS
            and not re.fullmatch(r"[A-F]|[1-5]", upper)
            and not re.fullmatch(r"\d+(?:\.\d+)?\s*(?:M²|M2|MM|M)?", upper)
        ):
            if not any(token in upper for token in (
                "PLAN", "ELEVATION", "SECTION", "SCALE", "SHEET", "LICENSE", "NOTES",
                "RIDGE", "EAVES", "±0.000", "+3.300", "+6.600",
            )):
                room_labels.append({
                    "text": text,
                    "source_entity_handle": item.handle,
                    "source_layer": item.layer,
                })

    roles = Counter(record.role for record in attached)
    explicit_structural_columns = roles.get("structural_column_candidate", 0)
    explicit_structural_beams = roles.get("structural_beam_candidate", 0)
    explicit_structural_walls = roles.get("structural_wall_candidate", 0)
    explicit_structural_slabs = roles.get("structural_slab_candidate", 0)
    wall_candidates = roles.get("architectural_wall_candidate", 0)
    window_candidates = roles.get("window_or_glazing_candidate", 0)
    door_candidates = roles.get("door_opening_candidate", 0)
    return {
        "title": title.title,
        "view_type": title.view_type,
        "storey": title.storey,
        "title_entity_handle": title.handle,
        "view_bounds_mm": region,
        "grid": grid,
        "room_or_space_labels": room_labels,
        "candidate_geometry": {
            "architectural_wall_entities": wall_candidates,
            "wall_hatch_entities": roles.get("architectural_wall_hatch", 0),
            "door_layer_entities": door_candidates,
            "glazing_layer_entities": window_candidates,
            "furniture_entities": roles.get("furniture_symbol", 0),
            "architectural_floor_entities": roles.get("architectural_floor_extent_candidate", 0),
            "explicit_structural_column_entities": explicit_structural_columns,
            "explicit_structural_beam_entities": explicit_structural_beams,
            "explicit_structural_wall_entities": explicit_structural_walls,
            "explicit_structural_slab_entities": explicit_structural_slabs,
        },
        "member_mark_candidates": _member_mark_candidates(nearby_text, view_type=title.view_type),
        "interpretation_status": {
            "walls": "architectural_wall_candidates_not_structural_confirmation",
            "openings": "door_and_glazing_layer_candidates",
            "slab": (
                "structural_slab_layer_candidate_present"
                if explicit_structural_slabs else
                "architectural_floor_extent_only_structural_slab_unconfirmed"
            ),
            "columns": (
                "structural_column_layer_candidate_present_requires_review"
                if explicit_structural_columns else
                "no_explicit_structural_column_layer_found"
            ),
            "beams": (
                "structural_beam_layer_candidate_present_requires_review"
                if explicit_structural_beams else
                "no_explicit_structural_beam_layer_found"
            ),
            "structural_walls": (
                "structural_wall_layer_candidate_present_requires_review"
                if explicit_structural_walls else
                "not_confirmed_from_architectural_drawing"
            ),
            "supports": "not_assessed_without_structural_support_or_foundation_information",
        },
        "attached_geometry_entity_count": len(attached),
        "candidate_entities": [
            {
                "source_entity_handle": item.handle,
                "source_instance_handle": item.source_instance_handle,
                "entity_type": item.entity_type,
                "source_layer": item.layer,
                "candidate_role": item.role,
                "bounds_mm": list(item.bbox_mm) if item.bbox_mm else None,
                "position_mm": list(item.position_mm) if item.position_mm else None,
                "block_name": item.block_name,
                "text": item.text,
            }
            for item in attached
            if item.role in {
                "grid_axis_geometry", "architectural_wall_candidate",
                "architectural_wall_hatch", "door_opening_candidate",
                "window_or_glazing_candidate", "architectural_floor_extent_candidate",
                "structural_column_candidate", "structural_beam_candidate",
                "structural_wall_candidate", "structural_slab_candidate",
                "reinforcement_bar_geometry", "foundation_element_candidate",
            }
        ],
        "source_evidence": {
            "grid_label_count": len(grid["letter_axes"])+len(grid["number_axes"]),
            "room_label_count": len(room_labels),
        },
    }


def inspect_architecture_dxf(
    path: str | Path,
    *,
    project_group: str | None = None,
    unit_scale_to_mm: float | None = None,
) -> dict[str, Any]:
    """Inspect one editable DXF sheet and return a traceable architectural model draft."""
    source = Path(path)
    if not source.is_file():
        raise ArchitectureDrawingError(f"Drawing does not exist: {source}")
    if source.suffix.lower() != ".dxf":
        raise ArchitectureDrawingError("This first CAD recogniser currently accepts DXF only.")
    try:
        import ezdxf
        from ezdxf import bbox as ezbbox
    except ImportError as exc:
        raise ArchitectureDrawingError(
            "DXF semantic intake is optional. Install ASTER with: pip install -e '.[cad]'"
        ) from exc

    try:
        document = ezdxf.readfile(source)
    except Exception as exc:
        raise ArchitectureDrawingError(f"Could not read DXF: {exc}") from exc

    modelspace = document.modelspace()
    units_code = int(document.header.get("$INSUNITS", 0) or 0)
    if unit_scale_to_mm is None:
        try:
            from .dxf_io import INSUNITS_TO_MM
            scale_to_mm = INSUNITS_TO_MM.get(units_code)
        except Exception:
            scale_to_mm = None
    else:
        scale_to_mm = float(unit_scale_to_mm)
    if scale_to_mm is None or scale_to_mm <= 0:
        raise ArchitectureDrawingError(
            "DXF units are unitless/unsupported; provide unit_scale_to_mm explicitly"
        )

    records: list[EntityRecord] = []
    visible_entities = list(_iter_visible_entities(modelspace))
    texts = [
        TextRecord(
            handle=item.handle,
            layer=item.layer,
            text=item.text,
            x_mm=item.x_mm * scale_to_mm,
            y_mm=item.y_mm * scale_to_mm,
            source_instance_handle=item.source_instance_handle,
            source_layout=item.source_layout,
        )
        for item in _read_text_records(visible_entities, source_layout="Model")
    ]
    # CAD sheets often store schedules, notes and title blocks in paper-space
    # layouts while the floor-plan geometry itself lives in modelspace. Read
    # every non-Model layout for text evidence; keep the layout provenance so
    # paper annotations do not become model geometry or structural members.
    paper_layout_names = []
    try:
        paper_layout_names = [
            name for name in document.layouts.names()
            if str(name).casefold() not in {"model", "*model_space"}
        ]
    except Exception:
        paper_layout_names = []
    for layout_name in paper_layout_names:
        try:
            paper_layout = document.layouts.get(layout_name)
            paper_visible_entities = list(_iter_visible_entities(paper_layout))
            texts.extend(
                TextRecord(
                    handle=item.handle,
                    layer=item.layer,
                    text=item.text,
                    x_mm=item.x_mm * scale_to_mm,
                    y_mm=item.y_mm * scale_to_mm,
                    source_instance_handle=item.source_instance_handle,
                    source_layout=str(layout_name),
                )
                for item in _read_text_records(
                    paper_visible_entities,
                    source_layout=str(layout_name),
                )
            )
        except Exception:
            continue
    for entity, source_instance_handle in visible_entities:
        kind = entity.dxftype()
        layer = str(entity.dxf.get("layer", "0"))
        role = _layer_role(layer)
        bounds = _bbox_for(entity, ezbbox)
        position = _entity_position(entity)
        text = _entity_text(entity)
        block_name = str(entity.dxf.get("name", "")) if kind == "INSERT" else None
        if bounds is not None:
            bounds = tuple(value*scale_to_mm for value in bounds)
        if position is not None:
            position = (position[0]*scale_to_mm, position[1]*scale_to_mm)
        records.append(EntityRecord(
            handle=str(entity.dxf.get("handle", "")),
            entity_type=kind,
            layer=layer,
            role=role,
            bbox_mm=bounds,
            text=text,
            position_mm=position,
            block_name=block_name,
            source_instance_handle=source_instance_handle,
        ))

    schedule_tables = _extract_schedule_tables(texts)
    clusters = _clusters(records)
    raw_titles = _view_titles(texts)
    # Modelspace and paper-space can both contain the same view title. Assign
    # titles to their nearest geometric cluster, then collapse duplicate labels
    # for that same cluster. Two side-by-side plans remain separate because
    # they belong to different clusters.
    chosen_titles: dict[tuple[str, str, str | None, int | None], tuple[float, ViewTitle]] = {}
    for title in raw_titles:
        if clusters:
            distances = [
                _distance_to_bbox(title.x_mm, title.y_mm, cluster["bounds_mm"])
                for cluster in clusters
            ]
            cluster_index = min(range(len(distances)), key=lambda index: distances[index])
            distance = distances[cluster_index]
        else:
            cluster_index = None
            distance = 0.0
        key = (title.view_type, title.title.upper(), title.storey, cluster_index)
        if key not in chosen_titles or distance < chosen_titles[key][0]:
            chosen_titles[key] = (distance, title)
    titles = [value[1] for value in chosen_titles.values()]
    views = [
        _view_record(title, clusters, records, texts)
        for title in titles
    ]
    elevation_markers = _elevation_markers(texts)
    layers = _layer_inventory(records)
    all_roles = Counter(record.role for record in records)
    floor_levels = sorted(
        {view["storey"] for view in views if view["view_type"] == "floor_plan" and view["storey"]},
        key=lambda name: _LEVEL_ORDER.get(name, 999),
    )
    if not titles:
        warnings = [
            "No explicit view title was identified. ASTER has not guessed the drawing type or storey."
        ]
    else:
        warnings = []
    if not any(view["view_type"] == "floor_plan" for view in views):
        warnings.append("No explicitly labelled floor-plan view was identified.")
    if not any(view["view_type"] in {"elevation", "section"} for view in views):
        warnings.append("No elevation or section view was identified; storey elevations may be incomplete.")
    if all_roles.get("structural_column_candidate", 0) == 0:
        warnings.append("No explicit structural column layer was found; architectural supports/posts must not be counted as designed columns.")
    if all_roles.get("structural_beam_candidate", 0) == 0:
        warnings.append("No explicit structural beam layer was found.")
    if all_roles.get("structural_wall_candidate", 0) == 0:
        warnings.append("No explicit structural wall/core layer was found; architectural wall lines are not structural wall confirmation.")
    return {
        "schema_id": SCHEMA_ID,
        "project_group": project_group,
        "source_file": source.name,
        "source_path": str(source),
        "source_sha256": _sha256(source),
        "file_format": "DXF",
        "source_units_code": units_code,
        "unit_scale_to_mm": scale_to_mm,
        "modelspace_entity_count": len(list(modelspace)),
        "expanded_visible_entity_count": len(records),
        "view_title_count": len(titles),
        "text_record_count": len(texts),
        "text_samples": [
            {
                "text": item.text,
                "layer": item.layer,
                "position_mm": [item.x_mm, item.y_mm],
                "source_entity_handle": item.handle,
                "source_instance_handle": item.source_instance_handle,
                "source_layout": item.source_layout,
            }
            for item in texts[:100]
        ],
        "view_count": len(views),
        "candidate_floor_plan_count": len(floor_levels),
        "detected_floor_levels": floor_levels,
        "views": views,
        "schedule_tables": schedule_tables,
        "schedule_table_count": len(schedule_tables),
        "schedule_text_evidence": [
            {
                "text": item.text,
                "x_mm": item.x_mm,
                "y_mm": item.y_mm,
                "source_entity_handle": item.handle,
                "source_layer": item.layer,
                "source_layout": item.source_layout,
            }
            for item in texts
            if re.search(
                r"SCHEDULE|\bMARK\b|\bLAYER\b|MAIN BARS|STIRRUPS|BOTTOM BARS",
                item.text,
                re.I,
            )
        ],
        "member_mark_candidates": [
            candidate
            for view in views
            for candidate in view["member_mark_candidates"]
        ],
        "elevation_markers": elevation_markers,
        "layer_and_entity_inventory": layers,
        "warnings": warnings,
        "structural_readiness": {
            "normalized_structural_model_created": False,
            "requires_structural_drawing_or_engineer_confirmation": True,
            "design_ready": False,
            "reason": "This module reads architectural CAD evidence. It does not assume architectural posts or walls are structural members."
        },
    }


def inspect_architecture_project(
    sheet_paths: Iterable[str | Path],
    *,
    project_group: str,
    unit_scale_to_mm: float | None = None,
) -> dict[str, Any]:
    """Read multiple sheets belonging to one documented building project."""
    paths = list(sheet_paths)
    if not paths:
        raise ArchitectureDrawingError("At least one project drawing sheet is required.")
    reports = [
        inspect_architecture_dxf(
            path, project_group=project_group, unit_scale_to_mm=unit_scale_to_mm
        )
        for path in paths
    ]
    floors = sorted(
        {level for report in reports for level in report["detected_floor_levels"]},
        key=lambda name: _LEVEL_ORDER.get(name, 999),
    )
    markers = [marker for report in reports for marker in report["elevation_markers"]]
    structural_view_types = {
        "foundation_plan", "column_layout", "beam_layout",
        "slab_reinforcement_plan", "roof_slab_plan", "structural_details",
    }
    observed_view_types = {
        view["view_type"] for report in reports for view in report["views"]
    }
    has_structural_views = bool(observed_view_types & structural_view_types)
    has_architectural_views = bool(observed_view_types & {
        "floor_plan", "roof_plan", "elevation", "section"
    })
    source_discipline_candidate = (
        "mixed_architectural_and_structural_drawing_set"
        if has_structural_views and has_architectural_views else
        "structural_drawing_set" if has_structural_views else
        "architectural_drawing_set"
    )
    marker_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for marker in markers:
        marker_groups[marker["name"]].append(marker)
    conflicts = []
    for name, values in marker_groups.items():
        sorted_values = sorted(item["elevation_m"] for item in values)
        value_groups: list[list[float]] = []
        for value in sorted_values:
            if not value_groups or value-value_groups[-1][-1] > 0.01:
                value_groups.append([value])
            else:
                value_groups[-1].append(value)
        # Keep a source-observed endpoint as the representative for a
        # tolerance group, while preserving every underlying raw text marker
        # in the report's source list. This only collapses sub-centimetre
        # rounding noise; material cross-sheet differences remain conflicts.
        unique_values = sorted(round(max(group), 3) for group in value_groups)
        if len(unique_values) > 1 and max(unique_values)-min(unique_values) > 0.01:
            conflicts.append({
                "marker": name,
                "values_m": unique_values,
                "difference_m": round(max(unique_values)-min(unique_values), 4),
                "sources": [
                    {"source_file": report["source_file"], "raw_text": marker["raw_text"]}
                    for report in reports for marker in report["elevation_markers"]
                    if marker["name"] == name
                ],
                "status": "conflicting_drawing_evidence_requires_review",
            })
    view_summaries = [
        {
            "source_file": report["source_file"],
            "source_sha256": report["source_sha256"],
            "view_type": view["view_type"],
            "title": view["title"],
            "storey": view["storey"],
        }
        for report in reports for view in report["views"]
    ]
    return {
        "schema_id": PROJECT_SCHEMA_ID,
        "project_group": project_group,
        "source_sheet_count": len(reports),
        "above_ground_floor_levels_detected": floors,
        "above_ground_storey_count_candidate": len(floors),
        "views": view_summaries,
        "observed_view_types": sorted(observed_view_types),
        "source_discipline_candidate": source_discipline_candidate,
        "schedule_table_count": sum(report["schedule_table_count"] for report in reports),
        "schedule_tables": [
            {
                "source_file": report["source_file"],
                **schedule,
            }
            for report in reports for schedule in report["schedule_tables"]
        ],
        "member_mark_candidates": [
            {
                "source_file": report["source_file"],
                **candidate,
            }
            for report in reports for view in report["views"]
            for candidate in view["member_mark_candidates"]
        ],
        "elevation_markers": markers,
        "elevation_conflicts": conflicts,
        "per_sheet_reports": reports,
        "structural_readiness": {
            "normalized_structural_model_created": False,
            "column_inventory": (
                "structural_member_mark_candidates_and_schedule_text_extracted_requires_engineer_review"
                if has_structural_views else
                "not_created_architectural_layers_do_not_confirm_structural_columns"
            ),
            "beam_inventory": (
                "structural_beam_mark_candidates_and_schedule_text_extracted_requires_engineer_review"
                if has_structural_views else
                "not_created_structural_beam_drawings_or_verified_frame_model_required"
            ),
            "slab_design": (
                "slab_reinforcement_annotations_extracted_not_reanalysed_or_design_verified"
                if has_structural_views else
                "not_created_architectural_floor_plans_do_not_provide_slab_design"
            ),
            "structural_wall_inventory": (
                "structural_wall_evidence_may_be_present_but_requires_member_level_review"
                if has_structural_views else
                "not_created_requires_structural_wall_core_confirmation"
            ),
            "support_conditions": "not_created_requires_structural_and_geotechnical_evidence",
            "status": (
                "structural_drawing_evidence_indexed_not_design_ready_requires_engineer_review"
                if has_structural_views else
                "architectural_interpretation_only_structural_design_blocked_pending_structural_evidence"
            ),
        },
        "warnings": [
            "A floor plan is not a structural design drawing.",
            "Room walls, external walls and porch posts are architectural candidates until structurally classified.",
            "An opening in an architectural wall does not establish the wall's structural function.",
            "Elevation conflicts must be resolved from the original project source before frame or member design.",
            "This report is not a structural analysis, code check, BIM model or construction approval.",
        ],
    }


def report_to_dict(report: Mapping[str, Any]) -> dict[str, Any]:
    """Make a report a plain JSON-safe dictionary."""
    return dict(report)
