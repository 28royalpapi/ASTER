import json
from datetime import date, datetime

import pytest

from aster_core.fourdbim_export import to_4dbim_schedule, write_4dbim_schedule
from aster_core.schedule_4d import Project4DSchedule, ScheduledEvent


GUID = "0abcDemoSlab0000000000"


def event(event_id, element_id, start, end, duration, prerequisites=(), status="scheduled"):
    return ScheduledEvent(
        event_id=event_id,
        element_id=element_id,
        phase="reinforcement",
        action="Place reinforcement",
        start_offset_hours=start,
        end_offset_hours=end,
        duration_hours=duration,
        prerequisites=tuple(prerequisites),
        resource_id=None,
        schedule_status=status,
    )


def test_exports_timed_events_dependencies_and_explicit_ifc_links():
    schedule = Project4DSchedule(
        "p:4d",
        (
            event("foundation", "F1", 0, 12, 12),
            event("column", "C1", 12, 18, 6, ("foundation",)),
        ),
        "scheduled",
        (),
        18,
    )
    payload = to_4dbim_schedule(
        schedule,
        project_name="Four-storey building",
        project_start="2026-12-01",
        element_global_ids={"F1": GUID},
    )
    assert [task["id"] for task in payload["tasks"]] == ["foundation", "column"]
    assert payload["tasks"][1]["predecessors"] == ["foundation"]
    assert payload["links"][0]["globalId"] == GUID
    assert payload["projectEnd"] == "2026-12-01"


def test_preserves_hour_precision_beside_day_resolution_viewer_dates():
    schedule = Project4DSchedule(
        "p", (event("short", "E", 1.5, 2.25, 0.75),), "scheduled", (), 0.75
    )
    payload = to_4dbim_schedule(schedule, project_name="P", project_start=date(2026, 12, 1))
    metadata = json.loads(payload["meta"]["asterEventDataJson"])
    assert payload["tasks"][0]["start"] == payload["tasks"][0]["end"] == "2026-12-01"
    assert metadata[0]["startOffsetHours"] == 1.5
    assert metadata[0]["endOffsetHours"] == 2.25


def test_keeps_untimed_events_in_metadata_without_fabricated_dates():
    schedule = Project4DSchedule(
        "p",
        (
            event("known", "E1", 0, 2, 2),
            event("unknown", "E2", 2, None, None, ("known",), "duration_unknown"),
        ),
        "partially_scheduled",
        ("duration unknown",),
        None,
    )
    payload = to_4dbim_schedule(schedule, project_name="P", project_start="2026-12-01")
    assert [task["id"] for task in payload["tasks"]] == ["known"]
    records = json.loads(payload["meta"]["asterEventDataJson"])
    assert records[1]["viewerTaskIncluded"] is False
    assert records[1]["endOffsetHours"] is None


def test_rejects_invalid_ifc_guid_mapping():
    schedule = Project4DSchedule("p", (event("a", "E", 0, 1, 1),), "scheduled", (), 1)
    payload = to_4dbim_schedule(
        schedule, project_name="P", project_start="2026-12-01",
        element_global_ids={"E": "not-an-ifc-guid"},
    )
    assert payload["links"] == []


def test_rejects_invalid_schedule_empty_name_and_datetime_origin():
    invalid = Project4DSchedule("p", (), "invalid", ("cycle",), None)
    with pytest.raises(ValueError, match="invalid ASTER schedule"):
        to_4dbim_schedule(invalid, project_name="P", project_start="2026-12-01")

    empty = Project4DSchedule("p", (), "empty", (), 0)
    with pytest.raises(ValueError, match="project_name"):
        to_4dbim_schedule(empty, project_name="  ", project_start="2026-12-01")
    with pytest.raises(TypeError, match="not a datetime"):
        to_4dbim_schedule(empty, project_name="P", project_start=datetime(2026, 12, 1))


def test_writes_4dbim_json(tmp_path):
    schedule = Project4DSchedule("p", (event("a", "E", 0, 4, 4),), "scheduled", (), 4)
    output = write_4dbim_schedule(
        schedule, tmp_path / "4dbim.json", project_name="P", project_start="2026-12-01"
    )
    parsed = json.loads(output.read_text(encoding="utf-8"))
    assert parsed["tasks"][0]["id"] == "a"
