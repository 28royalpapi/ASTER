"""Command-line facade orientation resolver for ASTER architectural projects."""
from __future__ import annotations

import argparse
import json
import sys

from .architectural_facade_orientation import (
    FacadeOrientationError,
    resolve_architectural_facades_file,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Resolve front/rear/left/right exterior wall labels from reviewed entrance evidence."
    )
    parser.add_argument("--project", required=True, help="Input architectural project JSON")
    parser.add_argument("--output", required=True, help="Output facade-resolution report JSON")
    parser.add_argument("--minimum-alignment", type=float, default=0.50)
    parser.add_argument("--overwrite-existing", action="store_true")
    parser.add_argument("--resolved-project-output", help="Optional path to write the resolved architectural project JSON for aster-model.")
    args = parser.parse_args(argv)
    try:
        output = resolve_architectural_facades_file(
            args.project,
            args.output,
            minimum_alignment=args.minimum_alignment,
            overwrite_existing=args.overwrite_existing,
        )
    except (FacadeOrientationError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    report = json.loads(output.read_text(encoding="utf-8"))
    if args.resolved_project_output:
        resolved_path = Path(args.resolved_project_output)
        resolved_path.parent.mkdir(parents=True, exist_ok=True)
        resolved_path.write_text(json.dumps(report.get("project", {}), indent=2) + "\\n", encoding="utf-8")
    print(json.dumps({
        "output": str(output),
        "status": report.get("status"),
        "facade_summary": report.get("facade_summary", {}),
        "unclassified_wall_ids": report.get("unclassified_wall_ids", []),
        "conflicts": report.get("conflicts", []),
        "question": report.get("question"),
        "resolved_project_output": args.resolved_project_output,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
