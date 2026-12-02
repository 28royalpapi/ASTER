"""CLI for project-legend-driven reinforcement callout interpretation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .rebar_callouts import (
    RebarCalloutError,
    compare_longitudinal_area_to_required,
    parse_column_link_callout,
    parse_longitudinal_bar_callout,
)


def main(argv:Sequence[str]|None=None)->int:
    parser=argparse.ArgumentParser(
        description="Interpret reinforcement callouts only using an explicit project drawing legend."
    )
    parser.add_argument("--legend",type=Path,required=True)
    parser.add_argument("--longitudinal")
    parser.add_argument("--links")
    parser.add_argument("--required-area-mm2",type=float)
    parser.add_argument("--required-area-source")
    parser.add_argument("--output",type=Path,default=Path("build/rebar-callout-interpretation.json"))
    args=parser.parse_args(argv)
    if not args.longitudinal and not args.links:
        parser.error("provide --longitudinal and/or --links")
    try:
        legend=json.loads(args.legend.read_text(encoding="utf-8"))
        if not isinstance(legend,dict):
            raise RebarCalloutError("Project legend root must be an object")
        result={"schema_version":"1.0.0","status":"rebar_callout_interpretation_complete","interpretations":[]}
        longitudinal=None
        if args.longitudinal:
            longitudinal=parse_longitudinal_bar_callout(args.longitudinal,legend)
            result["interpretations"].append({"kind":"longitudinal_bars",**longitudinal.to_dict()})
        if args.links:
            links=parse_column_link_callout(args.links,legend)
            result["interpretations"].append({"kind":"transverse_links",**links.to_dict()})
        if args.required_area_mm2 is not None:
            if longitudinal is None:
                raise RebarCalloutError("--required-area-mm2 requires --longitudinal")
            result["longitudinal_area_comparison"]=compare_longitudinal_area_to_required(
                longitudinal,args.required_area_mm2,
                required_area_source_reference=args.required_area_source or "",
            )
        result["limitations"]=[
            "Callout meaning is interpreted only from the supplied project legend.",
            "No arrangement, cover, spacing, anchorage, lap, hook, link leg count or confinement zone is inferred unless separately evidenced.",
            "Area comparison is not a column design check or code compliance result.",
        ]
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    except (OSError,json.JSONDecodeError,ValueError,RebarCalloutError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "status":result["status"],
        "interpretations":len(result["interpretations"]),
        "output":str(args.output),
    },indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
