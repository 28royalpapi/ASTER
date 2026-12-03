"""CLI for multi-page architectural PDF intake and drawing manifest generation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .pdf_drawing_intake import PdfDrawingIntakeError, inspect_architectural_pdf


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Inspect every page of an architectural PDF, classify drawing clues and render previews."
    )
    parser.add_argument("--input", type=Path, required=True, help="Local architectural PDF package.")
    parser.add_argument("--output-dir", type=Path, required=True, help="Directory for page previews and manifest.")
    parser.add_argument("--dpi", type=int, default=150, help="Preview resolution, 36 to 600 DPI.")
    parser.add_argument("--max-page-pixels", type=int, default=24_000_000,
                        help="Safety cap for one rendered page's pixel count.")
    parser.add_argument("--max-page-content-bytes", type=int, default=64_000_000,
                        help="Skip text extraction from a page whose declared raw content streams exceed this size.")
    args = parser.parse_args(argv)
    try:
        report = inspect_architectural_pdf(
            args.input, args.output_dir, dpi=args.dpi, max_page_pixels=args.max_page_pixels,
            max_page_content_bytes=args.max_page_content_bytes,
        )
    except (PdfDrawingIntakeError, OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "source_file": report.source_file,
        "page_count": report.page_count,
        "storey_intake_status": report.storey_intake_status,
        "storey_candidates": list(report.storey_candidates),
        "duplicate_sheet_numbers": list(report.duplicate_sheet_numbers),
        "rendered_pages": sum(1 for page in report.pages if page.render_status == "rendered"),
        "pages_needing_review": sum(1 for page in report.pages if page.review_flags),
        "output_dir": str(args.output_dir),
        "warnings": list(report.warnings),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
