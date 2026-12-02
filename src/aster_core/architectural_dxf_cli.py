"""CLI for layer-mapped DXF architectural floor-plan import and BIM generation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .architectural_bim import ArchitecturalModelError, build_architectural_bim, export_glb
from .architectural_dxf import ArchitecturalDxfImportError, import_architectural_dxf_config


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Import layer-mapped DXF storey plans and generate ASTER semantic BIM plus GLB."
    )
    parser.add_argument("--config", type=Path, required=True, help="DXF import configuration JSON.")
    parser.add_argument("--output-json", type=Path, default=Path("build/aster-dxf-model.json"))
    parser.add_argument("--output-glb", type=Path, default=Path("build/aster-dxf-model.glb"))
    args = parser.parse_args(argv)
    try:
        raw = import_architectural_dxf_config(args.config)
        model = build_architectural_bim(raw)
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(json.dumps(model.to_dict(), indent=2, allow_nan=False) + "\n", encoding="utf-8")
        export_glb(model, args.output_glb)
    except (OSError, KeyError, ValueError, ArchitecturalModelError, ArchitecturalDxfImportError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "project_id": model.project_id,
        "status": model.status,
        "storeys": len(model.storeys),
        "elements": len(model.elements),
        "warnings": list(model.warnings),
        "output_json": str(args.output_json),
        "output_glb": str(args.output_glb),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
