"""Export ASTER's evidence-aware schedule to the 4DBIM JSON interchange format.

4DBIM currently consumes calendar dates, while ASTER schedules in hours. This
adapter therefore emits day-resolution tasks for playback and preserves exact
hour offsets, unknown-duration events, dependencies and schedule issues in the
ASTER metadata extension. It never fabricates dates for untimed events.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Mapping

from .schedule_4d import Project4DSchedule

_IFC_GLOBAL_ID = re.compile(r"^[0-9A-Za-z_$]{22}$")


def _as_date(value: date | str) -> date:
    if isinstance(value, datetime):
        raise TypeError("project_start must be a date, not a datetime")
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("project_start must be an ISO date (YYYY-MM-DD)") from exc


def to_4dbim_schedule(
    schedule: Project4DSchedule,
    *,
    project_name: str,
    project_start: date | str,
    element_global_ids: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """Convert an ASTER project schedule into 4DBIM's {tasks, links} JSON.

    Only events with known start and end times become 4DBIM tasks because its
    current importer requires both calendar dates. Untimed events remain fully
    represented in meta.asterEventDataJson instead of receiving guessed dates.

    element_global_ids must explicitly map ASTER element IDs to IFC GlobalIds.
    Only valid 22-character IFC compressed GUIDs are exported as element links.
    """
    if schedule.status == "invalid":
        raise ValueError("Cannot export an invalid ASTER schedule")
    name = project_name.strip()
    if not name:
        raise ValueError("project_name must not be empty")
    origin = _as_date(project_start)
    global_ids = element_global_ids or {}

    all_events: list[dict[str, object]] = []
    timed_events = []
    for event in schedule.events:
        start = event.start_offset_hours
        end = event.end_offset_hours
        duration = event.duration_hours
        if duration is not None and duration < 0:
            raise ValueError(f"Negative duration on event {event.event_id}")
        start_date = origin + timedelta(hours=start) if start is not None else None
        end_date = origin + timedelta(hours=end) if end is not None else None
        record: dict[str, object] = {
            "eventId": event.event_id,
            "elementId": event.element_id,
            "phase": event.phase,
            "action": event.action,
            "startOffsetHours": start,
            "endOffsetHours": end,
            "durationHours": duration,
            "prerequisites": list(event.prerequisites),
            "resourceId": event.resource_id,
            "scheduleStatus": event.schedule_status,
            "viewerTaskIncluded": start_date is not None and end_date is not None,
        }
        all_events.append(record)
        if start_date is not None and end_date is not None:
            timed_events.append((event, start_date, end_date))

    timed_ids = {event.event_id for event, _, _ in timed_events}
    tasks: list[dict[str, object]] = []
    links: list[dict[str, object]] = []
    latest_finish = origin
    for event, start_date, end_date in timed_events:
        if end_date < start_date:
            raise ValueError(f"Event {event.event_id} ends before it starts")
        latest_finish = max(latest_finish, end_date)
        description_parts = [
            f"ASTER element: {event.element_id}",
            f"Phase: {event.phase}",
        ]
        if event.resource_id:
            description_parts.append(f"Resource: {event.resource_id}")
        tasks.append({
            "id": event.event_id,
            "code": event.phase,
            "name": event.action,
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
            "progress": 0,
            "status": "not_started",
            "description": " | ".join(description_parts),
            "predecessors": [item for item in event.prerequisites if item in timed_ids],
        })
        global_id = global_ids.get(event.element_id, "")
        if isinstance(global_id, str) and _IFC_GLOBAL_ID.fullmatch(global_id):
            links.append({
                "id": f"ASTER:{event.event_id}:{global_id}",
                "taskId": event.event_id,
                "globalId": global_id,
                "lagDays": 0,
                "appearance": "grow",
                "matchMethod": "imported",
                "confidence": 1,
            })

    # 4DBIM's current Task importer requires calendar dates. Keep the precise
    # ASTER hour-level truth alongside the viewer-compatible date projection.
    metadata = {
        "asterSource": "ASTER",
        "asterScheduleId": schedule.schedule_id,
        "asterScheduleStatus": schedule.status,
        "asterTimeResolution": "4DBIM calendar-day projection; exact ASTER hour offsets retained",
        "asterMakespanHours": schedule.makespan_hours,
        "asterIssuesJson": json.dumps(list(schedule.issues), separators=(",", ":")),
        "asterEventDataJson": json.dumps(all_events, separators=(",", ":")),
    }
    return {
        "id": schedule.schedule_id,
        "name": name,
        "description": "ASTER-generated construction sequence. Calendar dates are a day-resolution projection; consult ASTER event metadata for exact hour offsets and untimed work.",
        "projectStart": origin.isoformat(),
        "projectEnd": latest_finish.isoformat(),
        "tasks": tasks,
        "links": links,
        "meta": metadata,
    }


def write_4dbim_schedule(
    schedule: Project4DSchedule,
    output_path: str | Path,
    *,
    project_name: str,
    project_start: date | str,
    element_global_ids: Mapping[str, str] | None = None,
) -> Path:
    """Write a 4DBIM-compatible JSON file and return its resolved path."""
    payload = to_4dbim_schedule(
        schedule,
        project_name=project_name,
        project_start=project_start,
        element_global_ids=element_global_ids,
    )
    destination = Path(output_path).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return destination
