from aster_core.slabs import load_slab_system_catalogue, instantiate_slab_option
from aster_core.slab_sequences import build_slab_construction_sequence


CATALOGUE = load_slab_system_catalogue()


def test_precast_slab_sequence_includes_factory_release_transport_and_lifting():
    option = instantiate_slab_option(
        "precast-hollowcore",
        span_x_m=8, span_y_m=1.2, overall_depth_mm=250,
        catalogue=CATALOGUE,
    )
    sequence = build_slab_construction_sequence(
        slab_id="precast-01",
        option=option,
        event_durations_hours={
            "fabricate_units": 8,
            "quality_release": 1,
            "transport_units": 3,
            "lift_place_units": 2,
            "connect_units": 2,
            "cast_topping": 1,
            "cure_topping": 48,
            "inspect_accept": 1,
        },
    )
    actions = [event.action for event in sequence.events]
    assert sequence.status == "time_scheduled"
    assert any("Transport units" in action for action in actions)
    assert any("Lift and place" in action for action in actions)
    assert any("connections" in action.lower() for action in actions)


def test_direct_print_slab_stays_behind_research_validation_gate():
    option = instantiate_slab_option(
        "direct-printed-reinforced-slab",
        span_x_m=5, span_y_m=4, overall_depth_mm=180,
        catalogue=CATALOGUE,
    )
    assert option.construction_family == "direct_print_research"
    sequence = build_slab_construction_sequence(
        slab_id="research-slab",
        option=option,
    )
    assert sequence.status == "sequence_only"
    assert len(sequence.events) == 1
    assert sequence.events[0].phase == "design_gate"
    assert "reviewed method statement" in sequence.events[0].action


def test_printed_formwork_and_conventional_rc_use_different_process_templates():
    printed = instantiate_slab_option(
        "printed-ribbed-formwork",
        span_x_m=5, span_y_m=4, overall_depth_mm=300,
        catalogue=CATALOGUE,
    )
    conventional = instantiate_slab_option(
        "rc-two-way-solid",
        span_x_m=5, span_y_m=4, overall_depth_mm=180,
        catalogue=CATALOGUE,
    )
    p = build_slab_construction_sequence(slab_id="printed", option=printed)
    c = build_slab_construction_sequence(slab_id="rc", option=conventional)
    assert p.events[0].phase == "fabrication"
    assert p.events[0].event_id.endswith("print_formwork")
    assert c.events[0].phase == "temporary_works"
    assert c.events[0].event_id.endswith("install_formwork")
