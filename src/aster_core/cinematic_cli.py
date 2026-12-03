"""Command-line entry point for ASTER's cinematic scene manifest."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from .cinematic import build_cinematic_manifest, load_workflow_schedule, write_cinematic_manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Build an ASTER construction-cinematic manifest for O3DE")
    parser.add_argument("--workflow", required=True, help="JSON output from aster-build")
    parser.add_argument("--elements", required=True, help="JSON with explicit ASTER element/geometry crosswalk")
    parser.add_argument("--assets", help="Optional actor, machine and event-to-machine asset mappings")
    parser.add_argument("--library", help="Optional replacement cinematic library JSON")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    schedule, project_name = load_workflow_schedule(args.workflow)
    workflow_doc = json.loads(Path(args.workflow).read_text(encoding="utf-8"))
    elements_doc = json.loads(Path(args.elements).read_text(encoding="utf-8"))
    elements = elements_doc.get("elements") if isinstance(elements_doc, dict) else None
    if not isinstance(elements, list):
        raise ValueError("Element crosswalk must contain an elements array")
    assets = json.loads(Path(args.assets).read_text(encoding="utf-8")) if args.assets else {}
    manifest = build_cinematic_manifest(schedule=schedule, elements=elements, project_name=project_name,
        library_path=args.library, worker_assets=assets.get("worker_roles", {}),
        machine_assets=assets.get("machine_profiles", {}),
        prop_assets=assets.get("shared_equipment", {}),
        event_machine_profiles=assets.get("event_machine_profiles", {}),
        output_profile=assets.get("output_profile", {}),
        resource_plan=workflow_doc.get("resource_plan", {}))
    output = write_cinematic_manifest(manifest, args.output)
    print(json.dumps({"output": str(output), "events": len(manifest["construction_events"]),
        "shots": len(manifest["camera_shots"]), "actors": len(manifest["worker_actor_requests"]),
        "machines": len(manifest["machine_asset_requests"]), "validation": manifest["validation"]}, indent=2))
    return 0 if manifest["validation"]["status"] == "ready_for_scene_assembly" else 2


if __name__ == "__main__":
    raise SystemExit(main())
