"""CLI for auditing ASTER's model-training curriculum specification."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .curriculum import audit_curriculum, load_curriculum_registry


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit ASTER's evidence-led local engineering-model curriculum."
    )
    parser.add_argument("--curriculum", type=Path, help="Path to curriculum JSON")
    parser.add_argument("--output", type=Path, help="Optional path for JSON audit report")
    args = parser.parse_args(argv)

    try:
        raw = load_curriculum_registry(args.curriculum) if args.curriculum else load_curriculum_registry()
        report = audit_curriculum(raw).to_dict()
    except ValueError as exc:
        report = {
            "specification_valid": False,
            "errors": [str(exc)],
            "warnings": [],
        }
    rendered = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if report.get("specification_valid") else 2


if __name__ == "__main__":
    raise SystemExit(main())
