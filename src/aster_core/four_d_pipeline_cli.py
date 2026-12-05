"""One-command ASTER resource-plan -> Gantt -> cinematic-scene rebuild."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

from .cinematic import build_cinematic_manifest
from .playback import evaluate_playback_state
from .resource_planning import replan_schedule_with_resources


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Rebuild ASTER's 4D programme and cinematic scene from one resource/method selection"
    )
    parser.add_argument("--workflow", required=True, help="Architectural/structural workflow JSON with schedule")
    parser.add_argument("--plan", required=True, help="Editable workforce, methods, equipment and productivity plan")
    parser.add_argument("--elements", required=True, help="Element geometry crosswalk JSON")
    parser.add_argument("--assets", help="Optional verified worker/machine/prop asset bindings and render profile")
    parser.add_argument("--output", required=True, help="Combined 4D project JSON output")
    parser.add_argument("--at-hours", type=float, default=0.0, help="Initial playback cursor in working hours")
    args = parser.parse_args()

    workflow = json.loads(Path(args.workflow).read_text(encoding="utf-8"))
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    elements_raw = json.loads(Path(args.elements).read_text(encoding="utf-8"))
    assets = json.loads(Path(args.assets).read_text(encoding="utf-8")) if args.assets else {}
    if not isinstance(workflow, dict) or not isinstance(workflow.get("schedule"), dict):
        raise ValueError("Workflow must contain a schedule object")
    if not isinstance(elements_raw, dict) or not isinstance(elements_raw.get("elements"), list):
        raise ValueError("Elements file must contain an elements list")
    if not isinstance(assets, dict):
        raise ValueError("Assets file must contain a JSON object")

    replanned = replan_schedule_with_resources(schedule=workflow["schedule"], plan=plan)
    schedule = replanned["schedule"]
    resource_plan = replanned["resource_plan"]
    project = workflow.get("project", {})
    project_name = str(project.get("project_name") or workflow.get("project_name") or project.get("project_id") or "ASTER project")
    scene = build_cinematic_manifest(
        schedule=schedule,
        elements=elements_raw["elements"],
        project_name=project_name,
        resource_plan=resource_plan,
        worker_assets=assets.get("worker_assets"),
        machine_assets=assets.get("machine_assets"),
        prop_assets=assets.get("prop_assets"),
        output_profile=assets.get("output_profile"),
    )
    playback = evaluate_playback_state(scene, args.at_hours * 3600.0)
    result = {
        "schema": "aster.four-d-project.v1",
        "project": workflow.get("project", {"project_name": project_name}),
        "schedule": schedule,
        "resource_plan": resource_plan,
        "cinematic_scene": scene,
        "playback_state": playback,
        "integration_contract": {
            "gantt_source": "schedule.events",
            "resource_controls_source": "resource_plan",
            "three_d_scene_source": "cinematic_scene",
            "playback_source": "playback_state; reevaluate at each simulation time",
            "same_selected_resource_plan_drives_schedule_and_scene": True,
        },
    }
    target = Path(args.output).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(target),
        "schedule_status": schedule["status"],
        "makespan_hours": schedule["makespan_hours"],
        "event_count": len(schedule["events"]),
        "worker_actor_request_count": len(scene["worker_actor_requests"]),
        "machine_request_count": len(scene["machine_asset_requests"]),
        "scene_validation": scene["validation"]["status"],
        "economy_status": resource_plan["economy_status"],
        "playback_time_hours": args.at_hours,
    }, indent=2))
    if schedule["status"] != "scheduled":
        return 2
    if scene["validation"]["status"] != "ready_for_scene_assembly":
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
