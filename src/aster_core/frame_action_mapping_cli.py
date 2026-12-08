"""Map analysed frame-member end actions to oriented column segment actions."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .frame_action_mapping import map_space_frame_actions_to_column_segments


def _read(path: str) -> dict:
    try:
        value = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read JSON file {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Map 3D frame member-end forces into explicitly oriented column design axes."
    )
    parser.add_argument("--frame-result", required=True, help="aster_space_frame_result_v1 JSON")
    parser.add_argument("--bindings", required=True, help="JSON object with a bindings array")
    parser.add_argument("--output", help="Mapped frame_actions JSON path; stdout if omitted")
    args = parser.parse_args()
    try:
        result = _read(args.frame_result)
        binding_data = _read(args.bindings)
        bindings = binding_data.get("bindings")
        if not isinstance(bindings, list):
            raise ValueError("Bindings JSON must contain a bindings array")
        actions = map_space_frame_actions_to_column_segments(
            space_frame_result=result,
            bindings=bindings,
        )
        rendered = json.dumps({"frame_actions": actions}, indent=2, ensure_ascii=False)
        if args.output:
            target = Path(args.output).expanduser().resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(rendered + "\n", encoding="utf-8")
            print(target)
        else:
            print(rendered)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
