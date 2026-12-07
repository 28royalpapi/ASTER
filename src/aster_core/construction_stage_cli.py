"""CLI for evidence-gated ASTER construction-stage readiness evaluation.

A successful result means only that the submitted evidence set is complete enough
to be presented for professional sign-off. It never approves or releases work.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .construction_stages import (
    evaluate_construction_stage_release,
    load_superstructure_construction_curriculum,
)


def _read_json(path: str | Path) -> dict[str, Any]:
    source = Path(path).expanduser()
    try:
        value = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read stage-evidence JSON {source}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("Stage-evidence JSON root must be an object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate ASTER construction-stage evidence. "
            "This command never issues professional or regulatory release."
        )
    )
    parser.add_argument(
        "--input",
        required=True,
        help="JSON containing stage_id, completed_stage_ids and evidence records.",
    )
    parser.add_argument(
        "--curriculum",
        help="Optional path to an alternate ASTER construction curriculum JSON.",
    )
    parser.add_argument(
        "--output",
        help="Optional JSON output path; stdout is used when omitted.",
    )
    args = parser.parse_args()

    try:
        raw = _read_json(args.input)
        if "stage_id" not in raw:
            raise ValueError("Stage-evidence input must include stage_id")
        completed = raw.get("completed_stage_ids", [])
        evidence = raw.get("evidence", {})
        if not isinstance(completed, list) or not all(
            isinstance(item, str) for item in completed
        ):
            raise ValueError("completed_stage_ids must be a list of stage ID strings")
        if not isinstance(evidence, dict):
            raise ValueError("evidence must be an object keyed by evidence ID")
        curriculum = (
            load_superstructure_construction_curriculum(args.curriculum)
            if args.curriculum
            else None
        )
        result = evaluate_construction_stage_release(
            stage_id=str(raw["stage_id"]),
            evidence=evidence,
            completed_stage_ids=set(completed),
            curriculum=curriculum,
        )
    except (KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
        return 2

    payload = asdict(result)
    payload["ready_for_professional_signoff"] = result.ready_for_professional_signoff
    payload["released"] = False
    rendered = json.dumps(payload, indent=2, ensure_ascii=False)

    if args.output:
        target = Path(args.output).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(rendered + "\n", encoding="utf-8")
        print(str(target))
    else:
        print(rendered)

    # Exit 0 means ready for professional sign-off, not approved/released.
    return 0 if result.ready_for_professional_signoff else 2


if __name__ == "__main__":
    raise SystemExit(main())
