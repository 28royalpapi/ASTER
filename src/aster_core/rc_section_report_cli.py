"""CLI for rendering a human-readable RC section response calculation report."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .rc_section_report import RCSectionReportError, render_rc_section_report_file


def main(argv:Sequence[str]|None=None)->int:
    parser=argparse.ArgumentParser(
        description="Render a human-readable calculation book from an ASTER RC section response JSON."
    )
    parser.add_argument("--input",type=Path,required=True)
    parser.add_argument("--output",type=Path,default=Path("build/rc-section-calculation-book.md"))
    args=parser.parse_args(argv)
    try:
        report=render_rc_section_report_file(args.input,args.output)
    except (OSError,ValueError,RCSectionReportError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "status":"rc_section_calculation_book_written",
        "output":str(args.output),
        "characters":len(report),
    },indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
