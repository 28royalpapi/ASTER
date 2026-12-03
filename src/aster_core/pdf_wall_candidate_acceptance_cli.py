"""CLI for explicit human review and acceptance of PDF wall candidates."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .pdf_wall_candidate_acceptance import (
    WallCandidateAcceptanceError,
    promote_wall_candidates_file,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser=argparse.ArgumentParser(
        description="Promote only explicitly approved PDF wall candidates into an ASTER architectural BIM project."
    )
    parser.add_argument("--project",type=Path,required=True)
    parser.add_argument("--candidates",type=Path,required=True)
    parser.add_argument("--decisions",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args(argv)
    try:
        result=promote_wall_candidates_file(args.project,args.candidates,args.decisions,args.output)
    except (OSError,ValueError,WallCandidateAcceptanceError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "status":result["status"],
        "added_walls":len(result["added_walls"]),
        "rejected_candidates":len(result["rejected_candidate_ids"]),
        "pending_candidates":len(result["pending_candidate_ids"]),
        "output":str(args.output),
        "warnings":result["warnings"],
    },indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
