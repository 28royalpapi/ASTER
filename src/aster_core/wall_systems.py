"""Structural wall system choices and their construction sequence.

The module records how a wall is assembled. It does not certify that a wall
system is adequate for the loads or local building regulations.
"""
from __future__ import annotations

from dataclasses import dataclass
from .construction import ConstructionEvent, ConstructionSequence


WALL_SYSTEMS = {
    "direct_extruded_wall",
    "double_shell_reinforced_infill",
    "printed_permanent_formwork",
    "hybrid_frame_with_printed_infill",
    "non_loadbearing_partition",
}
REINFORCEMENT_METHODS = {
    "none",
    "manually_inserted_vertical_bars",
    "horizontal_bars_or_ladder",
    "prefabricated_reinforcement_cage",
    "automated_bar_insertion",
    "steel_fibres",
    "post_tensioning",
    "combined",
}


@dataclass(frozen=True)
class WallSystemOption:
    option_id: str
    wall_system: str
    structural_role: str
    reinforcement_method: str
    printed_shell_count: int
    core_infill_required: bool
    structural_design_reference: str | None
    reinforcement_detail_reference: str | None
    design_status: str

    def __post_init__(self) -> None:
        if self.wall_system not in WALL_SYSTEMS:
            raise ValueError(f"Unsupported wall system: {self.wall_system}")
        if self.reinforcement_method not in REINFORCEMENT_METHODS:
            raise ValueError(f"Unsupported reinforcement method: {self.reinforcement_method}")
        if self.structural_role not in {"load_bearing", "non_loadbearing", "shear_wall", "cladding"}:
            raise ValueError("Unsupported structural wall role")
        if self.printed_shell_count < 1:
            raise ValueError("A wall must contain at least one printed shell")
        if self.design_status not in {"concept_only", "engineer_checked", "independently_verified"}:
            raise ValueError("Unsupported structural design status")


def assess_wall_system(option: WallSystemOption) -> dict[str, object]:
    issues: list[dict[str, str]] = []
    if option.structural_role in {"load_bearing", "shear_wall"}:
        if not option.structural_design_reference:
            issues.append({
                "severity": "blocking", "code": "structural_design_missing",
                "message": "A load-bearing printed wall needs a referenced structural design."
            })
        if option.design_status == "concept_only":
            issues.append({
                "severity": "blocking", "code": "structural_design_not_checked",
                "message": "The load-bearing wall is still a concept and has not been engineer-checked."
            })
        if option.reinforcement_method == "none":
            issues.append({
                "severity": "warning", "code": "unreinforced_loadbearing_wall",
                "message": "No reinforcement is specified. Printed-material anisotropy, interface strength, stability and structural system must be explicitly verified."
            })
    if option.reinforcement_method != "none" and not option.reinforcement_detail_reference:
        issues.append({
            "severity": "warning", "code": "reinforcement_details_missing",
            "message": "A reinforcement method is selected but no detailed placement/anchorage drawing is referenced."
        })
    if option.core_infill_required and option.wall_system not in {"double_shell_reinforced_infill", "printed_permanent_formwork"}:
        issues.append({
            "severity": "warning", "code": "infill_system_mismatch",
            "message": "Core infill is selected for a wall-system type that does not normally define a printed cavity/formwork core."
        })
    return {
        "option_id": option.option_id,
        "wall_system": option.wall_system,
        "reinforcement_method": option.reinforcement_method,
        "status": "blocked_for_design" if any(x["severity"] == "blocking" for x in issues)
                  else ("review_required" if issues else "design_reference_recorded"),
        "issues": tuple(issues),
        "structural_capacity_status": "not_calculated",
    }


def build_wall_construction_sequence(
    *,
    option: WallSystemOption,
    event_durations_hours: dict[str, float] | None = None,
) -> ConstructionSequence:
    """Generate a time-aware process outline for the selected wall concept."""
    durations = event_durations_hours or {}
    common = {
        "print_shells", "insert_reinforcement", "install_horizontal_reinforcement",
        "cast_core_infill", "cure_and_inspect", "print_infill_partition",
    }
    if set(durations) - common or any(x < 0 for x in durations.values()):
        raise ValueError("Unknown or negative wall process duration")
    if option.wall_system == "double_shell_reinforced_infill":
        steps = [("print_shells", "fabrication", "Print the specified outer/inner wall shells", ())]
        if option.reinforcement_method != "none":
            steps.append(("insert_reinforcement", "assembly", "Insert the designed vertical reinforcement", ("print_shells",)))
            steps.append(("install_horizontal_reinforcement", "assembly", "Install designed horizontal bars, links or mesh", ("insert_reinforcement",)))
            predecessor = "install_horizontal_reinforcement"
        else:
            predecessor = "print_shells"
        steps.extend([
            ("cast_core_infill", "casting", "Place the specified grout or concrete core infill", (predecessor,)),
            ("cure_and_inspect", "quality_control", "Verify filling, curing and specified acceptance tests", ("cast_core_infill",)),
        ])
    elif option.wall_system == "printed_permanent_formwork":
        steps = [("print_shells", "fabrication", "Print permanent formwork shells", ())]
        predecessor = "print_shells"
        if option.reinforcement_method != "none":
            steps.append(("insert_reinforcement", "assembly", "Install engineered reinforcement", (predecessor,)))
            predecessor = "insert_reinforcement"
        if option.core_infill_required:
            steps.append(("cast_core_infill", "casting", "Cast the reinforced concrete core", (predecessor,)))
            predecessor = "cast_core_infill"
        steps.append(("cure_and_inspect", "quality_control", "Cure and verify specified acceptance criteria", (predecessor,)))
    elif option.wall_system == "hybrid_frame_with_printed_infill":
        steps = [
            ("print_infill_partition", "fabrication", "Print non-primary infill between the designed frame elements", ()),
            ("cure_and_inspect", "quality_control", "Inspect infill, frame interfaces and required anchors", ("print_infill_partition",)),
        ]
    else:
        steps = [
            ("print_shells", "fabrication", "Print the wall geometry layer by layer", ()),
            ("cure_and_inspect", "quality_control", "Verify curing and specified acceptance tests", ("print_shells",)),
        ]

    events: list[ConstructionEvent] = []
    elapsed = 0.0
    time_known = True
    issues: list[str] = []
    for event_id, phase, action, prerequisites in steps:
        duration = durations.get(event_id)
        start = elapsed if time_known else None
        if duration is None:
            time_known = False
            issues.append(f"Duration for {event_id} is unknown; downstream absolute times are omitted.")
        elif time_known:
            elapsed += duration
        events.append(ConstructionEvent(
            event_id=f"{option.option_id}:{event_id}",
            phase=phase, element_id=option.option_id, action=action,
            start_offset_hours=start, duration_hours=duration,
            prerequisites=tuple(f"{option.option_id}:{item}" for item in prerequisites)
        ))
    return ConstructionSequence(
        sequence_id=f"{option.option_id}:wall-sequence",
        events=tuple(events),
        status="time_scheduled" if not issues else "sequence_only",
        issues=tuple(issues),
    )
