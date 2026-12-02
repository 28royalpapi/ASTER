"""Command-line gate for multi-agent engineering review packets."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .agent_review import review_engineering_package


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate ASTER discipline-review packets against one project artifact."
    )
    parser.add_argument("--artifact", required=True, type=Path, help="JSON engineering package")
    parser.add_argument("--packets", required=True, type=Path, help="JSON list of reviewer packets")
    parser.add_argument("--output", type=Path, help="Optional JSON decision report path")
    parser.add_argument(
        "--required-role", action="append", dest="required_roles",
        help="Override required roles; may be supplied more than once",
    )
    args = parser.parse_args(argv)

    try:
        artifact = json.loads(args.artifact.read_text(encoding="utf-8"))
        packets = json.loads(args.packets.read_text(encoding="utf-8"))
        if not isinstance(artifact, dict):
            raise ValueError("Engineering artifact must be a JSON object")
        if not isinstance(packets, list):
            raise ValueError("Reviewer packets must be a JSON list")
        result = review_engineering_package(
            artifact,
            packets,
            required_roles=args.required_roles or (
                "structural_reviewer",
                "geotechnical_reviewer",
                "quantity_auditor",
                "construction_planner",
                "standards_and_evidence_reviewer",
                "independent_checker",
            ),
        ).to_dict()
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        result = {
            "status": "hold_invalid_review_input",
            "error": str(exc),
            "human_review_required": True,
            "construction_approval_granted": False,
        }

    rendered = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if result.get("status") == "ready_for_human_review" else 2


if __name__ == "__main__":
    raise SystemExit(main())
