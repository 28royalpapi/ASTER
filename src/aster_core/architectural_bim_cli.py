"""CLI to convert an evidence-reviewed architectural geometry package to BIM + GLB."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .architectural_bim import (
    ArchitecturalModelError,
    build_architectural_model_file,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate ASTER's semantic multi-storey architectural BIM model and GLB 3D scene."
    )
    parser.add_argument("--input", type=Path, required=True, help="ASTER architectural project JSON in millimetres.")
    parser.add_argument("--output-json", type=Path, default=Path("build/aster-model.json"))
    parser.add_argument("--output-glb", type=Path, default=Path("build/aster-model.glb"))
    args = parser.parse_args(argv)
    try:
        model = build_architectural_model_file(
            args.input, output_json=args.output_json, output_glb=args.output_glb
        )
    except (OSError, ArchitecturalModelError, ValueError) as exc:
        parser.error(str(exc))
    report = {
        "project_id": model.project_id,
        "status": model.status,
        "storeys": len(model.storeys),
        "elements": len(model.elements),
        "element_counts": {
            key: sum(1 for element in model.elements if element.ifc_class == key)
            for key in sorted({element.ifc_class for element in model.elements})
        },
        "structural_candidates": len(model.structural_candidates),
        "warnings": list(model.warnings),
        "output_json": str(args.output_json),
        "output_glb": str(args.output_glb),
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
