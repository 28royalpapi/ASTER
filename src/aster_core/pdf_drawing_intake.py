"""Offline multi-page architectural PDF drawing intake.

This layer creates a page/sheet evidence manifest and per-page visual previews.
It deliberately does not claim to reconstruct BIM geometry from arbitrary PDF
pages. Vector/scanned drawing interpretation is a later, separately verified
perception stage.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence


class PdfDrawingIntakeError(ValueError):
    """Raised when an architectural PDF package cannot be inspected safely."""


@dataclass(frozen=True)
class TextClassification:
    page_type: str
    view_candidates: tuple[str, ...]
    floor_candidates: tuple[str, ...]
    facade_candidates: tuple[str, ...]
    sheet_number_candidates: tuple[str, ...]
    revision_candidates: tuple[str, ...]
    confidence: float
    evidence: tuple[str, ...]
    needs_human_confirmation: bool


@dataclass(frozen=True)
class PdfPageRecord:
    page_number: int
    page_id: str
    width_points: float | None
    height_points: float | None
    rotation_degrees: int | None
    page_orientation: str
    extracted_text_characters: int
    content_stream_bytes: int | None
    pdfium_text_object_count: int
    pdfium_path_object_count: int
    pdfium_image_object_count: int
    pdfium_other_object_count: int
    dominant_page_content: str
    vector_geometry_file: str | None
    vector_extraction_status: str
    vector_path_object_count: int
    vector_subpath_count: int
    vector_segment_count: int
    vector_vertex_count: int
    extracted_text_sha256: str
    extracted_text_preview: str
    page_type: str
    view_candidates: tuple[str, ...]
    floor_candidates: tuple[str, ...]
    facade_candidates: tuple[str, ...]
    sheet_number_candidates: tuple[str, ...]
    revision_candidates: tuple[str, ...]
    classification_confidence: float
    classification_evidence: tuple[str, ...]
    preview_image: str | None
    extraction_status: str
    render_status: str
    review_flags: tuple[str, ...]


@dataclass(frozen=True)
class PdfDrawingIntakeReport:
    schema_version: str
    source_file: str
    source_sha256: str
    page_count: int
    pages: tuple[PdfPageRecord, ...]
    storey_intake_status: str
    storey_candidates: tuple[str, ...]
    duplicate_sheet_numbers: tuple[str, ...]
    duplicate_page_texts: tuple[tuple[int, int], ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_FLOOR_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("basement", re.compile(r"\b(?:basement|lower ground|sub[- ]?basement|B\d)\b", re.I)),
    ("ground", re.compile(r"\b(?:ground floor|ground level|ground plan|G\s*/\s*F|GF|level 0|L0)\b", re.I)),
    ("first", re.compile(r"\b(?:first floor|1st floor|upper ground|FF|F\s*/\s*F|level 1|L1)\b", re.I)),
    ("second", re.compile(r"\b(?:second floor|2nd floor|SF|level 2|L2)\b", re.I)),
    ("third", re.compile(r"\b(?:third floor|3rd floor|level 3|L3)\b", re.I)),
    ("roof", re.compile(r"\b(?:roof plan|roof level|roof layout|roof)\b", re.I)),
)
_FACADE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("front", re.compile(r"\b(?:front|principal|main entrance)\s+elevation\b|\belevation\s+(?:front|01)\b", re.I)),
    ("rear", re.compile(r"\b(?:rear|back)\s+elevation\b|\belevation\s+(?:rear|02)\b", re.I)),
    ("left", re.compile(r"\b(?:left|side\s+1)\s+elevation\b|\belevation\s+(?:left|03)\b", re.I)),
    ("right", re.compile(r"\b(?:right|side\s+2)\s+elevation\b|\belevation\s+(?:right|04)\b", re.I)),
)
_SHEET_NUMBER_RE = re.compile(
    r"\b(?:A|AR|ARCH|S|ST|STR|C|M|E)[-_/ ]?\d{1,4}[A-Z]?\b", re.I
)
_REVISION_RE = re.compile(r"\bREV(?:ISION)?\s*[:.#-]?\s*([A-Z0-9]{1,3})\b", re.I)


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _unique(items: Sequence[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(item.strip() for item in items if item.strip()))


def classify_architectural_page_text(text: str) -> TextClassification:
    """Classify textual clues; results are candidates, not verified drawing truth."""
    normalized = re.sub(r"[\t\r]+", " ", text or "")
    flat = re.sub(r"\s+", " ", normalized).strip()
    lowered = flat.lower()
    evidence: list[str] = []
    floors = [name for name, pattern in _FLOOR_PATTERNS if pattern.search(flat)]
    facades = [name for name, pattern in _FACADE_PATTERNS if pattern.search(flat)]
    sheet_numbers = _unique(_SHEET_NUMBER_RE.findall(flat))
    revisions = _unique([f"REV {x.upper()}" for x in _REVISION_RE.findall(flat)])

    view_candidates: list[str] = []
    if re.search(r"\b(?:floor\s+plan|ground\s+floor\s+plan|first\s+floor\s+plan|second\s+floor\s+plan|plan\s+view)\b", lowered):
        view_candidates.append("floor_plan")
        evidence.append("explicit_floor_plan_label")
    if "roof plan" in lowered or "roof layout" in lowered:
        view_candidates.append("roof_plan")
        evidence.append("explicit_roof_plan_label")
    if re.search(r"\b(?:elevation|elev\.)\b", lowered):
        view_candidates.append("elevation")
        evidence.append("elevation_label")
    if re.search(r"\b(?:section|sec\.)\b", lowered):
        view_candidates.append("section")
        evidence.append("section_label")
    if re.search(r"\b(?:detail|det\.)\b", lowered):
        view_candidates.append("detail")
        evidence.append("detail_label")
    if re.search(r"\b(?:door|window|room|area|schedule)\s+schedule\b", lowered):
        view_candidates.append("schedule")
        evidence.append("schedule_label")
    if re.search(r"\b(?:foundation|column|beam|slab|reinforcement|structural)\s+(?:layout|plan|schedule|details?)\b", lowered):
        view_candidates.append("structural_drawing")
        evidence.append("structural_drawing_label")

    if "floor_plan" in view_candidates:
        page_type = "floor_plan"
    elif "roof_plan" in view_candidates:
        page_type = "roof_plan"
    elif "elevation" in view_candidates:
        page_type = "elevation"
    elif "section" in view_candidates:
        page_type = "section"
    elif "structural_drawing" in view_candidates:
        page_type = "structural_drawing"
    elif "schedule" in view_candidates:
        page_type = "schedule"
    elif "detail" in view_candidates:
        page_type = "detail"
    else:
        page_type = "unknown"

    confidence = 0.15
    if evidence:
        confidence = min(0.92, 0.45 + 0.12 * len(evidence))
    if len(view_candidates) > 1:
        evidence.append("multiple_view_or_sheet_type_candidates")
    if len(floors) > 1:
        evidence.append("multiple_floor_labels_present")
    needs_confirmation = (
        page_type == "unknown"
        or (page_type in {"floor_plan", "roof_plan"} and not floors)
        or (page_type == "elevation" and not facades)
    )
    return TextClassification(
        page_type=page_type,
        view_candidates=_unique(view_candidates),
        floor_candidates=_unique(floors),
        facade_candidates=_unique(facades),
        sheet_number_candidates=sheet_numbers,
        revision_candidates=revisions,
        confidence=round(confidence, 2),
        evidence=tuple(evidence),
        needs_human_confirmation=needs_confirmation,
    )


def _safe_preview(text: str, max_chars: int = 1600) -> str:
    return re.sub(r"\s+", " ", text or "").strip()[:max_chars]


def _get_page_dimensions(page: Any) -> tuple[float | None, float | None, int | None]:
    try:
        box = page.mediabox
        width = float(box.width)
        height = float(box.height)
    except Exception:
        width, height = None, None
    try:
        rotation = int(page.get("/Rotate", 0) or 0) % 360
    except Exception:
        rotation = None
    return width, height, rotation


def _page_orientation(width: float | None, height: float | None, rotation: int | None) -> str:
    if width is None or height is None:
        return "unknown"
    if rotation in {90, 270}:
        width, height = height, width
    if abs(width - height) <= 1.0:
        return "square"
    return "landscape" if width > height else "portrait"



def _raw_content_stream_bytes(page: Any) -> int | None:
    """Return declared compressed stream bytes without inflating content streams."""
    try:
        contents = page.get("/Contents")
        if contents is None:
            return 0
        stream_refs = list(contents) if isinstance(contents, (list, tuple)) else [contents]
        lengths = []
        for reference in stream_refs:
            stream = reference.get_object() if hasattr(reference, "get_object") else reference
            length = stream.get("/Length") if hasattr(stream, "get") else None
            if not isinstance(length, int) or length < 0:
                return None
            lengths.append(length)
        return sum(lengths)
    except Exception:
        return None


def _inspect_pdfium_objects(pdf_page: Any, pdfium_module: Any) -> tuple[int, int, int, int, str, float]:
    """Count text/path/image page objects and estimate whether the page is image-dominant."""
    raw = getattr(pdfium_module, "raw", None)
    type_codes = {
        "text": getattr(raw, "FPDF_PAGEOBJ_TEXT", 1),
        "path": getattr(raw, "FPDF_PAGEOBJ_PATH", 2),
        "image": getattr(raw, "FPDF_PAGEOBJ_IMAGE", 3),
    }
    counts = {"text": 0, "path": 0, "image": 0, "other": 0}
    try:
        page_width, page_height = pdf_page.get_size()
        page_area = max(1.0, float(page_width) * float(page_height))
    except Exception:
        page_area = 1.0
    max_image_area_fraction = 0.0
    for obj in pdf_page.get_objects():
        object_type = int(obj.type)
        if object_type == type_codes["text"]:
            counts["text"] += 1
        elif object_type == type_codes["path"]:
            counts["path"] += 1
        elif object_type == type_codes["image"]:
            counts["image"] += 1
            try:
                left, bottom, right, top = obj.get_bounds()
                fraction = abs((right - left) * (top - bottom)) / page_area
                max_image_area_fraction = max(max_image_area_fraction, min(1.0, fraction))
            except Exception:
                pass
        else:
            counts["other"] += 1
    if counts["image"] and max_image_area_fraction >= 0.50 and counts["text"] < 12:
        dominant = "large_raster_image_candidate"
    elif counts["path"] >= 20:
        dominant = "vector_path_rich"
    elif counts["text"] >= 12 and counts["image"] == 0:
        dominant = "text_or_vector_mixed"
    elif counts["image"] or counts["path"]:
        dominant = "mixed_or_sparse_graphics"
    else:
        dominant = "no_recognised_page_objects"
    return counts["text"], counts["path"], counts["image"], counts["other"], dominant, max_image_area_fraction

def inspect_architectural_pdf(
    pdf_path: str | Path,
    output_dir: str | Path,
    *,
    dpi: int = 150,
    max_page_pixels: int = 24_000_000,
    min_extractable_characters: int = 24,
    max_page_content_bytes: int = 64_000_000,
    max_vector_path_objects: int = 20_000,
    max_vector_segments_per_page: int = 200_000,
    max_vector_vertices_per_page: int = 1_000_000,
    bezier_subdivisions: int = 8,
) -> PdfDrawingIntakeReport:
    """Inspect every PDF page, extract layout text and render one preview per page.

    Optional runtime dependencies: pypdf and pypdfium2 (Pillow adapter).
    A page that cannot be extracted/rendered is recorded explicitly; it is not
    silently omitted. Very large render sizes are rejected to avoid memory spikes.
    """
    if dpi < 36 or dpi > 600:
        raise PdfDrawingIntakeError("dpi must be between 36 and 600")
    if max_page_pixels < 100_000:
        raise PdfDrawingIntakeError("max_page_pixels is too small for a useful drawing preview")
    if max_page_content_bytes < 1_000_000:
        raise PdfDrawingIntakeError("max_page_content_bytes must be at least 1,000,000 bytes")
    if max_vector_path_objects < 1 or max_vector_segments_per_page < 1 or max_vector_vertices_per_page < 1:
        raise PdfDrawingIntakeError("vector extraction caps must all be positive")
    if not 1 <= bezier_subdivisions <= 32:
        raise PdfDrawingIntakeError("bezier_subdivisions must be between 1 and 32")
    source = Path(pdf_path).resolve()
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    if not source.exists() or not source.is_file():
        raise PdfDrawingIntakeError(f"PDF file does not exist: {source}")

    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise PdfDrawingIntakeError(
            "PDF text inspection requires the optional 'pdf' extra: pip install aster-construction-core[pdf]"
        ) from exc
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise PdfDrawingIntakeError(
            "PDF page rendering requires pypdfium2 from the optional 'pdf' extra"
        ) from exc

    reader = None
    pdfium_doc = None
    try:
        reader = PdfReader(str(source), strict=False)
        if reader.is_encrypted:
            raise PdfDrawingIntakeError("Encrypted PDF: unlock it locally before importing; ASTER does not log passwords.")
        pdfium_doc = pdfium.PdfDocument(str(source))
    except PdfDrawingIntakeError:
        if reader is not None:
            try:
                reader.close()
            except Exception:
                pass
        raise
    except Exception as exc:
        if reader is not None:
            try:
                reader.close()
            except Exception:
                pass
        raise PdfDrawingIntakeError(f"Cannot open PDF: {exc}") from exc

    source_hash = sha256_file(source)
    pages_dir = target / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)
    records: list[PdfPageRecord] = []
    warnings: list[str] = []
    sheet_occurrences: dict[str, list[int]] = {}
    text_hashes: dict[str, int] = {}
    floor_candidates: list[str] = []
    floor_plan_page_count = 0
    try:
        page_count = len(reader.pages)
        if len(pdfium_doc) != page_count:
            warnings.append(
                f"PDF backends disagree on page count (pypdf={page_count}, PDFium={len(pdfium_doc)}); rendering by the shared minimum."
            )
        render_page_count = min(page_count, len(pdfium_doc))
        for index in range(page_count):
            page_number = index + 1
            extraction_status = "ok"
            render_status = "not_attempted"
            review_flags: list[str] = []
            text = ""
            page_content_bytes = _raw_content_stream_bytes(reader.pages[index])
            width, height, rotation = _get_page_dimensions(reader.pages[index])
            orientation = _page_orientation(width, height, rotation)
            if page_content_bytes is not None and page_content_bytes > max_page_content_bytes:
                extraction_status = "skipped_content_over_limit"
                review_flags.append("text_extraction_skipped_content_stream_over_limit")
                warnings.append(
                    f"Page {page_number}: raw content stream is {page_content_bytes} bytes; "
                    f"extraction skipped at the {max_page_content_bytes}-byte safety limit."
                )
            else:
                try:
                    text = reader.pages[index].extract_text(extraction_mode="layout") or ""
                except Exception as exc:
                    extraction_status = "failed"
                    review_flags.append(f"text_extraction_failed:{type(exc).__name__}")
                    warnings.append(f"Page {page_number}: text extraction failed ({type(exc).__name__}).")
            classification = classify_architectural_page_text(text)
            if len(text.strip()) < min_extractable_characters:
                review_flags.append("little_or_no_extractable_text_visual_review_or_ocr_required")
            if classification.needs_human_confirmation:
                review_flags.append("view_or_floor_classification_needs_confirmation")
            if rotation not in {0, 90, 180, 270, None}:
                review_flags.append("unusual_page_rotation")
            for sheet_number in classification.sheet_number_candidates:
                sheet_occurrences.setdefault(sheet_number.upper(), []).append(page_number)
            text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if text.strip():
                if text_hash in text_hashes:
                    review_flags.append(f"duplicate_extracted_page_text_of_page_{text_hashes[text_hash]}")
                else:
                    text_hashes[text_hash] = page_number
            if classification.page_type == "floor_plan":
                floor_plan_page_count += 1
                # Count storeys from floor-plan sheets, not from elevation or
                # section annotations. Roof is tracked separately.
                floor_candidates.extend(
                    floor for floor in classification.floor_candidates if floor != "roof"
                )

            preview_rel = None
            object_counts = (0, 0, 0, 0, "not_inspected", 0.0)
            vector_rel = None
            vector_status = "not_attempted"
            vector_path_count = vector_subpath_count = vector_segment_count = vector_vertex_count = 0
            if index < render_page_count:
                render_path = pages_dir / f"page-{page_number:04d}.png"
                try:
                    pdf_page = pdfium_doc[index]
                    try:
                        object_counts = _inspect_pdfium_objects(pdf_page, pdfium)
                    except Exception as object_exc:
                        review_flags.append(f"pdfium_object_inspection_failed:{type(object_exc).__name__}")
                    try:
                        from .pdf_vector_geometry import extract_pdfium_vector_page
                        vector_path = pages_dir / f"page-{page_number:04d}-vectors.json"
                        vector_payload = extract_pdfium_vector_page(
                            pdf_page, pdfium, vector_path, page_number=page_number,
                            max_path_objects=max_vector_path_objects,
                            max_total_segments=max_vector_segments_per_page,
                            max_total_vertices=max_vector_vertices_per_page,
                            bezier_subdivisions=bezier_subdivisions,
                        )
                        vector_status = str(vector_payload["status"])
                        vector_path_count = int(vector_payload["path_object_count"])
                        vector_subpath_count = int(vector_payload["subpath_count"])
                        vector_segment_count = int(vector_payload["segment_count"])
                        vector_vertex_count = int(vector_payload["vertex_count"])
                        vector_rel = vector_path.relative_to(target).as_posix()
                        if vector_payload.get("warnings"):
                            review_flags.append("vector_extraction_warnings")
                    except Exception as vector_exc:
                        vector_status = "failed"
                        review_flags.append(f"vector_extraction_failed:{type(vector_exc).__name__}")
                        warnings.append(f"Page {page_number}: vector extraction failed ({type(vector_exc).__name__}: {vector_exc}).")
                    scale = dpi / 72.0
                    render_width_pts, render_height_pts = pdf_page.get_size()
                    render_width_px = int(render_width_pts * scale + 0.5)
                    render_height_px = int(render_height_pts * scale + 0.5)
                    if render_width_px * render_height_px > max_page_pixels:
                        raise PdfDrawingIntakeError(
                            f"render would exceed max_page_pixels ({render_width_px} x {render_height_px})"
                        )
                    bitmap = pdf_page.render(scale=scale, fill_color=(255, 255, 255, 255))
                    image = bitmap.to_pil()
                    image.save(render_path, format="PNG", optimize=True)
                    image.close()
                    bitmap.close()
                    pdf_page.close()
                    preview_rel = render_path.relative_to(target).as_posix()
                    render_status = "rendered"
                except Exception as exc:
                    render_status = "failed"
                    review_flags.append(f"page_render_failed:{type(exc).__name__}")
                    warnings.append(f"Page {page_number}: preview render failed ({type(exc).__name__}).")
            else:
                render_status = "backend_page_missing"
                vector_status = "backend_page_missing"
                review_flags.append("page_not_rendered_backend_page_missing")

            if vector_status in {"partial_path_object_limit", "partial_segment_limit", "partial_vertex_limit"}:
                review_flags.append(f"vector_extraction_incomplete:{vector_status}")
            if object_counts[4] == "large_raster_image_candidate" and len(text.strip()) < min_extractable_characters:
                review_flags.append("raster_dominant_page_ocr_or_visual_review_required")
            records.append(PdfPageRecord(
                page_number=page_number,
                page_id=f"page-{page_number:04d}",
                width_points=width,
                height_points=height,
                rotation_degrees=rotation,
                page_orientation=orientation,
                extracted_text_characters=len(text),
                content_stream_bytes=page_content_bytes,
                pdfium_text_object_count=object_counts[0],
                pdfium_path_object_count=object_counts[1],
                pdfium_image_object_count=object_counts[2],
                pdfium_other_object_count=object_counts[3],
                dominant_page_content=object_counts[4],
                vector_geometry_file=vector_rel,
                vector_extraction_status=vector_status,
                vector_path_object_count=vector_path_count,
                vector_subpath_count=vector_subpath_count,
                vector_segment_count=vector_segment_count,
                vector_vertex_count=vector_vertex_count,
                extracted_text_sha256=text_hash,
                extracted_text_preview=_safe_preview(text),
                page_type=classification.page_type,
                view_candidates=classification.view_candidates,
                floor_candidates=classification.floor_candidates,
                facade_candidates=classification.facade_candidates,
                sheet_number_candidates=classification.sheet_number_candidates,
                revision_candidates=classification.revision_candidates,
                classification_confidence=classification.confidence,
                classification_evidence=classification.evidence,
                preview_image=preview_rel,
                extraction_status=extraction_status,
                render_status=render_status,
                review_flags=tuple(review_flags),
            ))
    finally:
        try:
            if pdfium_doc is not None:
                pdfium_doc.close()
        except Exception:
            pass
        try:
            if reader is not None:
                reader.close()
        except Exception:
            pass

    duplicates = tuple(sorted(number for number, pages in sheet_occurrences.items() if len(pages) > 1))
    if duplicates:
        warnings.append("Duplicate sheet-number candidates occur on multiple pages: " + ", ".join(duplicates))
    duplicates_text = tuple(
        (record.page_number, int(flag.rsplit("_", 1)[-1]))
        for record in records for flag in record.review_flags
        if flag.startswith("duplicate_extracted_page_text_of_page_")
    )
    unique_floors = _unique(floor_candidates)
    if floor_plan_page_count == 0:
        storey_status = "no_floor_plan_label_found"
        warnings.append("No page was confidently labelled as a floor plan; classify drawings manually.")
    elif floor_plan_page_count == 1 and len([x for x in unique_floors if x != "roof"]) <= 1:
        storey_status = "storey_confirmation_required"
        warnings.append("Only one floor-plan page candidate was found. Ask whether this is the entire building or only one floor.")
    elif len([x for x in unique_floors if x != "roof"]) > 1:
        storey_status = "multi_storey_candidates_found"
    else:
        storey_status = "floor_plan_set_requires_review"

    manifest = {
        "schema_version": "1.0.0",
        "source_file": source.name,
        "source_sha256": source_hash,
        "page_count": len(records),
        "render_dpi": dpi,
        "storey_intake_status": storey_status,
        "storey_candidates": unique_floors,
        "pages": [asdict(record) for record in records],
        "duplicate_sheet_numbers": duplicates,
        "duplicate_page_texts": duplicates_text,
        "warnings": warnings,
        "interpretation_limitations": [
            "Page classification is text-heuristic and must be confirmed against the rendered page.",
            "Few extracted characters may indicate a scanned page or vector-only drawing; it does not prove the page is a scan.",
            "Vector sidecars preserve raw PDFium path geometry only; no room detection, wall/door/window recognition or BIM reconstruction is performed by this intake module.",
            "Vector sidecar coordinates are PDF points, not millimetres; drawing scale must be independently calibrated and verified.",
            "A facade orientation label does not identify its storey scope without supporting level/section evidence.",
        ],
    }
    manifest_path = target / "drawing-intake-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return PdfDrawingIntakeReport(
        schema_version="1.0.0",
        source_file=source.name,
        source_sha256=source_hash,
        page_count=len(records),
        pages=tuple(records),
        storey_intake_status=storey_status,
        storey_candidates=unique_floors,
        duplicate_sheet_numbers=duplicates,
        duplicate_page_texts=duplicates_text,
        warnings=tuple(warnings),
    )
