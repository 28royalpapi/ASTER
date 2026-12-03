"""CLI for reviewable parallel-wall boundary candidates from calibrated PDF geometry."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .pdf_wall_candidates import VectorLineworkError, detect_wall_pairs_file


def main(argv: Sequence[str] | None = None) -> int:
    parser=argparse.ArgumentParser(
        description="Detect parallel line pairs that may represent architectural wall boundaries."
    )
    parser.add_argument("--calibrated",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--min-wall-thickness-mm",type=float,default=75.0)
    parser.add_argument("--max-wall-thickness-mm",type=float,default=450.0)
    parser.add_argument("--min-overlap-mm",type=float,default=300.0)
    parser.add_argument("--min-overlap-ratio",type=float,default=0.60)
    parser.add_argument("--parallel-tolerance-degrees",type=float,default=1.5)
    parser.add_argument("--min-segment-length-mm",type=float,default=300.0)
    parser.add_argument("--max-pair-comparisons",type=int,default=5_000_000)
    args=parser.parse_args(argv)
    try:
        result=detect_wall_pairs_file(
            args.calibrated,args.output,
            min_wall_thickness_mm=args.min_wall_thickness_mm,
            max_wall_thickness_mm=args.max_wall_thickness_mm,
            min_overlap_mm=args.min_overlap_mm,
            min_overlap_ratio=args.min_overlap_ratio,
            parallel_tolerance_degrees=args.parallel_tolerance_degrees,
            min_segment_length_mm=args.min_segment_length_mm,
            max_pair_comparisons=args.max_pair_comparisons,
        )
    except (OSError,ValueError,VectorLineworkError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "status":result["status"],
        "line_segment_count":result["line_segment_count"],
        "pair_comparisons":result["pair_comparisons"],
        "candidate_count":result["candidate_count"],
        "output":str(args.output),
    },indent=2))
    return 0 if result["status"]=="candidate_detection_complete" else 2


if __name__=="__main__":
    raise SystemExit(main())
