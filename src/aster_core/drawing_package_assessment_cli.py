"""CLI for floor-matrix generation and drawing-package coordination."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .drawing_package_assessment import assess_drawing_package_files


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Coordinate architecture and structural PDF intake manifests.")
    parser.add_argument("--architectural-manifest", type=Path, required=True)
    parser.add_argument("--structural-manifest", type=Path, default=None)
    parser.add_argument("--whole-building-scope", choices=("yes", "no", "unknown"), default="unknown")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    confirmed = {"yes": True, "no": False, "unknown": None}[args.whole_building_scope]
    try:
        report = assess_drawing_package_files(
            args.architectural_manifest, args.output,
            structural_manifest_path=args.structural_manifest,
            whole_building_scope_confirmed=confirmed,
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "storey_scope_status": report["storey_scope_status"],
        "building_typology_candidate": report["building_typology_candidate"],
        "above_grade_storey_count_candidate": report["above_grade_storey_count_candidate"],
        "architectural_storey_candidates": report["architectural_storey_candidates"],
        "structural_coordination": report["structural_coordination"],
        "structural_design_status": report["structural_design_status"],
        "output": str(args.output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
