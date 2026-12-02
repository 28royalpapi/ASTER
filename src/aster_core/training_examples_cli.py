"""CLI for auditing ASTER's answer-bearing worked-example bank."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .training_examples import audit_example_bank, load_example_bank


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit ASTER's synthetic worked examples and source-gated code cases."
    )
    parser.add_argument("--bank", type=Path, help="Path to worked-example bank JSON")
    parser.add_argument("--output", type=Path, help="Optional JSON audit report path")
    args = parser.parse_args(argv)

    try:
        bank = load_example_bank(args.bank) if args.bank else load_example_bank()
        report = audit_example_bank(bank).to_dict()
    except ValueError as exc:
        report = {"specification_valid": False, "training_ready": False,
                  "errors": [str(exc)], "warnings": []}
    rendered = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if report.get("specification_valid") else 2


if __name__ == "__main__":
    raise SystemExit(main())
