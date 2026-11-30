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
        "print_formwork", "install_conventional_formwork", "maturation_before_loading", "place_reinforcement",
        "cast_topping", "curing_before_striking", "remove_temporary_supports",
    }
    unknown = set(durations) - allowed
    if unknown:
        raise ValueError(f"Unknown event duration keys: {sorted(unknown)}")
    if any(value < 0 for value in durations.values()):
        raise ValueError("Event durations cannot be negative")

    if printed_formwork:
        definitions: list[tuple[str, str, str, tuple[str, ...]]] = [
            ("print_formwork", "fabrication", "Print slab ribs or permanent formwork", ()),
            ("maturation_before_loading", "hold", "Wait for project-specific acceptance before loading printed formwork", ("print_formwork",)),
        ]
        previous = "maturation_before_loading"
    else:
        definitions = [
            ("install_conventional_formwork", "temporary_works", "Install conventional slab formwork and temporary supports", ()),
        ]
        previous = "install_conventional_formwork"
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
    """Check missing predecessor references and dependency cycles."""
    items = tuple(events)
    id_list = [item.event_id for item in items]
    ids = set(id_list)
    issues: list[str] = []
    if len(id_list) != len(ids):
        issues.append("Construction event IDs must be unique.")
    graph = {item.event_id: item.prerequisites for item in items}
    for item in items:
        for dependency in item.prerequisites:
            if dependency not in ids:
                issues.append(f"{item.event_id} depends on missing event {dependency}")
    visiting: set[str] = set()
    visited: set[str] = set()
    def visit(node: str) -> None:
        if node in visiting:
            issues.append(f"Dependency cycle detected at {node}")
            return
        if node in visited:
            return
        visiting.add(node)
        for dependency in graph.get(node, ()):
            if dependency in graph:
                visit(dependency)
        visiting.remove(node)
        visited.add(node)
    for event_id in graph:
        visit(event_id)
    return tuple(dict.fromkeys(issues))



def build_stair_sequence(
    *,
    stair_id: str,
    method: str,
    reinforcement_required: bool,
    event_durations_hours: dict[str, float] | None = None,
) -> ConstructionSequence:
    """Create a construction-time sequence for a stair concept.

    Supported methods are explicit process families, not structural designs.
    """
    if method not in {"printed_formwork_cast_infill", "conventional_reinforced_cast", "printed_segmental"}:
        raise ValueError("Unsupported stair construction method")
    durations = event_durations_hours or {}
    allowed = {"print_formwork", "assemble_segments", "install_reinforcement", "cast_concrete", "curing", "inspect_and_accept"}
    if set(durations) - allowed:
        raise ValueError("Unknown stair event duration supplied")
    if any(value < 0 for value in durations.values()):
        raise ValueError("Event durations cannot be negative")

    if method == "printed_formwork_cast_infill":
        definitions = [("print_formwork", "fabrication", "Print stair soffit/stringer formwork", ())]
        if reinforcement_required:
            definitions.append(("install_reinforcement", "assembly", "Install the engineer-designed stair reinforcement", ("print_formwork",)))
        previous = "install_reinforcement" if reinforcement_required else "print_formwork"
        definitions.extend([
            ("cast_concrete", "casting", "Cast the stair concrete/infill", (previous,)),
            ("curing", "curing", "Cure until measured acceptance criteria are met", ("cast_concrete",)),
        ])
    elif method == "conventional_reinforced_cast":
        if not reinforcement_required:
            raise ValueError("A conventional reinforced-concrete stair requires a reinforcement process")
        definitions = [("install_reinforcement", "assembly", "Install engineer-designed reinforcement and conventional formwork", ())]
        definitions.append(("cast_concrete", "casting", "Cast the reinforced concrete stair", ("install_reinforcement",)))
        definitions.append(("curing", "curing", "Cure until measured acceptance criteria are met", ("cast_concrete",)))
    else:
        definitions = [("assemble_segments", "assembly", "Lift, position and connect prefabricated printed stair segments", ())]

    definitions.append(("inspect_and_accept", "quality_control", "Inspect geometry, connections and project acceptance criteria", (definitions[-1][0],)))
    elapsed = 0.0
    time_known = True
    events: list[ConstructionEvent] = []
    issues: list[str] = []
    for event_id, phase, action, prerequisites in definitions:
        duration = durations.get(event_id)
        start = elapsed if time_known else None
        if duration is None:
            time_known = False
            issues.append(f"Duration for {event_id} is unknown; later absolute times are omitted.")
        elif time_known:
            elapsed += duration
        events.append(ConstructionEvent(
            event_id=f"{stair_id}:{event_id}", phase=phase, element_id=stair_id,
            action=action, start_offset_hours=start, duration_hours=duration,
            prerequisites=tuple(f"{stair_id}:{item}" for item in prerequisites),
        ))
    return ConstructionSequence(
        sequence_id=f"{stair_id}:stair-sequence", events=tuple(events),
        status="time_scheduled" if not issues else "sequence_only", issues=tuple(issues),
    )
