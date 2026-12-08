"""CLI for evidence-preserving architectural DXF intake."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .architectural_intake import build_intake_record


def main() -> int:
    parser = argparse.ArgumentParser(description="Index architectural DXF sheets without inventing structural semantics.")
    parser.add_argument("drawings", nargs="+", help="DXF drawing paths")
    parser.add_argument("--output", required=True, help="Output JSON path")
    args = parser.parse_args()
    payload = build_intake_record(args.drawings)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(output.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
