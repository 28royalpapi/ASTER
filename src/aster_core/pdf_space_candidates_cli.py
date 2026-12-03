"""CLI for reviewable room/space polygon candidates from calibrated PDF vectors."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .pdf_space_candidates import SpaceBoundaryError, detect_space_boundary_candidates_file


def main(argv: Sequence[str] | None=None)->int:
    parser=argparse.ArgumentParser(
        description="Find plausible closed room/space boundaries in calibrated PDF vector geometry."
    )
    parser.add_argument("--calibrated",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--min-area-m2",type=float,default=1.0)
    parser.add_argument("--max-area-m2",type=float,default=1000.0)
    parser.add_argument("--min-perimeter-m",type=float,default=3.0)
    parser.add_argument("--max-vertices",type=int,default=500)
    parser.add_argument("--max-candidates",type=int,default=10000)
    args=parser.parse_args(argv)
    try:
        result=detect_space_boundary_candidates_file(
            args.calibrated,args.output,
            min_area_m2=args.min_area_m2,
            max_area_m2=args.max_area_m2,
            min_perimeter_m=args.min_perimeter_m,
            max_vertices=args.max_vertices,
            max_candidates=args.max_candidates,
        )
    except (OSError,ValueError,SpaceBoundaryError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "status":result["status"],
        "candidate_count":result["candidate_count"],
        "rejection_counts":result["rejection_counts"],
        "output":str(args.output),
    },indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
