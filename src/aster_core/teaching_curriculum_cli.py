"""CLI to inspect and follow ASTER's ordered engineering teaching curriculum."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .teaching_curriculum import (
    DEFAULT_TEACHING_CURRICULUM_PATH,
    audit_teaching_curriculum,
    load_teaching_curriculum,
    select_next_lesson,
)


def _load_mastery(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read mastery state: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Mastery state must be a JSON object mapping lesson IDs to status")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit or follow ASTER's prerequisite-gated structural engineering lessons."
    )
    parser.add_argument("--curriculum", type=Path, default=DEFAULT_TEACHING_CURRICULUM_PATH)
    parser.add_argument("--audit", action="store_true", help="Audit curriculum structure and prerequisites.")
    parser.add_argument("--lesson", help="Print one lesson by exact lesson ID.")
    parser.add_argument("--next", action="store_true", help="Print the next unmastered lesson whose prerequisites passed.")
    parser.add_argument("--mastery", type=Path, help="JSON mapping lesson IDs to 'passed' or other status.")
    args = parser.parse_args(argv)

    try:
        raw = load_teaching_curriculum(args.curriculum)
        audit = audit_teaching_curriculum(raw)
        if args.audit:
            print(json.dumps(audit.to_dict(), indent=2, sort_keys=True))
            return 0 if audit.specification_valid else 1

        if args.lesson:
            lesson = next(
                (item for item in raw.get("lessons", [])
                 if isinstance(item, dict) and item.get("lesson_id") == args.lesson),
                None,
            )
            if lesson is None:
                parser.error(f"Unknown lesson ID: {args.lesson}")
            output = dict(lesson)
            if output.get("standards_scope") == "code_dependent":
                output["project_code_execution_status"] = (
                    "blocked_until_licensed_edition_and_national_parameters_are_verified"
                )
            print(json.dumps(output, indent=2, sort_keys=True))
            return 0

        if args.next:
            mastery = _load_mastery(args.mastery)
            lesson = select_next_lesson(raw, mastery)
            if lesson is None:
                print(json.dumps({"status": "no_unmastered_lesson_with_satisfied_prerequisites"}))
            else:
                print(json.dumps(lesson, indent=2, sort_keys=True))
            return 0

        parser.print_help()
        return 0
    except ValueError as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
