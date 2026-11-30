"""Project-wide 4D construction event scheduler.

Schedules event graphs from explicit durations and dependencies. It does not
invent curing times, crane availability, crew productivity or machine speeds.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .construction import ConstructionEvent, validate_event_dependencies


@dataclass(frozen=True)
class ScheduledEvent:
    event_id: str
    element_id: str
    phase: str
    action: str
    start_offset_hours: float | None
    end_offset_hours: float | None
    duration_hours: float | None
    prerequisites: tuple[str, ...]
    resource_id: str | None
    schedule_status: str


@dataclass(frozen=True)
class Project4DSchedule:
    schedule_id: str
    events: tuple[ScheduledEvent, ...]
    status: str
    issues: tuple[str, ...]
    makespan_hours: float | None


def schedule_construction_events(
    *,
    schedule_id: str,
    events: Iterable[ConstructionEvent],
    resource_assignments: dict[str, str] | None = None,
) -> Project4DSchedule:
    """Schedule a dependency graph with optional exclusive resources.

    Independent work can overlap. Events sharing a resource are serialized in
    input order (e.g. one physical printer cannot print two elements at once).
    If an event's duration is unknown, dependent events and later users of the
    same exclusive resource receive unknown absolute times.
    """
    items = tuple(events)
    if not schedule_id.strip():
        raise ValueError("schedule_id must not be empty")
    if not items:
        return Project4DSchedule(schedule_id, (), "empty", (), 0.0)

    issues = list(validate_event_dependencies(items))
    ids = [item.event_id for item in items]
    if len(ids) != len(set(ids)):
        return Project4DSchedule(
            schedule_id, (), "invalid", tuple(dict.fromkeys(issues)), None
        )
    if issues:
        return Project4DSchedule(
            schedule_id, (), "invalid", tuple(dict.fromkeys(issues)), None
        )

    by_id = {item.event_id: item for item in items}
    index = {item.event_id: position for position, item in enumerate(items)}
    remaining = set(by_id)
    ordered: list[ConstructionEvent] = []
    completed: set[str] = set()
    while remaining:
        ready = [
            by_id[event_id] for event_id in remaining
            if all(dependency in completed for dependency in by_id[event_id].prerequisites)
        ]
        if not ready:
            return Project4DSchedule(
                schedule_id, (), "invalid",
                ("Dependency graph cannot be topologically sorted.",), None
            )
        ready.sort(key=lambda event: index[event.event_id])
        for event in ready:
            ordered.append(event)
            completed.add(event.event_id)
            remaining.remove(event.event_id)

    resources = resource_assignments or {}
    resource_available: dict[str, float | None] = {}
    scheduled: dict[str, ScheduledEvent] = {}
    for event in ordered:
        dependency_ends: list[float] = []
        dependency_time_known = True
        for dependency in event.prerequisites:
            predecessor = scheduled[dependency]
            if predecessor.end_offset_hours is None:
                dependency_time_known = False
            else:
                dependency_ends.append(predecessor.end_offset_hours)

        start: float | None
        if dependency_time_known:
            start = max(dependency_ends, default=0.0)
        else:
            start = None

        resource_id = resources.get(event.event_id)
        if resource_id:
            if resource_id in resource_available:
                available = resource_available[resource_id]
                if available is None:
                    start = None
                elif start is not None:
                    start = max(start, available)
            # A resource whose previous event had unknown duration remains
            # blocked for subsequent events unless a new explicit availability
            # constraint is provided in a later version of the scheduler.

        duration = event.duration_hours
        if duration is not None and duration < 0:
            raise ValueError(f"Negative duration on event {event.event_id}")
        end = start + duration if start is not None and duration is not None else None
        if start is not None and duration is None:
            event_status = "duration_unknown"
        elif start is None:
            event_status = "start_unknown"
        else:
            event_status = "scheduled"

        scheduled_item = ScheduledEvent(
            event_id=event.event_id,
            element_id=event.element_id,
            phase=event.phase,
            action=event.action,
            start_offset_hours=start,
            end_offset_hours=end,
            duration_hours=duration,
            prerequisites=event.prerequisites,
            resource_id=resource_id,
            schedule_status=event_status,
        )
        scheduled[event.event_id] = scheduled_item
        if resource_id:
            resource_available[resource_id] = end

    output = tuple(scheduled[event.event_id] for event in ordered)
    unknown = [item for item in output if item.start_offset_hours is None or item.end_offset_hours is None]
    makespan = max((item.end_offset_hours for item in output if item.end_offset_hours is not None), default=0.0)
    status = "scheduled" if not unknown else "partially_scheduled"
    if unknown:
        issues.append(
            "One or more events have unknown start or end times because a required duration is missing or an upstream event is not timed."
        )
    return Project4DSchedule(
        schedule_id=schedule_id,
        events=output,
        status=status,
        issues=tuple(dict.fromkeys(issues)),
        makespan_hours=makespan if not unknown else None,
    )
