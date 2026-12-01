"""Export an ASTER building-workflow JSON result for the 4DBIM viewer."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence

from .fourdbim_export import write_4dbim_schedule
from .schedule_4d import Project4DSchedule, ScheduledEvent


def schedule_from_build_result(raw: dict[str, Any]) -> Project4DSchedule:
    """Reconstruct ASTER's serialised Project4DSchedule from a build result."""
    schedule_data = raw.get("schedule")
    if not isinstance(schedule_data, dict):
        raise ValueError("Input JSON does not contain an ASTER schedule object")
    events_raw = schedule_data.get("events")
    if not isinstance(events_raw, list):
        raise ValueError("ASTER schedule events must be a JSON array")
    if not all(isinstance(item, dict) for item in events_raw):
        raise ValueError("Each ASTER schedule event must be a JSON object")
    events = tuple(
        ScheduledEvent(
            event_id=str(item["event_id"]),
            element_id=str(item["element_id"]),
            phase=str(item["phase"]),
            action=str(item["action"]),
            start_offset_hours=(float(item["start_offset_hours"]) if item.get("start_offset_hours") is not None else None),
            end_offset_hours=(float(item["end_offset_hours"]) if item.get("end_offset_hours") is not None else None),
            duration_hours=(float(item["duration_hours"]) if item.get("duration_hours") is not None else None),
            prerequisites=tuple(str(x) for x in item.get("prerequisites", [])),
            resource_id=(str(item["resource_id"]) if item.get("resource_id") is not None else None),
            schedule_status=str(item["schedule_status"]),
        )
        for item in events_raw
    )
    return Project4DSchedule(
        schedule_id=str(schedule_data["schedule_id"]),
        events=events,
        status=str(schedule_data["status"]),
        issues=tuple(str(x) for x in schedule_data.get("issues", [])),
        makespan_hours=(float(schedule_data["makespan_hours"]) if schedule_data.get("makespan_hours") is not None else None),
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export an ASTER 4D build result to a 4DBIM-compatible JSON schedule."
    )
    parser.add_argument("--workflow", type=Path, required=True, help="JSON output from aster-build")
    parser.add_argument("--project-start", required=True, help="Project start date (YYYY-MM-DD)")
    parser.add_argument("--output", type=Path, required=True, help="Destination 4DBIM schedule JSON")
    parser.add_argument("--project-name", help="Optional display name; defaults to ASTER project name")
    parser.add_argument("--element-global-ids", type=Path, help="Optional JSON object mapping ASTER element IDs to IFC GlobalIds")
    args = parser.parse_args(argv)

    try:
        raw = json.loads(args.workflow.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("ASTER workflow JSON root must be an object")
        schedule = schedule_from_build_result(raw)
        name = args.project_name or str(raw.get("project_name") or raw.get("project_id") or "ASTER project")
        global_ids = None
        if args.element_global_ids:
            mapping = json.loads(args.element_global_ids.read_text(encoding="utf-8"))
            if not isinstance(mapping, dict) or not all(isinstance(k, str) for k in mapping):
                raise ValueError("Element-to-GlobalId mapping must be a JSON object")
            global_ids = mapping
        output = write_4dbim_schedule(
            schedule,
            args.output,
            project_name=name,
            project_start=args.project_start,
            element_global_ids=global_ids,
        )
        payload = json.loads(output.read_text(encoding="utf-8"))
        print(json.dumps({
            "status": schedule.status,
            "output": str(output),
            "viewer_tasks": len(payload["tasks"]),
            "ifc_links": len(payload["links"]),
            "aster_events_preserved": len(schedule.events),
        }, indent=2))
        return 0
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
