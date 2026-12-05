"""CLI for resource-aware schedule recalculation."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from .resource_planning import replan_schedule_with_resources


def main() -> int:
    parser = argparse.ArgumentParser(description="Recalculate ASTER's 4D schedule from selected workforce and equipment")
    parser.add_argument("--workflow", required=True, help="Existing ASTER workflow JSON containing a schedule")
    parser.add_argument("--plan", required=True, help="Editable crew, method, equipment and productivity choices JSON")
    parser.add_argument("--output", required=True, help="Replanned workflow JSON consumed by aster-cinematic")
    args = parser.parse_args()
    workflow = json.loads(Path(args.workflow).read_text(encoding="utf-8"))
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    if not isinstance(workflow, dict) or not isinstance(workflow.get("schedule"), dict):
        raise ValueError("Workflow file must contain a schedule object")
    result = replan_schedule_with_resources(schedule=workflow["schedule"], plan=plan)
    output = dict(workflow)
    output["schedule"] = result["schedule"]
    output["resource_plan"] = result["resource_plan"]
    target = Path(args.output).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(target),
        "schedule_status": result["schedule"]["status"],
        "makespan_hours": result["schedule"]["makespan_hours"],
        "events": len(result["schedule"]["events"]),
        "economy_status": result["resource_plan"]["economy_status"],
        "cost_estimate": result["resource_plan"]["cost_estimate"],
        "issues": result["resource_plan"]["issues"]
    }, indent=2))
    return 0 if result["schedule"]["status"] == "scheduled" else 2


if __name__ == "__main__":
    raise SystemExit(main())
