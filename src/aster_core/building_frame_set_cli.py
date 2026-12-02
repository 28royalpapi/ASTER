"""CLI for coordinated independent 2D frame analyses across building grid lines."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .building_frame_set import BuildingFrameSetError, analyse_building_frame_set_file


def main(argv:Sequence[str]|None=None)->int:
    parser=argparse.ArgumentParser(
        description="Build and analyse explicitly selected X/Y elevation frames across the architectural structural grid."
    )
    parser.add_argument("--project",type=Path,required=True)
    parser.add_argument("--scheme",type=Path,required=True)
    parser.add_argument("--output",type=Path,default=Path("build/building-frame-set.json"))
    parser.add_argument("--free-dof-limit",type=int,default=300)
    args=parser.parse_args(argv)
    try:
        report=analyse_building_frame_set_file(
            args.project,args.scheme,args.output,free_dof_limit=args.free_dof_limit
        )
    except (OSError,ValueError,BuildingFrameSetError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "status":report["status"],
        "selected_frame_count":report["selected_frame_count"],
        "excluded_grid_line_count":report["excluded_grid_line_count"],
        "grid_line_coverage":report["grid_line_coverage"],
        "output":str(args.output),
        "engineering_use_status":report["engineering_use_status"],
    },indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
