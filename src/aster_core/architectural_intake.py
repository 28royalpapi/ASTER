"""Evidence-preserving architectural drawing intake for ASTER.

This module indexes CAD/PDF sheets and proposes sheet/floor classifications.
It deliberately does not claim that architectural symbols are structural members.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
import re
from typing import Any


FLOOR_PATTERNS = [
    ("basement", re.compile(r"\\b(basement|cellar|lower ground)\\b", re.I)),
    ("ground", re.compile(r"\\b(ground floor|ground level|gf|g\\.?f\\.?)\\b", re.I)),
    ("mezzanine", re.compile(r"\\b(mezzanine|mezz)\\b", re.I)),
    ("first", re.compile(r"\\b(first floor|1st floor|upper ground|level 1|ff)\\b", re.I)),
    ("second", re.compile(r"\\b(second floor|2nd floor|level 2|sf)\\b", re.I)),
    ("third", re.compile(r"\\b(third floor|3rd floor|level 3)\\b", re.I)),
    ("roof", re.compile(r"\\b(roof plan|roof level|roof)\\b", re.I)),
]
VIEW_PATTERNS = [
    ("floor_plan", re.compile(r"\\b(floor plan|floor layout|plan view|ground floor|first floor)\\b", re.I)),
    ("elevation", re.compile(r"\\b(elevation|front view|side view|rear view)\\b", re.I)),
    ("section", re.compile(r"\\b(section|sectional|cut[ -]?section)\\b", re.I)),
    ("roof_plan", re.compile(r"\\b(roof plan|roof layout)\\b", re.I)),
    ("foundation_plan", re.compile(r"\\b(foundation|footing|pile cap)\\b", re.I)),
    ("structural_plan", re.compile(r"\\b(column layout|beam layout|framing plan|slab reinforcement)\\b", re.I)),
]
STRUCTURAL_CANDIDATE_TERMS = {
    "column": re.compile(r"\\b(column|col\\.?|rc\\s*col)\\b", re.I),
    "beam": re.compile(r"\\b(beam|b[0-9]+|lintel)\\b", re.I),
    "slab": re.compile(r"\\b(slab|floor plate|suspended floor)\\b", re.I),
    "structural_wall": re.compile(r"\\b(shear wall|core wall|structural wall)\\b", re.I),
    "opening": re.compile(r"\\b(door|window|opening|void|shaft)\\b", re.I),
    "grid": re.compile(r"\\b(grid|gridline|axis)\\b", re.I),
    "level": re.compile(r"\\b(level|elevation|datum|ffl|ssl)\\b", re.I),
}


@dataclass
class SheetEvidence:
    sheet_id: str
    source_path: str
    file_format: str
    extracted_text: list[str] = field(default_factory=list)
    layer_names: list[str] = field(default_factory=list)
    entity_counts: dict[str, int] = field(default_factory=dict)
    block_names: list[str] = field(default_factory=list)
    floor_candidates: list[str] = field(default_factory=list)
    view_candidates: list[str] = field(default_factory=list)
    element_term_evidence: dict[str, list[str]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def classify_text(text_items: list[str]) -> tuple[list[str], list[str], dict[str, list[str]]]:
    text = "\\n".join(x for x in text_items if x)
    floors = [name for name, pattern in FLOOR_PATTERNS if pattern.search(text)]
    views = [name for name, pattern in VIEW_PATTERNS if pattern.search(text)]
    evidence = {
        name: [m.group(0) for m in pattern.finditer(text)][:50]
        for name, pattern in STRUCTURAL_CANDIDATE_TERMS.items()
    }
    return floors, views, {k: v for k, v in evidence.items() if v}


def inspect_dxf(path: str | Path) -> SheetEvidence:
    """Extract source-authored DXF text, layers, blocks and entity counts."""
    path = Path(path)
    result = SheetEvidence(path.stem, str(path), path.suffix.lower().lstrip("."))
    try:
        import ezdxf
    except ImportError as exc:
        result.warnings.append("DXF inspection requires optional dependency ezdxf.")
        return result
    try:
        doc = ezdxf.readfile(path)
        msp = doc.modelspace()
        result.layer_names = sorted({e.dxf.layer for e in msp if e.dxf.hasattr("layer")})
        result.block_names = sorted(b.name for b in doc.blocks if not b.name.startswith("*"))
        for entity in msp:
            kind = entity.dxftype()
            result.entity_counts[kind] = result.entity_counts.get(kind, 0) + 1
            if kind in {"TEXT", "MTEXT", "ATTRIB", "ATTDEF"}:
                value = getattr(entity, "text", None)
                if value is None and kind == "MTEXT":
                    value = entity.text
                if value:
                    result.extracted_text.append(str(value).replace("\\P", " ").strip())
            elif kind == "INSERT":
                for attrib in getattr(entity, "attribs", []):
                    if attrib.dxf.hasattr("text"):
                        result.extracted_text.append(str(attrib.dxf.text).strip())
        result.floor_candidates, result.view_candidates, result.element_term_evidence = classify_text(result.extracted_text + result.layer_names + result.block_names)
        if not result.extracted_text:
            result.warnings.append("No readable text entities found; floor/view classification remains unresolved.")
    except Exception as exc:  # preserve failure as evidence; never fabricate an empty sheet
        result.warnings.append(f"DXF parse failed: {type(exc).__name__}: {exc}")
    return result


def group_sheets_into_floors(sheets: list[SheetEvidence]) -> dict[str, Any]:
    """Group only explicit floor-label evidence; ambiguous sheets stay unassigned."""
    floors: dict[str, list[str]] = {}
    unassigned: list[str] = []
    for sheet in sheets:
        if len(sheet.floor_candidates) == 1:
            floors.setdefault(sheet.floor_candidates[0], []).append(sheet.sheet_id)
        else:
            unassigned.append(sheet.sheet_id)
    ordered = [name for name, _ in FLOOR_PATTERNS if name in floors]
    return {
        "schema_id": "aster_architectural_floor_index_v1",
        "floor_order": ordered,
        "floors": [{"floor_id": name, "sheet_ids": floors[name]} for name in ordered],
        "unassigned_sheet_ids": unassigned,
        "status": "candidate_index_requires_review",
        "rule": "A sheet is assigned only when exactly one explicit floor label is found; page count and visual similarity are not storey evidence.",
    }


def build_intake_record(paths: list[str | Path]) -> dict[str, Any]:
    sheets = [inspect_dxf(path) for path in paths]
    return {
        "schema_id": "aster_architectural_intake_v1",
        "status": "evidence_extraction_not_structural_design",
        "sheets": [asdict(s) for s in sheets],
        "floor_index": group_sheets_into_floors(sheets),
        "structural_semantics_policy": {
            "architectural_drawing_can_support": ["candidate grid", "candidate storey labels", "candidate levels", "architectural walls", "doors", "windows", "openings", "stairs", "shafts", "dimensions and drawing annotations"],
            "requires_structural_drawing_or_engineer_confirmation": ["structural column identity and section", "beam identity and section", "slab thickness and reinforcement", "load-bearing or shear-wall status", "support and restraint conditions", "reinforcement grade and detailing"],
            "rule": "Never convert an architectural wall, line, hatch, furniture symbol or text token into a structural member without explicit evidence and review."
        },
    }
