"""CLI for local mesh-to-4D simulation planning."""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import Sequence

from .mesh_io import load_mesh
from .mesh_toolpath import plan_mesh_for_simulation
from .profiles import load_printer_profiles


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Import an OBJ/STL mesh locally and build a time-stamped ASTER slice preview."
    )
    parser.add_argument("--mesh", type=Path, required=True)
    parser.add_argument("--job-id", default="aster-mesh-preview")
    parser.add_argument("--profile", required=True, help="Exact printer profile ID")
    parser.add_argument("--catalogue", type=Path, default=Path("data/printers/printer_profiles.json"))
    parser.add_argument("--unit-scale-to-mm", type=float, required=True,
                        help="Explicit source-unit to millimetre scale; OBJ/STL do not define units")
    parser.add_argument("--layer-height-mm", type=float, required=True)
    parser.add_argument("--first-layer-height-mm", type=float)
    parser.add_argument("--bead-width-mm", type=float, required=True)
    parser.add_argument("--deposition-speed-mm-s", type=float, required=True)
    parser.add_argument("--infill-spacing-mm", type=float, help="Enable geometric scanline infill at this spacing")
    parser.add_argument("--infill-angle-degrees", type=float, default=0.0)
    args = parser.parse_args(argv)

    try:
        profiles = load_printer_profiles(args.catalogue)
        if args.profile not in profiles:
            raise ValueError(f"Unknown printer profile: {args.profile}")
        mesh = load_mesh(args.mesh, unit_scale_to_mm=args.unit_scale_to_mm)
        plan = plan_mesh_for_simulation(
            job_id=args.job_id,
            mesh=mesh,
            printer=profiles[args.profile],
            layer_height_mm=args.layer_height_mm,
            first_layer_height_mm=args.first_layer_height_mm,
            bead_width_mm=args.bead_width_mm,
            deposition_speed_mm_s=args.deposition_speed_mm_s,
            infill_spacing_mm=args.infill_spacing_mm,
            infill_angle_degrees=args.infill_angle_degrees,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    print(json.dumps(asdict(plan), indent=2))
    return 2 if plan.status == "blocked" else 0


if __name__ == "__main__":
    raise SystemExit(main())
