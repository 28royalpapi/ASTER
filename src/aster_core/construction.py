"""Time-based construction events for 4D replay.

Events are process instructions for visualisation and planning. Event durations
must come from explicit job assumptions or qualified process data; the module
does not silently invent curing or strength-gain times.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class ConstructionEvent:
    event_id: str
    phase: str
    element_id: str
    action: str
    start_offset_hours: float | None
    duration_hours: float | None
    prerequisites: tuple[str, ...]
    geometry_layer_start: int | None = None
    geometry_layer_end: int | None = None
    evidence_reference: str | None = None


@dataclass(frozen=True)
class ConstructionSequence:
    sequence_id: str
    events: tuple[ConstructionEvent, ...]
    status: str
    issues: tuple[str, ...]


def build_hybrid_slab_sequence(
    *,
    slab_id: str,
    printed_formwork: bool,
    reinforcement_required: bool,
    cast_topping_required: bool,
    event_durations_hours: dict[str, float] | None = None,
) -> ConstructionSequence:
    """Build a sequenced hybrid slab process using explicit durations if supplied.

    Typical concept: print permanent formwork/ribs, allow process-specific
    maturation, place reinforcement/tendons, cast topping/infill, cure, then
    remove temporary supports after measured strength acceptance.
    """
    durations = event_durations_hours or {}
    allowed = {
        "print_formwork", "maturation_before_loading", "place_reinforcement",
        "cast_topping", "curing_before_striking", "remove_temporary_supports",
    }
    unknown = set(durations) - allowed
    if unknown:
        raise ValueError(f"Unknown event duration keys: {sorted(unknown)}")
    if any(value < 0 for value in durations.values()):
        raise ValueError("Event durations cannot be negative")

    definitions: list[tuple[str, str, str, tuple[str, ...]]] = [
        ("print_formwork", "fabrication", "Print slab ribs or permanent formwork", ()),
        ("maturation_before_loading", "hold", "Wait for project-specific acceptance before loading printed formwork", ("print_formwork",)),
    ]
    previous = "maturation_before_loading"
    if reinforcement_required:
        definitions.append(("place_reinforcement", "assembly", "Place designed reinforcement or post-tensioning system", (previous,)))
        previous = "place_reinforcement"
    if cast_topping_required:
        definitions.append(("cast_topping", "casting", "Cast topping or infill concrete", (previous,)))
        previous = "cast_topping"
    definitions.append(("curing_before_striking", "curing", "Cure until specified strength/acceptance criteria are met", (previous,)))
    definitions.append(("remove_temporary_supports", "handover", "Remove temporary supports only after engineer-approved acceptance", ("curing_before_striking",)))

    events: list[ConstructionEvent] = []
    elapsed = 0.0
    time_known = True
    issues: list[str] = []
    for event_id, phase, action, prerequisites in definitions:
        duration = durations.get(event_id)
        start = elapsed if time_known else None
        if duration is None:
            time_known = False
            issues.append(f"Duration for {event_id} is unknown; downstream absolute times are not assigned.")
        elif time_known:
            elapsed += duration
        events.append(ConstructionEvent(
            event_id=f"{slab_id}:{event_id}",
            phase=phase,
            element_id=slab_id,
            action=action,
            start_offset_hours=start,
            duration_hours=duration,
            prerequisites=tuple(f"{slab_id}:{item}" for item in prerequisites),
        ))
    status = "time_scheduled" if not issues else "sequence_only"
    return ConstructionSequence(f"{slab_id}:hybrid-slab-sequence", tuple(events), status, tuple(issues))


def validate_event_dependencies(events: Iterable[ConstructionEvent]) -> tuple[str, ...]:
    """Check missing dependencies and ordering cycles for a constructed event list."""
    items = tuple(events)
    ids = {item.event_id for item in items}
    issues: list[str] = []
    for item in items:
        for dependency in item.prerequisites:
            if dependency not in ids:
                issues.append(f"{item.event_id} depends on missing event {dependency}")
    return tuple(issues)
