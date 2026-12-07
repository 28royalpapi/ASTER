"""Command-line entry point for ASTER's first BS 8110 column-design engine."""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .column_design import ColumnDesignRequest, design_rectangular_rc_column


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Run a preliminary rectangular RC column design check to the "
            "explicit BS 8110-1:1997 profile. This is not an approval or "
            "issue-for-construction design."
        )
    )
    parser.add_argument("--input", required=True, help="Column design input JSON.")
    parser.add_argument("--output", help="Optional output JSON path; stdout if omitted.")
    args = parser.parse_args()

    source = Path(args.input).expanduser()
    try:
        raw: dict[str, Any] = json.loads(source.read_text(encoding="utf-8"))
        for key in (
            "link_available_diameters_mm",
            "longitudinal_available_diameters_mm",
            "allowed_longitudinal_bar_counts",
        ):
            if key in raw:
                raw[key] = tuple(raw[key])
        request = ColumnDesignRequest(**raw)
        result = design_rectangular_rc_column(request)
    except (OSError, json.JSONDecodeError, TypeError, ValueError, KeyError) as exc:
        parser.error(f"Invalid column design input: {exc}")
        return 2

    payload = result.to_dict()
    rendered = json.dumps(payload, indent=2, ensure_ascii=False)
    if args.output:
        target = Path(args.output).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(rendered + "\n", encoding="utf-8")
        print(str(target))
    else:
        print(rendered)

    # Exit 0 means the supported preliminary checks passed; it never means
    # professional approval or issue-for-construction release.
    return 0 if result.status == "preliminary_member_check_pass_engineering_review_required" else 2


if __name__ == "__main__":
    raise SystemExit(main())
