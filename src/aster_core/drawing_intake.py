"""Source-aware intake and first-pass indexing for multi-page building drawing PDFs.

This module deliberately does not design or certify a structure. It extracts
searchable PDF text, classifies sheet intent with transparent evidence cues,
renders optional page previews, and reports missing drawing-set coverage.
Scanned pages remain unknown until a human or a separately validated vision/OCR
pipeline reviews them.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
import re
from typing import Any


class DrawingIntakeError(ValueError):
    """Raised when a drawing file cannot be safely inspected."""


@dataclass(frozen=True)
class DrawingPage:
    page_number: int
    title: str
    discipline: str
    sheet_kind: str
    level: str | None
    confidence: str
    evidence: tuple[str, ...]
    text_characters: int
    needs_visual_review: bool
    preview_path: str | None = None


@dataclass(frozen=True)
class DrawingSetReport:
    source_path: str
    source_sha256: str
    page_count: int
    pages: tuple[DrawingPage, ...]
    storey_levels_detected: tuple[str, ...]
    above_ground_storey_count: int | None
    building_form: str
    has_roof_plan: bool
    has_architectural_plans: bool
    has_structural_plans: bool
    coverage_gaps: tuple[str, ...]
    warnings: tuple[str, ...]
    engineering_boundary: str = (
        "This is a document-indexing result, not a structural design, safety "
        "assessment, code-compliance decision, service-life prediction or "
        "construction approval."
    )


_LEVEL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("basement", re.compile(r"\b(?:basement|sub\s*basement|lower\s+ground)\b", re.I)),
    ("ground", re.compile(r"\b(?:ground(?:\s+(?:floor|level))?|gf(?:\s+plan)?)\b|\blevel\s*0?0\b", re.I)),
    ("mezzanine", re.compile(r"\b(?:mezzanine|mezz)\b", re.I)),
    ("first", re.compile(r"\b(?:first\s+floor|1st\s+floor|level\s*0?1|1st\s+level|upper\s+ground)\b", re.I)),
    ("second", re.compile(r"\b(?:second\s+floor|2nd\s+floor|level\s*0?2|2nd\s+level)\b", re.I)),
    ("third", re.compile(r"\b(?:third\s+floor|3rd\s+floor|level\s*0?3|3rd\s+level)\b", re.I)),
    ("fourth", re.compile(r"\b(?:fourth\s+floor|4th\s+floor|level\s*0?4|4th\s+level)\b", re.I)),
    ("fifth", re.compile(r"\b(?:fifth\s+floor|5th\s+floor|level\s*0?5|5th\s+level)\b", re.I)),
    ("sixth", re.compile(r"\b(?:sixth\s+floor|6th\s+floor|level\s*0?6|6th\s+level)\b", re.I)),
    ("seventh", re.compile(r"\b(?:seventh\s+floor|7th\s+floor|level\s*0?7|7th\s+level)\b", re.I)),
    ("eighth", re.compile(r"\b(?:eighth\s+floor|8th\s+floor|level\s*0?8|8th\s+level)\b", re.I)),
    ("ninth", re.compile(r"\b(?:ninth\s+floor|9th\s+floor|level\s*0?9|9th\s+level)\b", re.I)),
    ("tenth", re.compile(r"\b(?:tenth\s+floor|10th\s+floor|level\s*10|10th\s+level)\b", re.I)),
    ("roof", re.compile(r"\b(?:roof\s+(?:floor|level|plan|framing)|roofing\s+plan)\b", re.I)),
)

_ABOVE_GROUND = {
    "ground", "mezzanine", "first", "second", "third", "fourth",
    "fifth", "sixth", "seventh", "eighth", "ninth", "tenth",
}

_DISCIPLINE_CUES = {
    "architectural": (
        "architectural", "floor plan", "room", "door schedule",
        "window schedule", "finish schedule", "elevation", "reflected ceiling",
    ),
    "structural": (
        "structural", "foundation", "footing", "column", "beam",
        "reinforcement", "rebar", "slab design", "pile cap", "roof framing",
        "steel connection", "base plate", "bar bending",
    ),
    "civil": ("site grading", "road layout", "stormwater", "drainage layout"),
    "mep": ("mechanical", "electrical", "plumbing", "hvac", "fire protection"),
}

_SHEET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("foundation_plan", re.compile(r"\b(?:foundation|footing|pile\s*cap|piling)\b.{0,70}\b(?:plan|layout|setting\s*out)\b|\b(?:plan|layout)\b.{0,70}\b(?:foundation|footing|pile\s*cap|piling)\b", re.I | re.S)),
    ("column_plan", re.compile(r"\bcolumns?\b.{0,70}\b(?:plan|layout|grid|setting\s*out)\b|\b(?:plan|layout)\b.{0,70}\bcolumns?\b", re.I | re.S)),
    ("beam_plan", re.compile(r"\bbeams?\b.{0,70}\b(?:plan|layout|framing)\b|\b(?:plan|layout|framing)\b.{0,70}\bbeams?\b", re.I | re.S)),
    ("slab_plan", re.compile(r"\bslabs?\b.{0,70}\b(?:plan|layout|reinforcement)\b|\b(?:plan|layout)\b.{0,70}\bslabs?\b", re.I | re.S)),
    ("roof_plan", re.compile(r"\b(?:roof|roofing)\s+(?:plan|layout|framing)\b", re.I)),
    ("reinforcement_detail", re.compile(r"\b(?:reinforcement|reinforcing|rebar|bar\s+bending)\b.{0,80}\b(?:detail|schedule|section|typical)\b", re.I | re.S)),
    ("floor_plan", re.compile(r"\b(?:floor\s+plan|plan\s+of\s+(?:ground|first|second|third)\s+floor|ground\s+floor\s+layout)\b", re.I)),
    ("elevation", re.compile(r"\b(?:front|rear|side|north|south|east|west)?\s*elevation\b", re.I)),
    ("section", re.compile(r"\b(?:building\s+)?section\s*(?:[a-z0-9-]+)?\b", re.I)),
    ("schedule", re.compile(r"\b(?:door|window|column|beam|reinforcement|steel|bar)\s+schedule\b", re.I)),
    ("general_notes", re.compile(r"\b(?:general\s+structural\s+notes|structural\s+general\s+notes|architectural\s+general\s+notes)\b", re.I)),
    ("detail", re.compile(r"\b(?:typical\s+details|connection\s+details|construction\s+details|details\s+and\s+sections)\b", re.I)),
)

_LEVEL_ORDER = {name: index for index, name in enumerate(
    ("basement", "ground", "mezzanine", "first", "second", "third",
     "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")
)}


def detect_level(text: str) -> str | None:
    """Return an explicitly labelled level; never infer a level from page order."""
    found = [(pattern.search(text).start(), label) for label, pattern in _LEVEL_PATTERNS if pattern.search(text)]
    if not found:
        return None
    return min(found)[1]


def classify_page_text(text: str) -> DrawingPage:
    """Classify a page from extracted text and retain the cues that caused it."""
    clean = re.sub(r"\s+", " ", text or "").strip()
    lower = clean.casefold()
    title = next((line.strip()[:180] for line in (text or "").splitlines() if line.strip()), "")
    discipline_scores = {
        discipline: sum(1 for cue in cues if cue in lower)
        for discipline, cues in _DISCIPLINE_CUES.items()
    }
    ranked = sorted(discipline_scores.items(), key=lambda item: item[1], reverse=True)
    discipline = ranked[0][0] if ranked and ranked[0][1] > 0 else "unknown"
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        discipline = "mixed_or_unknown"

    sheet_kind = "unknown"
    evidence: list[str] = []
    for kind, pattern in _SHEET_PATTERNS:
        if pattern.search(clean):
            sheet_kind = kind
            evidence.append(f"sheet cue: {kind}")
            break

    level = detect_level(clean)
    if level:
        evidence.append(f"explicit level label: {level}")
    for discipline_name, score in discipline_scores.items():
        if score:
            evidence.append(f"{discipline_name} terminology matches: {score}")

    if not clean:
        confidence = "low"
    elif sheet_kind != "unknown" and discipline not in {"unknown", "mixed_or_unknown"}:
        confidence = "high"
    elif sheet_kind != "unknown" or discipline != "unknown":
        confidence = "medium"
    else:
        confidence = "low"

    return DrawingPage(
        page_number=0,
        title=title,
        discipline=discipline,
        sheet_kind=sheet_kind,
        level=level,
        confidence=confidence,
        evidence=tuple(evidence),
        text_characters=len(clean),
        needs_visual_review=(len(clean) < 40 or confidence == "low" or sheet_kind == "unknown"),
    )


def infer_building_form(storey_levels: tuple[str, ...], has_roof_plan: bool) -> tuple[int | None, str]:
    """Infer a cautious candidate label from explicit plan-level evidence only."""
    levels = tuple(sorted(
        {level for level in storey_levels if level in _ABOVE_GROUND},
        key=lambda level: _LEVEL_ORDER[level],
    ))
    if len(levels) >= 2:
        return len(levels), "multi_storey_candidate"
    if len(levels) == 1:
        if levels[0] == "ground" and has_roof_plan:
            return 1, "bungalow_candidate"
        return 1, "single_storey_candidate"
    return None, "undetermined"


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_pdf(
    path: str | Path,
    *,
    render_dir: str | Path | None = None,
    dpi: int = 144,
    max_pages: int = 500,
) -> DrawingSetReport:
    """Index a PDF set, optionally rendering every page to a PNG preview.

    Install the optional drawings extra (PyMuPDF) to enable PDF processing.
    No OCR is attempted. A page with no extractable text is marked for visual
    review rather than being silently classified from its neighbours.
    """
    source = Path(path)
    if not source.is_file():
        raise DrawingIntakeError(f"Drawing file does not exist: {source}")
    if source.suffix.casefold() != ".pdf":
        raise DrawingIntakeError("This intake function accepts PDF files only; use the existing DXF importer for supported DXF files.")
    if dpi < 36 or dpi > 600:
        raise DrawingIntakeError("dpi must be between 36 and 600.")
    try:
        import pymupdf as fitz  # PyMuPDF 2.x public import
    except ImportError:
        try:
            import fitz  # Backward-compatible PyMuPDF 1.x import
        except ImportError as exc:
            raise DrawingIntakeError("PDF support is optional. Install ASTER with: pip install -e '.[drawings]'") from exc

    previews = Path(render_dir) if render_dir is not None else None
    if previews is not None:
        previews.mkdir(parents=True, exist_ok=True)

    try:
        document = fitz.open(source)
    except Exception as exc:
        raise DrawingIntakeError(f"Could not open PDF: {exc}") from exc

    try:
        if getattr(document, "needs_pass", False):
            raise DrawingIntakeError("PDF is password-protected; provide an authorised unlocked copy.")
        if len(document) == 0:
            raise DrawingIntakeError("PDF contains no pages.")
        if len(document) > max_pages:
            raise DrawingIntakeError(f"PDF has {len(document)} pages; configured safety limit is {max_pages}.")

        pages: list[DrawingPage] = []
        warnings: list[str] = []
        for index, page in enumerate(document):
            text = page.get_text("text") or ""
            classified = classify_page_text(text)
            preview_path = None
            if previews is not None:
                target = previews / f"{source.stem}_page_{index + 1:03d}.png"
                pixmap = page.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72), alpha=False)
                pixmap.save(target)
                preview_path = str(target)
            pages.append(DrawingPage(
                page_number=index + 1,
                title=classified.title,
                discipline=classified.discipline,
                sheet_kind=classified.sheet_kind,
                level=classified.level,
                confidence=classified.confidence,
                evidence=classified.evidence,
                text_characters=classified.text_characters,
                needs_visual_review=classified.needs_visual_review,
                preview_path=preview_path,
            ))
            if classified.text_characters < 40:
                warnings.append(
                    f"Page {index + 1} has little or no extractable text; review its rendered image. OCR is not performed."
                )
        detected_levels = tuple(sorted(
            {page.level for page in pages if page.level and page.sheet_kind not in {"roof_plan", "foundation_plan"}},
            key=lambda level: _LEVEL_ORDER.get(level, 999),
        ))
        roof = any(page.sheet_kind == "roof_plan" for page in pages)
        floor_plans = any(page.sheet_kind == "floor_plan" for page in pages)
        structural_kinds = {
            "foundation_plan", "column_plan", "beam_plan", "slab_plan",
            "reinforcement_detail", "general_notes",
        }
        structural = any(
            page.discipline == "structural" or page.sheet_kind in structural_kinds
            for page in pages
        )
        count, form = infer_building_form(detected_levels, roof)

        gaps: list[str] = []
        if not floor_plans:
            gaps.append("No architectural floor-plan sheet was confidently identified from searchable text.")
        if not structural:
            gaps.append("No structural sheet was confidently identified; a structural drawing set may be absent or image-only.")
        if count == 1 and not roof:
            gaps.append("A single above-ground level is suggested, but no roof plan was identified; do not label this a bungalow yet.")
        if not any(page.sheet_kind == "foundation_plan" for page in pages):
            gaps.append("No foundation/footing/pile-cap plan was identified.")
        if not any(page.sheet_kind in {"column_plan", "beam_plan"} for page in pages):
            gaps.append("No column or beam framing plan was identified.")
        if not any(page.sheet_kind in {"slab_plan", "reinforcement_detail"} for page in pages):
            gaps.append("No slab or reinforcement drawing was identified.")
        if any(page.needs_visual_review for page in pages):
            warnings.append("At least one page needs human visual review; text extraction alone is incomplete.")

        return DrawingSetReport(
            source_path=str(source),
            source_sha256=_sha256_file(source),
            page_count=len(pages),
            pages=tuple(pages),
            storey_levels_detected=detected_levels,
            above_ground_storey_count=count,
            building_form=form,
            has_roof_plan=roof,
            has_architectural_plans=floor_plans,
            has_structural_plans=structural,
            coverage_gaps=tuple(gaps),
            warnings=tuple(dict.fromkeys(warnings)),
        )
    finally:
        document.close()


def compare_drawing_sets(
    architectural: DrawingSetReport,
    structural: DrawingSetReport,
) -> dict[str, Any]:
    """Compare explicitly labelled floor-level coverage across two drawing sets."""
    arch_levels = {
        page.level for page in architectural.pages
        if page.level in _ABOVE_GROUND and page.sheet_kind in {"floor_plan", "roof_plan"}
    }
    struct_levels = {
        page.level for page in structural.pages
        if page.level in _ABOVE_GROUND and page.sheet_kind in {
            "foundation_plan", "column_plan", "beam_plan", "slab_plan", "reinforcement_detail"
        }
    }
    unmatched_arch = sorted(arch_levels - struct_levels, key=lambda x: _LEVEL_ORDER[x])
    unmatched_struct = sorted(struct_levels - arch_levels, key=lambda x: _LEVEL_ORDER[x])
    warnings = []
    if not arch_levels:
        warnings.append("Architectural set has no explicitly labelled above-ground floor plan to compare.")
    if not struct_levels:
        warnings.append("Structural set has no explicitly labelled above-ground framing/floor plan to compare.")
    if unmatched_arch:
        warnings.append("Architectural levels without a matching explicitly labelled structural plan: " + ", ".join(unmatched_arch))
    if unmatched_struct:
        warnings.append("Structural levels not found in architectural floor-plan labels: " + ", ".join(unmatched_struct))
    return {
        "architectural_source_sha256": architectural.source_sha256,
        "structural_source_sha256": structural.source_sha256,
        "architectural_levels": sorted(arch_levels, key=lambda x: _LEVEL_ORDER[x]),
        "structural_levels": sorted(struct_levels, key=lambda x: _LEVEL_ORDER[x]),
        "architectural_levels_without_structural_match": unmatched_arch,
        "structural_levels_without_architectural_match": unmatched_struct,
        "warnings": warnings,
        "status": "requires_engineer_review" if warnings or unmatched_arch or unmatched_struct else "coverage_labels_match_review_still_required",
        "boundary": "Matching level labels do not prove geometric alignment, member adequacy, load-path continuity, code compliance or safe design.",
    }


def report_to_dict(report: DrawingSetReport) -> dict[str, Any]:
    """Return a JSON-serialisable report."""
    return asdict(report)
