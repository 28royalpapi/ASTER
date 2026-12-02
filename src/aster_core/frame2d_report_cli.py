"""CLI for generating reproducible Frame2D calculation books."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .frame2d_report import FrameReportError, render_frame2d_calculation_book_file


def main(argv: Sequence[str] | None=None)->int:
    parser=argparse.ArgumentParser(
        description="Create a human-readable calculation book from an ASTER Frame2D results JSON."
    )
    parser.add_argument("--input",type=Path,required=True)
    parser.add_argument("--output",type=Path,default=Path("build/frame2d-calculation-book.md"))
    args=parser.parse_args(argv)
    try:
        markdown=render_frame2d_calculation_book_file(args.input,args.output)
    except (OSError,ValueError,FrameReportError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "status":"calculation_book_written",
        "output":str(args.output),
        "characters":len(markdown),
    },indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
