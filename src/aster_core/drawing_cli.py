"""Command-line entry point for PDF drawing-set intake."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .drawing_intake import DrawingIntakeError, inspect_pdf, report_to_dict


def main() -> None:
    parser = argparse.ArgumentParser(description="Index a multi-page architectural or structural drawing PDF.")
    parser.add_argument("--pdf", required=True, help="Path to the source drawing PDF.")
    parser.add_argument("--output", help="Optional JSON report output path.")
    parser.add_argument("--render-dir", help="Optional folder for page-by-page PNG previews.")
    parser.add_argument("--dpi", type=int, default=144, help="Preview resolution (36-600 DPI).")
    args = parser.parse_args()

    try:
        report = inspect_pdf(args.pdf, render_dir=args.render_dir, dpi=args.dpi)
    except DrawingIntakeError as exc:
        parser.error(str(exc))
        return

    payload = json.dumps(report_to_dict(report), indent=2, ensure_ascii=False)
    if args.output:
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(payload + "\n", encoding="utf-8")
    print(payload)
