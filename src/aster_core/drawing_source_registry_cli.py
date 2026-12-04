"""Audit provenance and commercial training rights for drawing sources."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from typing import Sequence
from .drawing_source_registry import audit_drawing_sources


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit a drawing-source rights register.")
    parser.add_argument("--registry", type=Path, required=True)
    args = parser.parse_args(argv)
    raw = json.loads(args.registry.read_text(encoding="utf-8"))
    report = audit_drawing_sources(raw)
    print(json.dumps(report, indent=2))
    return 0 if report["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
