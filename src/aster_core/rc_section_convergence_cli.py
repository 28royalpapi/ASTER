"""CLI for mesh refinement convergence audit of RC fibre section response."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .rc_section_convergence import (
    RCSectionConvergenceError,
    audit_rc_section_mesh_convergence_file,
)


def _mesh(value:str)->tuple[int,int]:
    try:
        first,second=value.lower().split("x",1)
        return int(first),int(second)
    except (ValueError,AttributeError) as exc:
        raise argparse.ArgumentTypeError("mesh must be formatted NxM, for example 20x20") from exc


def main(argv:Sequence[str]|None=None)->int:
    parser=argparse.ArgumentParser(
        description="Compare RC fibre section N/Mx/My resultants across progressively refined meshes."
    )
    parser.add_argument("--input",type=Path,required=True)
    parser.add_argument("--mesh",type=_mesh,action="append",required=True,help="Mesh level NxM; repeat at least twice.")
    parser.add_argument("--tolerance",type=float,default=1e-3)
    parser.add_argument("--output",type=Path,default=Path("build/rc-section-mesh-convergence.json"))
    args=parser.parse_args(argv)
    try:
        report=audit_rc_section_mesh_convergence_file(args.input,args.output,args.mesh,relative_tolerance=args.tolerance)
    except (OSError,ValueError,RCSectionConvergenceError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "status":report["status"],
        "section_id":report["section_id"],
        "mesh_levels":[[x["mesh_nx"],x["mesh_ny"]] for x in report["mesh_runs"]],
        "comparisons":len(report["refinement_comparisons"]),
        "output":str(args.output),
    },indent=2))
    return 0 if report["status"]=="mesh_converged" else 2


if __name__=="__main__":
    raise SystemExit(main())
