from aster_core.drawing_intake import (
    DrawingPage,
    DrawingSetReport,
    classify_page_text,
    compare_drawing_sets,
    detect_level,
    infer_building_form,
    inspect_pdf,
)


def test_classify_architectural_ground_floor_sheet():
    page = classify_page_text("ARCHITECTURAL GROUND FLOOR PLAN - DOOR AND WINDOW LAYOUT")
    assert page.discipline == "architectural"
    assert page.sheet_kind == "floor_plan"
    assert page.level == "ground"
    assert page.confidence == "high"


def test_classify_structural_foundation_and_beam_sheets():
    foundation = classify_page_text("STRUCTURAL FOUNDATION AND FOOTING LAYOUT")
    beam = classify_page_text("STRUCTURAL FIRST FLOOR BEAM FRAMING PLAN")
    assert foundation.discipline == "structural"
    assert foundation.sheet_kind == "foundation_plan"
    assert beam.discipline == "structural"
    assert beam.sheet_kind == "beam_plan"
    assert beam.level == "first"


def test_level_detection_does_not_use_page_order_or_roof_as_storey():
    assert detect_level("ROOF FRAMING PLAN") == "roof"
    assert infer_building_form(("ground",), False) == (1, "single_storey_candidate")
    assert infer_building_form(("ground",), True) == (1, "bungalow_candidate")
    assert infer_building_form(("ground", "first"), True) == (2, "multi_storey_candidate")
    assert infer_building_form((), False) == (None, "undetermined")


def _report(pages, digest):
    return DrawingSetReport(
        source_path="drawing.pdf",
        source_sha256=digest,
        page_count=len(pages),
        pages=tuple(pages),
        storey_levels_detected=tuple(sorted({p.level for p in pages if p.level})),
        above_ground_storey_count=1,
        building_form="single_storey_candidate",
        has_roof_plan=False,
        has_architectural_plans=True,
        has_structural_plans=True,
        coverage_gaps=(),
        warnings=(),
    )


def test_architectural_and_structural_level_coverage_is_compared_explicitly():
    arch = _report([
        DrawingPage(1, "Ground floor plan", "architectural", "floor_plan", "ground", "high", (), 100, False)
    ], "a" * 64)
    struct = _report([
        DrawingPage(1, "First floor beam plan", "structural", "beam_plan", "first", "high", (), 100, False)
    ], "b" * 64)
    result = compare_drawing_sets(arch, struct)
    assert result["architectural_levels_without_structural_match"] == ["ground"]
    assert result["structural_levels_without_architectural_match"] == ["first"]
    assert result["status"] == "requires_engineer_review"



def test_inspect_pdf_indexes_pages_and_renders_previews(tmp_path):
    import pymupdf as fitz

    pdf_path = tmp_path / "small-house-set.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "ARCHITECTURAL GROUND FLOOR PLAN")
    page.insert_text((72, 100), "ROOM LAYOUT DOORS WINDOWS")
    page = document.new_page()
    page.insert_text((72, 72), "ARCHITECTURAL ROOF PLAN")
    page = document.new_page()
    page.insert_text((72, 72), "STRUCTURAL GROUND FLOOR FOUNDATION AND FOOTING LAYOUT")
    page = document.new_page()
    # Simulate a scanned sheet: no embedded text layer.
    document.new_page()
    document.save(pdf_path)
    document.close()

    preview_dir = tmp_path / "previews"
    report = inspect_pdf(pdf_path, render_dir=preview_dir, dpi=72)

    assert report.page_count == 5
    assert report.above_ground_storey_count == 1
    assert report.building_form == "bungalow_candidate"
    assert report.has_roof_plan is True
    assert report.has_architectural_plans is True
    assert report.has_structural_plans is True
    assert len(report.source_sha256) == 64
    assert len(list(preview_dir.glob("*.png"))) == 5
    assert report.pages[4].needs_visual_review is True
    assert any("OCR is not performed" in warning for warning in report.warnings)
