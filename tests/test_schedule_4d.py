from aster_core.construction import ConstructionEvent
from aster_core.schedule_4d import schedule_construction_events


def event(event_id, duration, prerequisites=(), phase="build"):
    return ConstructionEvent(
        event_id=event_id, phase=phase, element_id=event_id,
        action=event_id, start_offset_hours=None, duration_hours=duration,
        prerequisites=tuple(prerequisites)
    )


def test_4d_scheduler_overlaps_independent_events_and_joins_dependencies():
    result = schedule_construction_events(
        schedule_id="parallel-demo",
        events=(
            event("foundation", 10),
            event("offsite-precast", 8),
            event("erection", 4, ("foundation", "offsite-precast")),
        )
    )
    timeline = {item.event_id: item for item in result.events}
    assert result.status == "scheduled"
    assert timeline["foundation"].start_offset_hours == 0
    assert timeline["offsite-precast"].start_offset_hours == 0
    assert timeline["erection"].start_offset_hours == 10
    assert result.makespan_hours == 14


def test_4d_scheduler_serializes_events_using_same_printer():
    result = schedule_construction_events(
        schedule_id="one-printer",
        events=(event("wall-ground", 2), event("wall-upper", 3)),
        resource_assignments={
            "wall-ground": "printer-01",
            "wall-upper": "printer-01"
        }
    )
    timeline = {item.event_id: item for item in result.events}
    assert timeline["wall-ground"].start_offset_hours == 0
    assert timeline["wall-ground"].end_offset_hours == 2
    assert timeline["wall-upper"].start_offset_hours == 2
    assert result.makespan_hours == 5


def test_4d_scheduler_keeps_unknown_duration_and_downstream_time_unknown():
    result = schedule_construction_events(
        schedule_id="unknown-curing",
        events=(
            event("print", 4),
            event("cure", None, ("print",), "curing"),
            event("strip", 1, ("cure",), "handover")
        )
    )
    timeline = {item.event_id: item for item in result.events}
    assert result.status == "partially_scheduled"
    assert timeline["print"].end_offset_hours == 4
    assert timeline["cure"].start_offset_hours == 4
    assert timeline["cure"].end_offset_hours is None
    assert timeline["strip"].start_offset_hours is None
    assert result.makespan_hours is None


def test_4d_scheduler_serializes_shared_resource_after_unknown_duration_as_unknown():
    result = schedule_construction_events(
        schedule_id="printer-paused",
        events=(event("print-a", None), event("print-b", 3)),
        resource_assignments={"print-a": "printer-01", "print-b": "printer-01"}
    )
    assert result.status == "partially_scheduled"
    assert result.events[1].start_offset_hours is None


def test_4d_scheduler_rejects_dependency_cycles():
    result = schedule_construction_events(
        schedule_id="cycle",
        events=(event("a", 1, ("b",)), event("b", 1, ("a",)))
    )
    assert result.status == "invalid"
    assert any("cycle" in issue.lower() for issue in result.issues)
