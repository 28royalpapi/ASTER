"""CLI for scalable multi-storey structural topology and gravity accounting."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .multi_storey_structural_model import (
    MultiStoreyStructuralError,
    build_multi_storey_structural_model_file,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Generate a multi-storey structural column/beam/slab inventory and "
            "a preliminary characteristic gravity-load take-down."
        )
    )
    parser.add_argument("--project", type=Path, required=True, help="Reviewed ASTER architectural project JSON.")
    parser.add_argument("--spec", type=Path, required=True, help="Structural grid, sections and floor-load specification JSON.")
    parser.add_argument("--output", type=Path, default=Path("build/aster-multistorey-structure.json"))
    parser.add_argument("--pdf", type=Path, help="Optional preliminary calculation-book PDF output (requires ReportLab).")
    parser.add_argument("--max-storeys", type=int, default=80, help="Configured storey ceiling (1–120; default 80).")
    parser.add_argument("--max-generated-members", type=int, default=100000)
    args = parser.parse_args(argv)
    try:
        result = build_multi_storey_structural_model_file(
            args.project,
            args.spec,
            args.output,
            max_storeys=args.max_storeys,
            max_generated_members=args.max_generated_members,
        )
        pdf_output = None
        if args.pdf:
            from .multi_storey_calculation_book_pdf import (
                CalculationBookPdfError,
                render_calculation_book_pdf,
            )
            try:
                pdf_output = str(render_calculation_book_pdf(result, args.pdf))
            except CalculationBookPdfError as exc:
                parser.error(str(exc))
    except (OSError, MultiStoreyStructuralError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "project_id": result["project_id"],
        "status": result["status"],
        "storey_count": result["storey_count"],
        "element_counts": result["element_counts"],
        "global_gravity_totals_kn": result["global_gravity_totals_kn"],
        "gravity_balance": result["calculation_book"]["global_equilibrium_check"],
        "engineering_use_status": result["engineering_use_status"],
        "output": str(args.output),
        "calculation_book_pdf": pdf_output,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
