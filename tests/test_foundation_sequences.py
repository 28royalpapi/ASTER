import pytest

from aster_core.foundation_sequences import (
    build_foundation_construction_sequence,
    select_foundation_system,
)


def test_raft_foundation_uses_shallow_foundation_process():
    system = select_foundation_system("raft-mat")
    sequence = build_foundation_construction_sequence(
        project_id="p",
        system=system,
        durations_hours={
            "set_out": 2, "excavate": 8, "prepare": 4,
            "construct": 12, "cure": 168, "accept": 2
        },
        duration_evidence_reference="METHOD-RAFT-01",
    )
    assert system.family == "shallow"
    assert sequence.status == "time_scheduled"
    assert sequence.events[0].phase == "survey"
    assert "raft" in sequence.events[3].action.lower()
    assert sequence.events[-1].evidence_reference == "METHOD-RAFT-01"


def test_bored_pile_foundation_includes_pile_testing_and_pilecap():
    system = select_foundation_system("bored-pile")
    sequence = build_foundation_construction_sequence(
        project_id="p", system=system
    )
    actions = [event.action.lower() for event in sequence.events]
    assert system.family == "deep"
    assert any("drill/bore" in action for action in actions)
    assert any("load-test" in action or "load test" in action for action in actions)
    assert any("pile caps" in action for action in actions)
    assert sequence.status == "sequence_only"


def test_ground_improvement_requires_monitoring_and_verification():
    system = select_foundation_system("stone-columns")
    sequence = build_foundation_construction_sequence(
        project_id="p", system=system,
        durations_hours={
            "set_out": 1, "prepare": 2, "install_improvement": 5,
            "monitor": 24, "verify": 3, "accept": 1
        }
    )
    phases = [event.phase for event in sequence.events]
    assert system.family == "ground_improvement"
    assert "monitoring" in phases
    assert "testing" in phases
    assert sequence.status == "time_scheduled"


def test_unrecognised_foundation_durations_are_rejected():
    system = select_foundation_system("raft-mat")
    with pytest.raises(ValueError, match="Unknown duration keys"):
        build_foundation_construction_sequence(
            project_id="p", system=system,
            durations_hours={"pile_load_test": 4}
        )


def test_unknown_foundation_system_cannot_be_selected():
    with pytest.raises(ValueError, match="Unknown foundation system ID"):
        select_foundation_system("invented-foundation")
