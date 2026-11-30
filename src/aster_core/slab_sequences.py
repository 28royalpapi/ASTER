"""Construction process templates for materially different slab systems."""
from __future__ import annotations

from dataclasses import dataclass
from .construction import ConstructionEvent, ConstructionSequence
from .slabs import SlabOption


@dataclass(frozen=True)
class SlabProcessTemplate:
    family: str
    stage_keys: tuple[tuple[str, str, str], ...]
    description: str


def _templates() -> dict[str, SlabProcessTemplate]:
    return {
        "conventional_cast_in_place": SlabProcessTemplate(
            "conventional_cast_in_place",
            (
                ("install_formwork", "temporary_works", "Install conventional slab formwork and backpropping"),
                ("place_reinforcement", "assembly", "Place designed bottom/top reinforcement and support bars"),
                ("cast_slab", "casting", "Place and compact the specified slab concrete"),
                ("cure_slab", "curing", "Cure until the specified strength and acceptance criteria are met"),
                ("strike_formwork", "temporary_works", "Remove formwork/backprops only after approved strength acceptance"),
                ("inspect_accept", "quality_control", "Inspect slab geometry, cover, finish and recorded test results"),
            ),
            "Conventional cast-in-place reinforced concrete slab.",
        ),
        "precast_assembly": SlabProcessTemplate(
            "precast_assembly",
            (
                ("fabricate_units", "offsite_fabrication", "Fabricate precast slab units to the approved shop drawings"),
                ("quality_release", "quality_control", "Release precast units after dimensional and strength checks"),
                ("transport_units", "logistics", "Transport units using the approved lifting and transport plan"),
                ("lift_place_units", "erection", "Lift and place units on verified bearings and temporary supports"),
                ("connect_units", "connections", "Complete designed joints, ties, diaphragm connections and bearing details"),
                ("cast_topping", "casting", "Cast the specified structural topping where required"),
                ("cure_topping", "curing", "Cure topping until the specified composite/acceptance strength is achieved"),
                ("inspect_accept", "quality_control", "Inspect bearings, connections, joints, level and acceptance records"),
            ),
            "Precast slab unit fabrication, transport, erection and connection.",
        ),
        "hybrid_steel_concrete": SlabProcessTemplate(
            "hybrid_steel_concrete",
            (
                ("install_deck_or_joists", "steel_erection", "Install the designed steel deck or joist system and temporary propping"),
                ("install_connectors", "connections", "Install shear connectors, reinforcement and edge/diaphragm details"),
                ("cast_topping", "casting", "Cast the specified concrete topping"),
                ("cure_topping", "curing", "Cure topping to specified acceptance criteria"),
                ("remove_props", "temporary_works", "Remove temporary propping after approved acceptance"),
                ("inspect_accept", "quality_control", "Inspect deck, connectors, topping and composite-action evidence"),
            ),
            "Composite steel/deck and concrete slab construction.",
        ),
        "printed_formwork_hybrid": SlabProcessTemplate(
            "printed_formwork_hybrid",
            (
                ("print_formwork", "fabrication", "Print the selected permanent slab formwork, ribs or coffers"),
                ("maturation_before_loading", "hold", "Wait for project-specific printed-formwork acceptance before loading"),
                ("place_reinforcement", "assembly", "Place designed reinforcement or tendons and verify cover/anchorage"),
                ("cast_topping", "casting", "Cast the specified reinforced concrete topping or infill"),
                ("curing_before_striking", "curing", "Cure until measured strength and acceptance criteria are met"),
                ("remove_temporary_supports", "temporary_works", "Remove temporary supports only after engineer-approved acceptance"),
                ("inspect_accept", "quality_control", "Inspect printed formwork, reinforcement, concrete fill and test records"),
            ),
            "Printed permanent formwork with separately cast structural concrete.",
        ),
        "conventional_or_hybrid": SlabProcessTemplate(
            "conventional_or_hybrid",
            (
                ("install_joists_and_infill", "assembly", "Install designed joists, infill units and temporary support"),
                ("place_reinforcement", "assembly", "Install designed reinforcement and connection details"),
                ("cast_topping", "casting", "Cast the specified topping/infill concrete"),
                ("cure_topping", "curing", "Cure until specified acceptance criteria are met"),
                ("inspect_accept", "quality_control", "Inspect bearings, reinforcement, topping and test records"),
            ),
            "Joist/infill slab or conventional-hybrid slab construction.",
        ),
    }


SLAB_PROCESS_TEMPLATES = _templates()


def _family(option: SlabOption) -> str:
    if option.construction_family:
        return option.construction_family
    if option.printed_formwork:
        return "printed_formwork_hybrid"
    method = option.construction_method.casefold()
    if "precast" in method:
        return "precast_assembly"
    if "steel" in method or "composite" in method or "hybrid" in method:
        return "hybrid_steel_concrete"
    if "direct" in method or "research" in method:
        return "direct_print_research"
    return "conventional_cast_in_place"


def build_slab_construction_sequence(
    *,
    slab_id: str,
    option: SlabOption,
    event_durations_hours: dict[str, float] | None = None,
    cast_topping_required: bool = True,
) -> ConstructionSequence:
    """Create a process sequence appropriate to the selected slab family.

    Direct-print research concepts deliberately receive a validation gate,
    not an ordinary concrete formwork/casting sequence.
    """
    family = _family(option)
    durations = event_durations_hours or {}
    template = SLAB_PROCESS_TEMPLATES.get(family)
    if template is None:
        event_id = f"{slab_id}:process-validation-required"
        event = ConstructionEvent(
            event_id=event_id,
            phase="design_gate",
            element_id=slab_id,
            action=f"No validated ASTER process template exists for slab family {family}; provide a reviewed method statement.",
            start_offset_hours=None,
            duration_hours=None,
            prerequisites=(),
            evidence_reference=option.structural_design_reference,
        )
        return ConstructionSequence(
            sequence_id=f"{slab_id}:slab-sequence",
            events=(event,),
            status="sequence_only",
            issues=(f"Slab family {family} has no approved process template in ASTER.",),
        )

    definitions = list(template.stage_keys)
    if family == "precast_assembly" and not cast_topping_required:
        definitions = [
            item for item in definitions
            if item[0] not in {"cast_topping", "cure_topping"}
        ]
    if set(durations) - {key for key, _, _ in definitions}:
        raise ValueError(
            f"Unknown duration keys for {family}: "
            f"{sorted(set(durations) - {key for key, _, _ in definitions})}"
        )
    if any(float(value) < 0 for value in durations.values()):
        raise ValueError("Slab process durations cannot be negative")

    events: list[ConstructionEvent] = []
    issues: list[str] = []
    previous: str | None = None
    elapsed = 0.0
    time_known = True
    for key, phase, action in definitions:
        event_id = f"{slab_id}:{key}"
        duration = float(durations[key]) if key in durations and durations[key] is not None else None
        if duration is None:
            time_known = False
            issues.append(f"Duration for {key} is unknown; dependent stage times will remain unknown.")
        start = elapsed if time_known else None
        if duration is not None and time_known:
            elapsed += duration
        events.append(ConstructionEvent(
            event_id=event_id,
            phase=phase,
            element_id=slab_id,
            action=action,
            start_offset_hours=start,
            duration_hours=duration,
            prerequisites=(previous,) if previous else (),
            evidence_reference=option.structural_design_reference,
        ))
        previous = event_id
    return ConstructionSequence(
        sequence_id=f"{slab_id}:slab-sequence",
        events=tuple(events),
        status="time_scheduled" if not issues else "sequence_only",
        issues=tuple(issues),
    )
