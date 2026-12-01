import pytest

from aster_core.quantity_takeoff import build_quantity_takeoff


def concrete_mix(*, water_cement_ratio=0.5, wastage_percent=0):
    return {
        "ratio": {"cement": 1, "fine_aggregate": 2, "coarse_aggregate": 4},
        "dry_volume_factor": 1.54,
        "cement_bulk_density_kg_m3": 1440,
        "cement_bag_mass_kg": 50,
        "water_cement_ratio": water_cement_ratio,
        "wastage_percent": wastage_percent,
    }


def by_id(report):
    return {item.material_id: item for item in report.materials}


def test_concrete_takeoff_calculates_cement_bags_sand_stone_and_water():
    report = build_quantity_takeoff({
        "concrete": [{
            "item_id": "foundation-concrete",
            "description": "Pad foundation concrete",
            "volume_m3": 1,
            "evidence_status": "calculated",
            "source_element_ids": ["F01", "F02"],
            "mix": concrete_mix(),
        }]
    })

    materials = by_id(report)
    cement = materials["cement:50kg"]
    sand = materials["aggregate:fine"]
    stone = materials["aggregate:coarse"]
    water = materials["water:mixing"]

    assert report.status == "available"
    assert report.lines[0].quantity == 1
    assert cement.quantity == pytest.approx(316.8)
    assert cement.procurement_quantity == 7
    assert sand.quantity == pytest.approx(0.44)
    assert stone.quantity == pytest.approx(0.88)
    assert water.quantity == pytest.approx(158.4)
    assert cement.source_item_ids == ("foundation-concrete",)
    assert report.prices_included is False
    assert report.currency is None


def test_procurement_bags_are_rounded_after_aggregating_all_concrete_items():
    report = build_quantity_takeoff({
        "concrete": [
            {"item_id": "a", "volume_m3": 1, "mix": concrete_mix(water_cement_ratio=None)},
            {"item_id": "b", "volume_m3": 1, "mix": concrete_mix(water_cement_ratio=None)},
        ]
    })
    cement = by_id(report)["cement:50kg"]
    assert cement.quantity == pytest.approx(633.6)
    assert cement.procurement_quantity == 13
    assert set(cement.source_item_ids) == {"a", "b"}


def test_concrete_wastage_applies_to_constituents_not_net_boq_volume():
    report = build_quantity_takeoff({
        "concrete": [{
            "item_id": "slab",
            "volume_m3": 10,
            "mix": concrete_mix(water_cement_ratio=None, wastage_percent=5),
        }]
    })
    materials = by_id(report)
    assert report.lines[0].quantity == 10
    assert materials["cement:50kg"].quantity == pytest.approx(3326.4)
    assert materials["aggregate:fine"].quantity == pytest.approx(4.62)


def test_reinforcement_uses_explicit_bar_spacing_and_lengths():
    report = build_quantity_takeoff({
        "reinforcement": [{
            "item_id": "slab-bottom-x",
            "bar_designation": "Y12",
            "bar_diameter_mm": 12,
            "spacing_mm": 200,
            "direction": "x",
            "effective_length_m": 4,
            "distribution_width_m": 4,
            "procurement_wastage_percent": 5,
            "evidence_status": "calculated",
        }]
    })
    steel = by_id(report)["reinforcement:Y12"]
    assert report.lines[0].quantity == pytest.approx(74.6666666667)
    assert steel.quantity == pytest.approx(74.6666666667)
    assert steel.procurement_quantity == pytest.approx(78.4)
    assert "lap" in report.lines[0].notes[1].lower()


def test_blockwork_counts_units_and_calculates_joint_mortar():
    report = build_quantity_takeoff({
        "blockwork": [{
            "item_id": "external-wall",
            "wall_length_m": 3,
            "wall_height_m": 2.7,
            "wall_thickness_m": 0.225,
            "opening_area_m2": 1,
            "block_length_m": 0.4,
            "block_height_m": 0.2,
            "block_thickness_m": 0.225,
            "horizontal_joint_m": 0.01,
            "vertical_joint_m": 0.01,
            "block_wastage_percent": 5,
            "mortar_wastage_percent": 5,
            "mortar_mix": {
                "ratio": {"cement": 1, "fine_aggregate": 4, "coarse_aggregate": 0},
                "dry_volume_factor": 1.33,
                "cement_bulk_density_kg_m3": 1440,
                "cement_bag_mass_kg": 50,
                "water_cement_ratio": 0.6,
                "wastage_percent": 0,
            },
        }]
    })
    materials = by_id(report)
    assert report.lines[0].quantity == pytest.approx(7.1)
    assert report.lines[1].quantity == pytest.approx(0.1035)
    assert materials["masonry:block:0.4x0.2x0.225m"].quantity == 83
    assert materials["masonry:block:0.4x0.2x0.225m"].procurement_quantity == 88
    assert materials["cement:50kg"].quantity == pytest.approx(39.64464)
    assert materials["aggregate:fine"].quantity == pytest.approx(0.110124)


def test_missing_mortar_mix_reports_mortar_volume_but_does_not_invent_cement():
    report = build_quantity_takeoff({
        "blockwork": [{
            "item_id": "wall",
            "wall_length_m": 2,
            "wall_height_m": 2.4,
            "wall_thickness_m": 0.15,
            "block_length_m": 0.39,
            "block_height_m": 0.19,
            "block_thickness_m": 0.15,
        }]
    })
    assert any("constituent mix not specified" in line.description for line in report.lines)
    assert "cement:50kg" not in by_id(report)


def test_excavation_and_fill_are_reported_without_guessing_swell_or_compaction():
    report = build_quantity_takeoff({
        "excavations": [{
            "item_id": "strip-trench",
            "length_m": 10,
            "width_m": 0.75,
            "depth_m": 1.2,
            "overbreak_percent": 10,
        }],
        "placed_fill": [{
            "item_id": "foundation-backfill",
            "placed_volume_m3": 3.5,
            "material_description": "Approved granular fill",
        }],
    })
    materials = by_id(report)
    assert report.lines[0].quantity == pytest.approx(9)
    assert materials["earthworks:excavated_material"].procurement_quantity == pytest.approx(9.9)
    assert report.lines[1].quantity == pytest.approx(3.5)
    assert materials["earthworks:placed_fill"].procurement_quantity == pytest.approx(3.5)
    assert any("bulking" in x for x in report.limitations)


def test_empty_takeoff_is_valid_and_unpriced():
    report = build_quantity_takeoff({})
    assert report.status == "empty"
    assert report.lines == ()
    assert report.materials == ()
    assert report.prices_included is False


def test_invalid_mix_and_measurements_are_rejected():
    with pytest.raises(ValueError, match="dry_volume_factor"):
        build_quantity_takeoff({
            "concrete": [{
                "volume_m3": 1,
                "mix": {
                    "ratio": {"cement": 1, "fine_aggregate": 2, "coarse_aggregate": 4},
                    "cement_bulk_density_kg_m3": 1440,
                    "cement_bag_mass_kg": 50,
                },
            }]
        })
    with pytest.raises(ValueError, match="coarse aggregate"):
        build_quantity_takeoff({
            "concrete": [{
                "volume_m3": 1,
                "mix": {
                    "ratio": {"cement": 1, "fine_aggregate": 4, "coarse_aggregate": 0},
                    "dry_volume_factor": 1.33,
                    "cement_bulk_density_kg_m3": 1440,
                    "cement_bag_mass_kg": 50,
                },
            }]
        })
    with pytest.raises(ValueError, match="positive"):
        build_quantity_takeoff({"placed_fill": [{"placed_volume_m3": 0}]})
    with pytest.raises(ValueError, match="evidence status"):
        build_quantity_takeoff({
            "concrete": [{
                "volume_m3": 1,
                "evidence_status": "guessed",
                "mix": concrete_mix(),
            }]
        })


def test_report_serializes_to_json_compatible_data():
    report = build_quantity_takeoff({"concrete": [{
        "item_id": "pile-cap",
        "volume_m3": 2,
        "mix": concrete_mix(water_cement_ratio=None),
    }]})
    data = report.to_dict()
    assert data["status"] == "available"
    assert data["currency"] is None
    assert data["prices_included"] is False
    assert data["materials"][0]["quantity"] > 0



def test_detailed_bar_groups_cover_column_main_bars_and_beam_stirrups():
    report = build_quantity_takeoff({
        "bar_groups": [
            {
                "item_id": "column-main-bars",
                "member_type": "C1 column",
                "shape_or_function": "longitudinal main bars",
                "bar_designation": "Y16",
                "bar_diameter_mm": 16,
                "bar_count": 8,
                "cut_length_m": 3.8,
                "procurement_wastage_percent": 3,
                "evidence_status": "calculated",
            },
            {
                "item_id": "beam-links",
                "member_type": "B1 beam",
                "shape_or_function": "closed stirrups/links",
                "bar_designation": "R8",
                "bar_diameter_mm": 8,
                "bar_count": 42,
                "cut_length_m": 1.25,
                "procurement_wastage_percent": 5,
                "evidence_status": "calculated",
            },
        ],
        "formwork": [{
            "item_id": "column-formwork",
            "description": "Column shutter contact surface",
            "area_m2": 5.4,
        }],
    })
    materials = by_id(report)
    column_length = 8 * 3.8
    column_mass = column_length * (16 ** 2 / 162)
    link_length = 42 * 1.25
    link_mass = link_length * (8 ** 2 / 162)
    assert materials["reinforcement:Y16"].quantity == pytest.approx(column_mass)
    assert materials["reinforcement:Y16"].procurement_quantity == pytest.approx(column_mass * 1.03)
    assert materials["reinforcement:R8"].quantity == pytest.approx(link_mass)
    assert materials["reinforcement:R8"].procurement_quantity == pytest.approx(link_mass * 1.05)
    assert report.lines[-1].quantity == pytest.approx(5.4)
    assert report.lines[-1].unit == "m²"
    assert "cut length must come from" in report.lines[0].notes[0].lower()



def test_additive_materials_require_profile_and_qualified_constituent_composition():
    report = build_quantity_takeoff({
        "printed_material": {
            "item_id": "printed-wall-system",
            "use_print_plan_volume": True,
            "printer_profile_id": "cobod-bod2-standard",
            "qualification_reference": "trial-mix-report-2026-014",
            "wastage_percent": 5,
            "constituents_per_m3": [
                {"material_id": "binder", "description": "Qualified binder blend", "quantity_per_m3": 450, "unit": "kg"},
                {"material_id": "graded-aggregate", "description": "Qualified fine aggregate", "quantity_per_m3": 1250, "unit": "kg"},
                {"material_id": "mixing-water", "description": "Qualified mixing water", "quantity_per_m3": 180, "unit": "L"},
            ],
        }
    }, print_plan_material_m3=2.0)
    materials = by_id(report)
    assert report.lines[0].quantity == pytest.approx(2.0)
    assert materials["printed:binder"].quantity == pytest.approx(945)
    assert materials["printed:graded-aggregate"].quantity == pytest.approx(2625)
    assert materials["printed:mixing-water"].quantity == pytest.approx(378)
    assert "trial-mix-report-2026-014" in materials["printed:binder"].basis


def test_additive_material_recipe_cannot_be_invented_without_qualification_reference():
    with pytest.raises(ValueError, match="qualification_reference"):
        build_quantity_takeoff({
            "printed_material": {
                "volume_m3": 1,
                "printer_profile_id": "cobod-bod2-standard",
                "constituents_per_m3": [
                    {"material_id": "binder", "quantity_per_m3": 400, "unit": "kg"}
                ],
            }
        })


def test_print_plan_volume_is_required_when_selected():
    with pytest.raises(ValueError, match="no positive print-plan material volume"):
        build_quantity_takeoff({
            "printed_material": {
                "use_print_plan_volume": True,
                "printer_profile_id": "cobod-bod2-standard",
                "qualification_reference": "trial-mix",
                "constituents_per_m3": [
                    {"material_id": "binder", "quantity_per_m3": 400, "unit": "kg"}
                ],
            }
        })



def test_concrete_takeoff_derives_volumes_from_member_geometry():
    mix = concrete_mix(water_cement_ratio=None)
    report = build_quantity_takeoff({
        "concrete": [
            {
                "item_id": "columns",
                "description": "Four RC columns",
                "shape": "rectangular_prism",
                "length_m": 0.3,
                "width_m": 0.3,
                "depth_m": 3.0,
                "count": 4,
                "mix": mix,
            },
            {
                "item_id": "slab",
                "description": "RC slab",
                "shape": "slab",
                "plan_area_m2": 20,
                "thickness_m": 0.15,
                "mix": mix,
            },
            {
                "item_id": "wall",
                "description": "RC wall",
                "shape": "wall_prism",
                "length_m": 5,
                "height_m": 3,
                "thickness_m": 0.2,
                "mix": mix,
            },
            {
                "item_id": "circular-pedestal",
                "description": "Circular pedestal",
                "shape": "circular_cylinder",
                "diameter_m": 0.6,
                "height_m": 1.2,
                "count": 2,
                "mix": mix,
            },
        ]
    })
    quantities = {line.item_id: line.quantity for line in report.lines}
    assert quantities["columns"] == pytest.approx(1.08)
    assert quantities["slab"] == pytest.approx(3.0)
    assert quantities["wall"] == pytest.approx(3.0)
    assert quantities["circular-pedestal"] == pytest.approx(2 * 3.141592653589793 * 0.6**2 / 4 * 1.2)
    assert "4 rectangular prisms" in report.lines[0].measurement_basis


def test_concrete_geometry_rejects_conflicting_explicit_volume_and_shape():
    with pytest.raises(ValueError, match="volume_m3 or shape dimensions"):
        build_quantity_takeoff({
            "concrete": [{
                "item_id": "bad",
                "volume_m3": 1,
                "shape": "slab",
                "plan_area_m2": 10,
                "thickness_m": 0.1,
                "mix": concrete_mix(),
            }]
        })

from aster_core.quantity_takeoff import link_takeoff_to_schedule
from aster_core.schedule_4d import Project4DSchedule, ScheduledEvent


def test_quantity_takeoff_links_boq_and_material_rows_to_gantt_activity():
    takeoff = build_quantity_takeoff({
        "concrete": [{
            "item_id": "pad-concrete",
            "volume_m3": 1,
            "activity_ids": ["foundation:cast-concrete"],
            "source_element_ids": ["pad-01"],
            "mix": concrete_mix(water_cement_ratio=None),
        }],
        "bar_groups": [{
            "item_id": "pad-reinforcement",
            "bar_designation": "Y12",
            "bar_diameter_mm": 12,
            "bar_count": 20,
            "cut_length_m": 1.2,
            "activity_ids": ["foundation:fix-reinforcement"],
            "source_element_ids": ["pad-01"],
        }],
    })
    schedule = Project4DSchedule(
        schedule_id="foundation-4d",
        events=(
            ScheduledEvent(
                event_id="foundation:cast-concrete",
                element_id="pad-01",
                phase="concrete_placement",
                action="Place pad concrete",
                start_offset_hours=3,
                end_offset_hours=4,
                duration_hours=1,
                prerequisites=("foundation:fix-reinforcement",),
                resource_id="mixer-01",
                schedule_status="scheduled",
            ),
            ScheduledEvent(
                event_id="foundation:fix-reinforcement",
                element_id="pad-01",
                phase="reinforcement",
                action="Fix pad reinforcement",
                start_offset_hours=1,
                end_offset_hours=3,
                duration_hours=2,
                prerequisites=(),
                resource_id="crew-steel-01",
                schedule_status="scheduled",
            ),
        ),
        status="scheduled",
        issues=(),
        makespan_hours=4,
    )
    links = {link.activity_id: link for link in link_takeoff_to_schedule(takeoff, schedule)}
    concrete = links["foundation:cast-concrete"]
    steel = links["foundation:fix-reinforcement"]
    assert concrete.boq_item_ids == ("pad-concrete",)
    assert "cement:50kg" in concrete.material_ids
    assert steel.boq_item_ids == ("pad-reinforcement",)
    assert "reinforcement:Y12" in steel.material_ids
    assert concrete.quantity_scope == "project_total_reference_only"
    assert concrete.link_basis == "explicit_activity_id"


def test_quantity_link_falls_back_to_exact_element_id_and_does_not_claim_stage_allocation():
    takeoff = build_quantity_takeoff({
        "excavations": [{
            "item_id": "excavation-pad-01",
            "length_m": 2,
            "width_m": 2,
            "depth_m": 1,
            "source_element_ids": ["pad-01"],
        }]
    })
    schedule = Project4DSchedule(
        "earthworks",
        (
            ScheduledEvent(
                event_id="excavate-pad-01",
                element_id="pad-01",
                phase="earthworks",
                action="Excavate pad footing",
                start_offset_hours=0,
                end_offset_hours=2,
                duration_hours=2,
                prerequisites=(),
                resource_id="excavator-01",
                schedule_status="scheduled",
            ),
        ),
        "scheduled",
        (),
        2,
    )
    links = link_takeoff_to_schedule(takeoff, schedule)
    assert len(links) == 1
    assert links[0].boq_item_ids == ("excavation-pad-01",)
    assert links[0].link_basis == "element_id_exact_match"
    assert links[0].quantity_scope == "project_total_reference_only"



def test_explicit_gantt_allocations_split_boq_and_material_quantities_by_stage():
    takeoff = build_quantity_takeoff({
        "concrete": [{
            "item_id": "raft-concrete",
            "volume_m3": 1,
            "activity_allocations": [
                {"activity_id": "raft:place-concrete", "fraction": 0.75},
                {"activity_id": "raft:finish-concrete", "fraction": 0.25},
            ],
            "mix": concrete_mix(water_cement_ratio=None),
        }]
    })
    schedule = Project4DSchedule(
        "raft-programme",
        (
            ScheduledEvent(
                "raft:place-concrete", "raft-01", "concrete_placement",
                "Place and compact raft concrete", 0, 1, 1, (), "pump-01", "scheduled"
            ),
            ScheduledEvent(
                "raft:finish-concrete", "raft-01", "finishing",
                "Finish raft surface", 1, 2, 1, ("raft:place-concrete",), None, "scheduled"
            ),
        ),
        "scheduled", (), 2,
    )
    links = {item.activity_id: item for item in link_takeoff_to_schedule(takeoff, schedule)}
    place = links["raft:place-concrete"]
    finish = links["raft:finish-concrete"]
    place_boq = place.allocated_boq_quantities[0]
    finish_boq = finish.allocated_boq_quantities[0]
    assert place.quantity_scope == "explicit_stage_allocations"
    assert place_boq.quantity == pytest.approx(0.75)
    assert finish_boq.quantity == pytest.approx(0.25)
    cement_place = next(x for x in place.allocated_material_quantities if x.material_id == "cement:50kg")
    cement_finish = next(x for x in finish.allocated_material_quantities if x.material_id == "cement:50kg")
    assert cement_place.quantity == pytest.approx(316.8 * 0.75)
    assert cement_finish.quantity == pytest.approx(316.8 * 0.25)
    assert cement_place.quantity + cement_finish.quantity == pytest.approx(316.8)


def test_gantt_allocations_cannot_exceed_total_boq_quantity():
    with pytest.raises(ValueError, match="cannot exceed 1.0"):
        build_quantity_takeoff({
            "excavations": [{
                "item_id": "exc-01",
                "length_m": 2,
                "width_m": 2,
                "depth_m": 1,
                "activity_allocations": [
                    {"activity_id": "excavate", "fraction": 0.7},
                    {"activity_id": "cart-away", "fraction": 0.4},
                ],
            }]
        })
