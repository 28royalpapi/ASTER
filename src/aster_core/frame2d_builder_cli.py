"""Build a Frame2D analysis model from a reviewed architectural structural grid."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .frame2d_builder import FrameBuilderError, build_frame2d_from_architectural_grid_file


def main(argv: Sequence[str] | None=None)->int:
    parser=argparse.ArgumentParser(
        description="Generate 2D frame analysis geometry from the architectural grid and explicit member section properties."
    )
    parser.add_argument("--project",type=Path,required=True)
    parser.add_argument("--scheme",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args(argv)
    try:
        result=build_frame2d_from_architectural_grid_file(args.project,args.scheme,args.output)
    except (OSError,ValueError,FrameBuilderError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "status":result["status"],
        "frame_axis":result["frame_axis"],
        "fixed_grid_line_coordinate_mm":result["fixed_grid_line_coordinate_mm"],
        "grid_line_index":result["grid_line_index"],
        "node_count":result["node_count"],
        "member_count":result["member_count"],
        "output":str(args.output),
        "warnings":result["warnings"],
    },indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
