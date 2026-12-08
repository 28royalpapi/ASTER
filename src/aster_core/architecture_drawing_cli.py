"""CLI for multi-sheet architectural DXF interpretation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .architecture_drawing_intelligence import (
    ArchitectureDrawingError,
    inspect_architecture_project,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Interpret editable architectural DXF sheets as a traceable, "
            "review-required multi-storey project draft."
        )
    )
    parser.add_argument(
        "--manifest",
        required=True,
        help="JSON manifest with project_group and sheet_paths",
    )
    parser.add_argument("--output", help="JSON report path; stdout if omitted")
    args = parser.parse_args()
    try:
        manifest_path = Path(args.manifest).expanduser().resolve()
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ArchitectureDrawingError("Manifest must contain a JSON object.")
        project_group = str(raw.get("project_group", "")).strip()
        sheet_paths = raw.get("sheet_paths")
        if not project_group or not isinstance(sheet_paths, list) or not sheet_paths:
            raise ArchitectureDrawingError(
                "Manifest requires a non-empty project_group and sheet_paths array."
            )
        resolved = [
            (manifest_path.parent / str(item)).resolve()
            if not Path(str(item)).is_absolute()
            else Path(str(item)).resolve()
            for item in sheet_paths
        ]
        unit_scale = raw.get("unit_scale_to_mm")
        result = inspect_architecture_project(
            resolved,
            project_group=project_group,
            unit_scale_to_mm=float(unit_scale) if unit_scale is not None else None,
        )
        rendered = json.dumps(result, indent=2, ensure_ascii=False)
        if args.output:
            output_path = Path(args.output).expanduser().resolve()
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(rendered + "\n", encoding="utf-8")
            print(output_path)
        else:
            print(rendered)
    except (OSError, json.JSONDecodeError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
