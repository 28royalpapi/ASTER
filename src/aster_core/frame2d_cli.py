"""CLI for transparent deterministic 2D elastic frame analysis."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .frame2d import FrameAnalysisError, analyze_frame2d_file


def main(argv: Sequence[str] | None = None) -> int:
    parser=argparse.ArgumentParser(
        description="Analyse a linear-elastic 2D plane frame and export reactions, displacements and member end forces."
    )
    parser.add_argument("--input",type=Path,required=True,help="ASTER Frame2D JSON model with explicit units.")
    parser.add_argument("--output",type=Path,default=Path("build/frame2d-results.json"))
    parser.add_argument("--free-dof-limit",type=int,default=300)
    args=parser.parse_args(argv)
    try:
        report=analyze_frame2d_file(args.input,args.output,free_dof_limit=args.free_dof_limit)
    except (OSError,ValueError,FrameAnalysisError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "status":report["status"],
        "solver_id":report["solver_id"],
        "nodes":report["input_summary"]["node_count"],
        "members":report["input_summary"]["member_count"],
        "load_cases":report["input_summary"]["load_case_count"],
        "load_combinations":report["input_summary"]["load_combination_count"],
        "output":str(args.output),
        "limitations":report["limitations"],
    },indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
