"""Command-line entry point for reproducible ASTER planning demonstrations."""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import Sequence

from .engine import PlanRequest, WallPath, plan_print
from .profiles import load_printer_profiles


def _load_request(path: Path) -> tuple[str, PlanRequest]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read job file {path}: {exc}") from exc

    walls = tuple(
        WallPath(
            points_mm=tuple((float(point[0]), float(point[1])) for point in wall["points_mm"]),
            height_mm=float(wall["height_mm"]),
        )
        for wall in raw["wall_paths"]
    )
    request = PlanRequest(
        job_id=str(raw["job_id"]),
        wall_paths=walls,
        layer_height_mm=float(raw["layer_height_mm"]),
        bead_width_mm=float(raw["bead_width_mm"]),
        requested_speed_mm_s=float(raw["requested_speed_mm_s"]),
        floor_count=int(raw.get("floor_count", 1)),
    )
    return str(raw["printer_profile_id"]), request


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate a machine-neutral, time-stamped ASTER construction plan."
    )
    parser.add_argument("--job", type=Path, required=True, help="Path to a job JSON file")
    parser.add_argument(
        "--catalogue",
        type=Path,
        default=Path("data/printers/printer_profiles.json"),
        help="Path to the ASTER printer profile catalogue",
    )
    args = parser.parse_args(argv)

    try:
        profile_id, request = _load_request(args.job)
        profiles = load_printer_profiles(args.catalogue)
        if profile_id not in profiles:
            raise ValueError(f"Unknown printer profile: {profile_id}")
        plan = plan_print(request, profiles[profile_id])
    except (ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))

    print(json.dumps(asdict(plan), indent=2))
    return 2 if plan.status == "blocked" else 0


if __name__ == "__main__":
    raise SystemExit(main())
