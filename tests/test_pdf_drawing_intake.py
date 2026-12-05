from pathlib import Path

import pytest

from aster_core.pdf_drawing_intake import (
    classify_architectural_page_text,
    inspect_architectural_pdf,
)


def test_classifies_ground_floor_plan_and_sheet_revision():
    result = classify_architectural_page_text(
        "GROUND FLOOR PLAN\nPROPOSED TWO STOREY HOUSE\nDRAWING NO A-101\nREVISION B"
    )
    assert result.page_type == "floor_plan"
    assert "floor_plan" in result.view_candidates
    assert "ground" in result.floor_candidates
    assert "A-101" in result.sheet_number_candidates
    assert "REV B" in result.revision_candidates


def test_classifies_rear_elevation_without_guessing_floor_scope():
    result = classify_architectural_page_text(
        "REAR ELEVATION\nGROUND FLOOR LEVEL 0.000\nFIRST FLOOR LEVEL +3.000"
    )
    assert result.page_type == "elevation"
    assert result.facade_candidates == ("rear",)
    assert set(result.floor_candidates) >= {"ground", "first"}


def test_unknown_page_requires_human_confirmation():
    result = classify_architectural_page_text("Some notes and unlabelled dimensions only")
    assert result.page_type == "unknown"
    assert result.needs_human_confirmation


def test_inspects_every_pdf_page_and_renders_preview_images(tmp_path):
    reportlab = pytest.importorskip("reportlab.pdfgen.canvas")
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A3

    source = tmp_path / "architectural-package.pdf"
    output = tmp_path / "intake"
    pdf = canvas.Canvas(str(source), pagesize=A3)
    pages = [
        ("GROUND FLOOR PLAN", "A-101", "REV A"),
        ("FIRST FLOOR PLAN", "A-102", "REV A"),
        ("REAR ELEVATION", "A-202", "REV B"),
    ]
    for title, sheet, revision in pages:
        pdf.setFont("Helvetica", 16)
        pdf.drawString(60, 1100, title)
        pdf.setFont("Helvetica", 10)
        pdf.drawString(60, 1070, f"DWG {sheet} {revision}")
        pdf.drawString(60, 1040, "GROUND FLOOR LEVEL 0.000")
        pdf.drawString(60, 1020, "FIRST FLOOR LEVEL +3.000")
        pdf.rect(100, 200, 800, 600)
        pdf.showPage()
    pdf.save()

    report = inspect_architectural_pdf(source, output, dpi=72)

    assert report.page_count == 3
    assert [x.page_type for x in report.pages] == ["floor_plan", "floor_plan", "elevation"]
    assert report.storey_intake_status == "multi_storey_candidates_found"
    assert all(x.extraction_status == "ok" for x in report.pages)
    assert all(x.render_status == "rendered" for x in report.pages)
    assert all(x.vector_geometry_file for x in report.pages)
    assert all((output / x.vector_geometry_file).is_file() for x in report.pages)
    assert all(x.vector_extraction_status in {"extracted", "no_vector_paths", "no_extractable_paths", "unsupported_pdfium_api"} for x in report.pages)
    assert all(x.pdfium_text_object_count > 0 for x in report.pages)
    assert all(x.pdfium_path_object_count > 0 for x in report.pages)
    assert all(x.content_stream_bytes is None or x.content_stream_bytes >= 0 for x in report.pages)
    assert all((output / x.preview_image).is_file() for x in report.pages)
    assert (output / "drawing-intake-manifest.json").is_file()


def test_single_floor_plan_triggers_whole_building_question(tmp_path):
    pytest.importorskip("pypdf")
    pytest.importorskip("pypdfium2")
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4

    source = tmp_path / "one-floor-only.pdf"
    pdf = canvas.Canvas(str(source), pagesize=A4)
    pdf.drawString(60, 780, "GROUND FLOOR PLAN")
    pdf.drawString(60, 760, "A-101 REV A")
    pdf.showPage()
    pdf.save()

    report = inspect_architectural_pdf(source, tmp_path / "one-floor-intake", dpi=72)
    assert report.storey_intake_status == "storey_confirmation_required"
    assert any("Only one floor-plan page" in warning for warning in report.warnings)


def test_page_render_pixel_budget_blocks_huge_preview_but_keeps_page_record(tmp_path):
    pytest.importorskip("pypdf")
    pytest.importorskip("pypdfium2")
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A0

    source = tmp_path / "oversize.pdf"
    pdf = canvas.Canvas(str(source), pagesize=A0)
    pdf.drawString(60, 2300, "ROOF PLAN")
    pdf.showPage()
    pdf.save()

    report = inspect_architectural_pdf(
        source, tmp_path / "oversize-intake", dpi=300, max_page_pixels=100_000
    )
    assert report.page_count == 1
    assert report.pages[0].render_status == "failed"
    assert any(flag.startswith("page_render_failed") for flag in report.pages[0].review_flags)


def test_duplicate_sheet_numbers_are_reported(tmp_path):
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4

    source = tmp_path / "duplicates.pdf"
    pdf = canvas.Canvas(str(source), pagesize=A4)
    for title in ("GROUND FLOOR PLAN", "FIRST FLOOR PLAN"):
        pdf.drawString(60, 780, title)
        pdf.drawString(60, 760, "A-101 REV A")
        pdf.showPage()
    pdf.save()

    report = inspect_architectural_pdf(source, tmp_path / "duplicates-intake", dpi=72)
    assert report.duplicate_sheet_numbers == ("A-101",)



def test_raster_dominant_page_is_flagged_for_visual_review_or_ocr(tmp_path):
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4
    from PIL import Image, ImageDraw

    image_path = tmp_path / "scan.png"
    image = Image.new("RGB", (800, 1100), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((80, 80, 720, 1020), outline="black", width=5)
    draw.line((80, 500, 720, 500), fill="black", width=3)
    image.save(image_path)

    source = tmp_path / "scanned-plan.pdf"
    pdf = canvas.Canvas(str(source), pagesize=A4)
    pdf.drawImage(str(image_path), 20, 20, width=555, height=802)
    pdf.showPage()
    pdf.save()

    report = inspect_architectural_pdf(source, tmp_path / "scan-intake", dpi=72)
    page = report.pages[0]
    assert page.pdfium_image_object_count >= 1
    assert page.dominant_page_content == "large_raster_image_candidate"
    assert "raster_dominant_page_ocr_or_visual_review_required" in page.review_flags



def test_elevation_levels_do_not_inflate_floor_plan_storey_count(tmp_path):
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4

    source = tmp_path / "ground-plan-and-elevation.pdf"
    pdf = canvas.Canvas(str(source), pagesize=A4)
    pdf.drawString(60, 780, "GROUND FLOOR PLAN")
    pdf.drawString(60, 760, "A-101 REV A")
    pdf.showPage()
    pdf.drawString(60, 780, "REAR ELEVATION")
    pdf.drawString(60, 760, "GROUND FLOOR LEVEL 0.000")
    pdf.drawString(60, 740, "FIRST FLOOR LEVEL +3.000")
    pdf.showPage()
    pdf.save()

    report = inspect_architectural_pdf(source, tmp_path / "intake", dpi=72)

    assert report.storey_intake_status == "storey_confirmation_required"
    assert report.storey_candidates == ("ground",)
