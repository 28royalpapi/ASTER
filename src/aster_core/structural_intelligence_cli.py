"""CLI for the structural-intelligence curriculum and readiness audit."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from aster_core.structural_intelligence import (
    DEFAULT_CURRICULUM_PATH,
    audit_structural_intelligence,
    load_structural_intelligence,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit ASTER's structural-engineering curriculum and readiness gates."
    )
    parser.add_argument("--curriculum", type=Path, default=DEFAULT_CURRICULUM_PATH)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    raw = load_structural_intelligence(args.curriculum)
    report = audit_structural_intelligence(raw).to_dict()
    rendered = json.dumps(report, indent=2, sort_keys=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\\n", encoding="utf-8")
    print(rendered)
    return 0 if report["specification_valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
