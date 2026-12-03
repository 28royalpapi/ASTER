"""PDF renderer for ASTER preliminary multi-storey gravity calculation books.

Requires the optional ReportLab dependency. The output documents preliminary
characteristic load accounting only; it is not a code design certificate.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping


class CalculationBookPdfError(ValueError):
    """Raised when a calculation-book PDF cannot be produced."""


def render_calculation_book_pdf(model: Mapping[str, Any], output_path: str | Path) -> Path:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
    except ImportError as exc:
        raise CalculationBookPdfError(
            "PDF export requires ReportLab; install ASTER with pip install -e '.[reports]'"
        ) from exc

    if not isinstance(model, Mapping) or not isinstance(model.get("calculation_book"), Mapping):
        raise CalculationBookPdfError("model must contain a calculation_book object")
    book = model["calculation_book"]
    project_id = str(model.get("project_id", "ASTER project"))
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="ASTERTitle", parent=styles["Title"], fontName="Helvetica-Bold",
        fontSize=18, leading=22, alignment=0, spaceAfter=5 * mm
    ))
    styles.add(ParagraphStyle(
        name="ASTERSub", parent=styles["Normal"], fontSize=9, leading=13,
        textColor=colors.HexColor("#4B5563"), spaceAfter=3 * mm
    ))
    styles.add(ParagraphStyle(
        name="ASTERHeading", parent=styles["Heading2"], fontSize=12,
        leading=15, spaceBefore=4 * mm, spaceAfter=2 * mm
    ))
    styles.add(ParagraphStyle(
        name="ASTERBody", parent=styles["BodyText"], fontSize=8.5,
        leading=12, spaceAfter=1.5 * mm
    ))
    styles.add(ParagraphStyle(
        name="ASTERSmall", parent=styles["BodyText"], fontSize=7,
        leading=9
    ))
    styles.add(ParagraphStyle(
        name="ASTERWarning", parent=styles["BodyText"], fontSize=8,
        leading=11, textColor=colors.HexColor("#7F1D1D"),
        borderColor=colors.HexColor("#FCA5A5"), borderWidth=0.6,
        borderPadding=5, spaceBefore=2 * mm, spaceAfter=3 * mm
    ))
    story = []
    story.append(Paragraph("ASTER | Structural Calculation Book", styles["ASTERTitle"]))
    story.append(Paragraph(
        f"<b>Project:</b> {project_id} &nbsp;&nbsp; "
        f"<b>Storeys:</b> {model.get('storey_count', '—')} &nbsp;&nbsp; "
        f"<b>Floor system:</b> {model.get('floor_system', '—')}",
        styles["ASTERSub"]
    ))
    story.append(Paragraph(
        "<b>Engineering status: PRELIMINARY CHARACTERISTIC LOAD ACCOUNTING ONLY.</b> "
        "This document is not a structural design, code-compliance certificate, "
        "reinforcement schedule or construction release. A qualified structural "
        "engineer must verify the source drawings, load categories, structural system, "
        "analysis model, design actions and all member checks.",
        styles["ASTERWarning"]
    ))
    story.append(Paragraph("1. Scope and model inventory", styles["ASTERHeading"]))
    counts = model.get("element_counts", {})
    story.append(Paragraph(
        f"Generated {counts.get('column_segments', 0)} column segments, "
        f"{counts.get('beam_spans', 0)} beam spans and "
        f"{counts.get('slab_panels', 0)} slab panels across "
        f"{model.get('storey_count', 0)} confirmed storeys.",
        styles["ASTERBody"]
    ))
    story.append(Paragraph(
        "The input grid and member sections are explicit project inputs. Column "
        "section changes are applied by storey and optional grid-point overrides. "
        "Slab floor actions are retained separately as permanent Gk and imposed Qk.",
        styles["ASTERBody"]
    ))

    story.append(Paragraph("2. Calculation method and equations", styles["ASTERHeading"]))
    for index, step in enumerate(book.get("method", []), 1):
        story.append(Paragraph(f"{index}. {step}", styles["ASTERBody"]))
    story.append(Paragraph(
        "Unit conversions used: 1 m = 1000 mm; section area in m² = area in mm² / "
        "1,000,000; slab self-weight in kN/m² = thickness in metres × concrete "
        "density in kN/m³; member self-weight in kN = section area in m² × length "
        "in metres × concrete density in kN/m³.",
        styles["ASTERBody"]
    ))

    check = book.get("global_equilibrium_check", {})
    story.append(Paragraph("3. Global gravity-ledger equilibrium", styles["ASTERHeading"]))
    check_rows = [
        ["Quantity", "Source calculation (kN)", "Sum at base columns (kN)", "Residual (kN)"],
        ["Permanent action Gk", f"{check.get('source_total_Gk_kn', 0):,.3f}",
         f"{check.get('base_column_Gk_kn', 0):,.3f}", f"{check.get('Gk_residual_kn', 0):.8f}"],
        ["Imposed action Qk", f"{check.get('source_total_Qk_kn', 0):,.3f}",
         f"{check.get('base_column_Qk_kn', 0):,.3f}", f"{check.get('Qk_residual_kn', 0):.8f}"],
    ]
    check_table = Table(check_rows, repeatRows=1, colWidths=[48*mm, 43*mm, 43*mm, 32*mm])
    check_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F2937")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
        ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F8FAFC")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(check_table)
    story.append(Paragraph(
        f"Ledger status: <b>{check.get('status', 'not checked')}</b>. "
        f"Acceptance tolerance: {check.get('tolerance_kn', 0):.8f} kN. "
        "This verifies only that the entered/generated gravity quantities have "
        "been consistently allocated; it does not validate the physical load path "
        "or the suitability of the structural model.",
        styles["ASTERBody"]
    ))

    story.append(Paragraph("4. Storey-by-storey action summary", styles["ASTERHeading"]))
    floor_rows = [["Storey", "Bottom (m)", "Height (m)", "Cols", "Beams",
                   "Slab panels", "Slab Gk", "Slab Qk", "Beam self Gk", "Column self Gk",
                   "Floor Gk", "Floor Qk"]]
    for floor in model.get("storeys", []):
        floor_rows.append([
            str(floor.get("storey_id", "")),
            f"{floor.get('bottom_elevation_mm', 0)/1000:.3f}",
            f"{floor.get('height_mm', 0)/1000:.3f}",
            str(floor.get("column_count", 0)),
            str(floor.get("beam_count", 0)),
            str(floor.get("slab_panel_count", 0)),
            f"{floor.get('slab_characteristic_Gk_kn', 0):,.2f}",
            f"{floor.get('slab_characteristic_Qk_kn', 0):,.2f}",
            f"{floor.get('beam_self_weight_Gk_kn', 0):,.2f}",
            f"{floor.get('column_self_weight_Gk_kn', 0):,.2f}",
            f"{floor.get('floor_total_Gk_kn', 0):,.2f}",
            f"{floor.get('floor_total_Qk_kn', 0):,.2f}",
        ])
    floor_table = Table(floor_rows, repeatRows=1, colWidths=[
        19*mm, 19*mm, 16*mm, 12*mm, 13*mm, 18*mm,
        22*mm, 22*mm, 24*mm, 25*mm, 24*mm, 24*mm
    ])
    floor_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F2937")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 6.5),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(floor_table)

    story.append(PageBreak())
    story.append(Paragraph("5. Column characteristic axial gravity load take-down", styles["ASTERHeading"]))
    story.append(Paragraph(
        "Each row reports local storey Gk/Qk and cumulative characteristic Gk/Qk "
        "at the bottom of that column segment. These are not ULS design forces, "
        "and no axial-flexural resistance or buckling check is implied.",
        styles["ASTERBody"]
    ))
    axial_rows = [["Column stack", "Member", "Storey", "Local Gk (kN)", "Local Qk (kN)",
                   "Cumulative Gk (kN)", "Cumulative Qk (kN)"]]
    for item in model.get("column_gravity_load_takedown", []):
        axial_rows.append([
            str(item.get("column_stack_id", "")),
            str(item.get("member_id", "")),
            str(item.get("storey_id", "")),
            f"{item.get('local_storey_Gk_kn', 0):,.2f}",
            f"{item.get('local_storey_Qk_kn', 0):,.2f}",
            f"{item.get('cumulative_Gk_at_bottom_kn', 0):,.2f}",
            f"{item.get('cumulative_Qk_at_bottom_kn', 0):,.2f}",
        ])
    axial_table = Table(axial_rows, repeatRows=1, colWidths=[
        28*mm, 31*mm, 18*mm, 25*mm, 25*mm, 32*mm, 32*mm
    ])
    axial_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F2937")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 5.8),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
        ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(axial_table)

    story.append(Paragraph("6. Items not designed or checked", styles["ASTERHeading"]))
    for item in model.get("limitations", []):
        story.append(Paragraph(f"• {item}", styles["ASTERSmall"]))
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph(
        "Generated by ASTER's deterministic preliminary multi-storey structural "
        "inventory tool. Retain this calculation book with the input project, "
        "structural specification, source drawings, assumptions and subsequent "
        "independently reviewed calculations.",
        styles["ASTERSub"]
    ))

    def page_footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(13 * mm, 9 * mm, f"ASTER | {project_id} | Preliminary only")
        canvas.drawRightString(landscape(A4)[0] - 13 * mm, 9 * mm, f"Page {doc.page}")
        canvas.restoreState()

    document = SimpleDocTemplate(
        str(target), pagesize=landscape(A4),
        rightMargin=13 * mm, leftMargin=13 * mm,
        topMargin=13 * mm, bottomMargin=16 * mm,
        title=f"ASTER calculation book — {project_id}",
        author="ASTER",
    )
    try:
        document.build(story, onFirstPage=page_footer, onLaterPages=page_footer)
    except Exception as exc:
        raise CalculationBookPdfError(f"could not render calculation-book PDF: {exc}") from exc
    return target
