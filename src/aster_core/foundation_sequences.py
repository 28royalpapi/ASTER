"""Foundation-family construction process templates for the 4D scheduler."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .construction import ConstructionEvent, ConstructionSequence
from .foundations import FoundationSystemDefinition, load_foundation_system_catalogue


@dataclass(frozen=True)
class FoundationProcessTemplate:
    family: str
    stage_keys: tuple[tuple[str, str, str], ...]


FOUNDATION_PROCESS_TEMPLATES = {
    "shallow": FoundationProcessTemplate(
        "shallow",
        (
            ("set_out", "survey", "Set out the approved shallow foundation footprint and levels"),
            ("excavate", "earthworks", "Excavate to the approved founding level and dimensions"),
            ("prepare", "ground_preparation", "Inspect formation, groundwater control and specified blinding/preparation"),
            ("construct", "reinforced_concrete", "Install designed reinforcement/formwork and construct the selected shallow foundation"),
            ("cure", "curing", "Cure concrete until specified strength and acceptance criteria are met"),
            ("accept", "quality_control", "Inspect and accept the foundation before supported construction proceeds"),
        ),
    ),
    "deep": FoundationProcessTemplate(
        "deep",
        (
            ("set_out", "survey", "Set out pile/shaft locations and working platform"),
            ("prepare_bore", "drilling", "Prepare and drill/bore the pile or shaft using the selected installation method"),
            ("construct_piles", "pile_construction", "Install reinforcement and concrete or assemble the specified pile system"),
            ("test_piles", "testing", "Complete specified integrity, installation-record and load-test requirements"),
            ("construct_pilecap", "reinforced_concrete", "Construct pile caps or connecting ground beams to the approved details"),
            ("cure", "curing", "Cure concrete to specified acceptance criteria"),
            ("accept", "quality_control", "Record pile, pile-cap and foundation acceptance"),
        ),
    ),
    "ground_improvement": FoundationProcessTemplate(
        "ground_improvement",
        (
            ("set_out", "survey", "Set out the approved ground-improvement grid and treatment extents"),
            ("prepare", "site_preparation", "Prepare working platform and establish baseline instrumentation"),
            ("install_improvement", "ground_improvement", "Install the specified ground-improvement treatment"),
            ("monitor", "monitoring", "Monitor treatment response, pore pressure and settlement as specified"),
            ("verify", "testing", "Complete verification testing and compare with project acceptance criteria"),
            ("accept", "quality_control", "Release the treated ground for the designed foundation system"),
        ),
    ),
    "deep_hybrid": FoundationProcessTemplate(
        "deep_hybrid",
        (
            ("set_out", "survey", "Set out piles and raft geometry"),
            ("construct_piles", "pile_construction", "Install the designed pile group and record installation data"),
            ("test_piles", "testing", "Complete specified pile integrity and load testing"),
            ("construct_raft", "reinforced_concrete", "Construct the designed raft and pile connection details"),
            ("cure", "curing", "Cure raft concrete to specified acceptance criteria"),
            ("accept", "quality_control", "Review pile/raft interaction evidence and accept the foundation system"),
        ),
    ),
}


def build_foundation_construction_sequence(
    *,
    project_id: str,
    system: FoundationSystemDefinition,
    durations_hours: dict[str, float] | None = None,
    duration_evidence_reference: str | None = None,
) -> ConstructionSequence:
    template = FOUNDATION_PROCESS_TEMPLATES.get(system.family)
    if template is None:
        gate_id = f"{project_id}:foundation:method-statement-required"
        return ConstructionSequence(
            sequence_id=f"{project_id}:foundation-sequence",
            events=(ConstructionEvent(
                event_id=gate_id,
                phase="design_gate",
                element_id=f"{project_id}:foundation",
                action=f"No process template exists for foundation family {system.family}; provide an engineer-reviewed method statement.",
                start_offset_hours=None,
                duration_hours=None,
                prerequisites=(),
                evidence_reference=duration_evidence_reference,
            ),),
            status="sequence_only",
            issues=(f"Foundation family {system.family} requires a reviewed process method statement.",),
        )

    durations = durations_hours or {}
    allowed = {key for key, _, _ in template.stage_keys}
    unknown = set(durations) - allowed
    if unknown:
        raise ValueError(f"Unknown duration keys for {system.family} foundation: {sorted(unknown)}")
    if any(float(value) < 0 for value in durations.values() if value is not None):
        raise ValueError("Foundation process durations cannot be negative")

    events: list[ConstructionEvent] = []
    issues: list[str] = []
    previous: str | None = None
    elapsed = 0.0
    time_known = True
    element_id = f"{project_id}:foundation:{system.system_id}"
    for key, phase, action in template.stage_keys:
        event_id = f"{element_id}:{key}"
        if key == "construct":
            action = f"Construct the selected {system.name} to the approved design details"
        elif key == "prepare_bore":
            action = f"Prepare and drill/bore for the selected {system.name} using the approved installation method"
        elif key == "construct_piles":
            action = f"Install the designed piles for the selected {system.name} system"
        elif key == "construct_pilecap":
            action = f"Construct pile caps or connecting ground beams for the selected {system.name} system"
        duration = float(durations[key]) if key in durations and durations[key] is not None else None
        start = elapsed if time_known else None
        if duration is None:
            time_known = False
            issues.append(f"Duration for foundation stage {key} is unknown.")
        elif time_known:
            elapsed += duration
        events.append(ConstructionEvent(
            event_id=event_id,
            phase=phase,
            element_id=element_id,
            action=action,
            start_offset_hours=start,
            duration_hours=duration,
            prerequisites=(previous,) if previous else (),
            evidence_reference=duration_evidence_reference,
        ))
        previous = event_id
    return ConstructionSequence(
        sequence_id=f"{project_id}:foundation-sequence",
        events=tuple(events),
        status="time_scheduled" if not issues else "sequence_only",
        issues=tuple(issues),
    )


def select_foundation_system(system_id: str) -> FoundationSystemDefinition:
    systems = load_foundation_system_catalogue()
    if system_id not in systems:
        raise ValueError(f"Unknown foundation system ID: {system_id}")
    return systems[system_id]
