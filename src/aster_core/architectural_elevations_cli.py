"""CLI for generating front/rear/left/right architectural facade elevations."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .architectural_elevations import (
    ArchitecturalElevationError,
    generate_four_facade_elevations_file,
)


def main(argv:Sequence[str]|None=None)->int:
    parser=argparse.ArgumentParser(
        description="Generate four facade elevation SVGs and a semantic JSON report from reviewed ASTER architectural BIM."
    )
    parser.add_argument("--project",type=Path,required=True)
    parser.add_argument("--output-dir",type=Path,default=Path("build/facades"))
    parser.add_argument("--alignment-tolerance-mm",type=float,default=5.0)
    args=parser.parse_args(argv)
    try:
        result=generate_four_facade_elevations_file(
            args.project,args.output_dir,
            alignment_tolerance_mm=args.alignment_tolerance_mm,
        )
    except (OSError,ValueError,ArchitecturalElevationError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "status":result["status"],
        "facades":{
            key:{
                "status":item["status"],
                "wall_count":item["wall_count"],
                "opening_count":item["opening_count"],
            }
            for key,item in result["facades"].items()
        },
        "output_dir":str(args.output_dir),
    },indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
