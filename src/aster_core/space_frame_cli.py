"""CLI for deterministic first-order 3D space-frame analysis."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .space_frame_analysis import analyse_space_frame


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run ASTER linear first-order 3D beam/column space-frame analysis."
    )
    parser.add_argument("--input", required=True, help="Reviewed space-frame model JSON")
    parser.add_argument("--output", help="Output JSON path; stdout if omitted")
    args = parser.parse_args()
    try:
        raw = json.loads(Path(args.input).expanduser().read_text(encoding="utf-8"))
        result = analyse_space_frame(raw)
        rendered = json.dumps(result, indent=2, ensure_ascii=False)
        if args.output:
            target = Path(args.output).expanduser().resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(rendered + "\n", encoding="utf-8")
            print(target)
        else:
            print(rendered)
    except (OSError, json.JSONDecodeError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
