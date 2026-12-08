"""CLI for building-level gravity take-down and column checks.

The input is a human-reviewed normalized structural model, not an arbitrary
architectural PDF. The output is preliminary and never for construction.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .building_analysis import analyse_building_structural_model


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run ASTER building-level gravity load take-down and column checks."
    )
    parser.add_argument("--input", required=True, help="Reviewed structural model JSON")
    parser.add_argument("--output", help="Output JSON path; stdout if omitted")
    args = parser.parse_args()
    try:
        raw = json.loads(Path(args.input).expanduser().read_text(encoding="utf-8"))
        result = analyse_building_structural_model(raw)
        rendered = json.dumps(result, indent=2, ensure_ascii=False)
        if args.output:
            target = Path(args.output).expanduser().resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(rendered + "\\n", encoding="utf-8")
            print(target)
        else:
            print(rendered)
    except (OSError, json.JSONDecodeError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
        return 2
    # A successful run is a preliminary analysis record, never a construction approval.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
