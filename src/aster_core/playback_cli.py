"""CLI for inspecting ASTER 4D playback at an exact simulation time."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from .playback import evaluate_playback_state


def main() -> int:
    parser=argparse.ArgumentParser(description="Evaluate active ASTER 4D scene state at a simulation timestamp")
    parser.add_argument("--manifest",required=True,help="aster.cinematic.scene.v1 JSON manifest")
    parser.add_argument("--time-seconds",required=True,type=float,help="Simulation time offset in seconds")
    parser.add_argument("--output",help="Optional JSON destination; stdout is used when omitted")
    args=parser.parse_args()
    manifest=json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    state=evaluate_playback_state(manifest,args.time_seconds)
    rendered=json.dumps(state,indent=2,ensure_ascii=False)
    if args.output:
        target=Path(args.output).expanduser().resolve()
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(rendered+"\n",encoding="utf-8")
        print(str(target))
    else:
        print(rendered)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
