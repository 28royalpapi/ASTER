"""Command-line entry point for the local DXF-to-4D building workflow."""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Sequence

from .building_workflow import build_local_4d_workflow


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build a local, evidence-aware ASTER 4D construction preview from DXF floor plans."
    )
    parser.add_argument("--config", type=Path, required=True,
                        help="Local JSON project configuration; referenced files are resolved relative to it.")
    parser.add_argument("--output", type=Path,
                        help="Optional JSON output path. Without it, report is written to stdout.")
    args = parser.parse_args(argv)

    try:
        result = build_local_4d_workflow(args.config)
        encoded = json.dumps(
            result.to_dict(),
            indent=2,
            default=lambda value: value.isoformat() if isinstance(value, datetime) else str(value),
        )
        if args.output:
            output = args.output if args.output.is_absolute() else (Path.cwd() / args.output).resolve()
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(encoded + "\n", encoding="utf-8")
            print(json.dumps({
                "status": result.status,
                "output": str(output),
                "schedule_status": result.schedule.status,
                "issue_count": len(result.issues),
            }, indent=2))
        else:
            print(encoded)
        return 2 if result.status == "blocked" else 0
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
