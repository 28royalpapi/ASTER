import json
from datetime import datetime, timezone

from aster_core.construction import (
    build_hybrid_slab_sequence,
    build_stair_sequence,
    validate_event_dependencies,
)
from aster_core.local_store import LocalProjectStore
from aster_core.mixes import MixQualification, evaluate_print_exposure
from aster_core.site import SiteContext, WeatherObservation, assess_site_context
from aster_core.site_index import OfflineStreetIndex
from aster_core.slabs import ReinforcementLayer, schedule_reinforcement
from aster_core.soil import FoundationScenario, evaluate_foundation_scenario


def _weather():
    return WeatherObservation.from_dict({
        "observed_at": "2026-11-30T10:00:00+01:00",
        "source": "local-site-station",
        "temperature_c": 29,
        "relative_humidity_pct": 65,
        "wind_speed_m_s": 2.2,
        "wind_gust_m_s": 3.0,
        "rainfall_mm_h": 0,
        "solar_radiation_w_m2": 600,
        "station_or_grid_id": "SITE-01",
        "spatial_resolution_m": 10
    })


def _qualified_mix():
    return MixQualification.from_dict({
        "qualification_id": "LAB-TRIAL-001",
        "mix_name": "Project test mix A",
        "binder_content_kg_m3": 500,
        "water_content_kg_m3": 175,
        "maximum_aggregate_size_mm": 4,
        "admixtures": [{
            "product_name": "Trial admixture",
            "admixture_type": "superplasticiser",
            "manufacturer": "Example supplier",
            "dosage_pct_of_binder": 1.2,
            "supplier_min_pct": 0.8,
            "supplier_max_pct": 1.5,
            "trial_validated_min_pct": 1.0,
            "trial_validated_max_pct": 1.3,
            "technical_data_sheet": "TDS-001"
        }],
        "qualified_temperature_min_c": 20,
        "qualified_temperature_max_c": 35,
        "qualified_relative_humidity_min_pct": 40,
        "qualified_relative_humidity_max_pct": 85,
        "qualified_wind_max_m_s": 5,
        "maximum_interlayer_interval_minutes": 15,
        "measured_static_yield_stress_pa": 1000,
        "measured_dynamic_yield_stress_pa": 200,
        "measured_open_time_minutes": 30,
        "measured_interlayer_bond_mpa": 1.1,
        "qualification_evidence_status": "independently_tested",
        "laboratory_report_reference": "LAB-TRIAL-001",
        "tested_printer_profile_ids": ["cobod-bod2-standard"]
    })


def test_missing_lagos_site_evidence_is_not_guessed():
    context = SiteContext.from_dict({
        "site": {
            "country": "Nigeria",
            "state_or_region": "Lagos State",
            "local_government_area": "Eti-Osa",
            "locality": "Lekki",
            "street": None,
            "latitude": None,
            "longitude": None,
            "geospatial_source": None,
            "geospatial_dataset_version": None
        },
        "weather_observations": [],
        "geotechnical": {"investigation_status": "not_provided", "layers": []}
    })
    issues = assess_site_context(
        context, as_of=datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    )
    codes = {item.code for item in issues}
    assert "weather_data_missing" in codes
    assert "geotechnical_data_missing" in codes
    assert "site_coordinates_missing" in codes


def test_weather_age_is_reported():
    context = SiteContext.from_dict({
        "site": {
            "country": "Nigeria", "state_or_region": "Lagos State",
            "local_government_area": "Eti-Osa", "locality": "Lekki",
            "street": "Example Road", "latitude": 6.4, "longitude": 3.5,
            "geospatial_source": "survey", "geospatial_dataset_version": "1"
        },
        "weather_observations": [{
            "observed_at": "2026-11-30T00:00:00Z",
            "source": "station", "temperature_c": 29,
            "relative_humidity_pct": 70, "wind_speed_m_s": 1.5
        }],
        "geotechnical": {"investigation_status": "not_provided", "layers": []}
    })
    issues = assess_site_context(
        context, as_of=datetime(2026, 11, 30, 12, tzinfo=timezone.utc),
        weather_max_age_hours=6
    )
    assert any(item.code == "weather_observation_stale" for item in issues)


def test_offline_street_index_exact_match_only(tmp_path):
    source = tmp_path / "streets.json"
    source.write_text(json.dumps({
        "dataset_version": "2026-11",
        "source": "test road extract",
        "records": [{
            "street_id": "r-1", "name": "Admiralty Way",
            "state_or_region": "Lagos State",
            "local_government_area": "Eti-Osa", "locality": "Lekki",
            "latitude": 6.4, "longitude": 3.5
        }]
    }), encoding="utf-8")
    index = OfflineStreetIndex.load(source)
    matches = index.search(
        street_name="ADMIRALTY-WAY", state_or_region="lagos state",
        local_government_area="Eti-Osa", locality="Lekki"
    )
    assert len(matches) == 1
    assert matches[0].dataset_version == "2026-11"
    assert index.search(
        street_name="Admiralty Road", state_or_region="Lagos State"
    ) == ()


def test_local_store_round_trip_and_dataset_version(tmp_path):
    store = LocalProjectStore(tmp_path / "aster.sqlite")
    store.save_project("p-1", {"site": {"state": "Lagos"}, "design": {"floors": 2}})
    assert store.load_project("p-1") == {
        "site": {"state": "Lagos"}, "design": {"floors": 2}
    }
    store.import_dataset(
        dataset_id="roads-lagos", dataset_kind="street_index",
        dataset_version="2026-11", source="local import",
        payload={"records": []}
    )
    metadata = store.list_datasets()
    assert metadata[0]["dataset_version"] == "2026-11"


def test_reinforcement_schedule_is_quantity_only():
    layer = ReinforcementLayer(
        bar_designation="Y12", bar_diameter_mm=12, spacing_mm=250,
        direction="x", effective_length_m=4, distribution_width_m=3
    )
    schedule = schedule_reinforcement(layer)
    assert schedule.bar_count == 13
    assert schedule.total_length_m == 52
    assert schedule.approximate_mass_kg > 46
    assert "excludes laps" in schedule.mass_basis


def test_foundation_threshold_requires_evidence():
    scenario = FoundationScenario(
        scenario_id="shallow-1", foundation_type="isolated_footing",
        founding_depth_m=1.5, loaded_area_m2=2.0, service_load_kN=300,
        design_contact_pressure_kPa=150, design_pressure_basis="gross",
        allowable_bearing_pressure_kPa=None, allowable_pressure_basis=None,
        allowable_pressure_evidence="unknown", settlement_mm=None,
        settlement_limit_mm=None, settlement_evidence="unknown"
    )
    result = evaluate_foundation_scenario(scenario)
    assert result["bearing_status"] == "not_assessable"
    assert result["design_approval"] == "not_provided"


def test_foundation_threshold_compares_matching_tested_inputs():
    scenario = FoundationScenario(
        scenario_id="shallow-2", foundation_type="raft",
        founding_depth_m=2.0, loaded_area_m2=100,
        service_load_kN=15000, design_contact_pressure_kPa=150,
        design_pressure_basis="gross", allowable_bearing_pressure_kPa=200,
        allowable_pressure_basis="gross", allowable_pressure_evidence="independently_tested",
        settlement_mm=15, settlement_limit_mm=25,
        settlement_evidence="engineer_checked", assessment_horizon_years=70,
        settlement_assessment_horizon_years=70
    )
    result = evaluate_foundation_scenario(scenario)
    assert result["bearing_status"] == "within_input_limit"
    assert result["bearing_utilisation"] == 0.75
    assert result["settlement_status"] == "within_input_limit"
    assert result["assessment_horizon_years"] == 70


def test_mix_is_checked_against_project_trial_envelope():
    result = evaluate_print_exposure(
        _qualified_mix(), _weather(), interlayer_interval_minutes=10,
        printer_profile_id="cobod-bod2-standard"
    )
    assert result["status"] == "inside_recorded_qualification_envelope"
    assert result["water_binder_ratio"] == 0.35


def test_mix_outside_qualified_weather_or_layer_interval_blocks():
    result = evaluate_print_exposure(
        _qualified_mix(), _weather(), interlayer_interval_minutes=20,
        printer_profile_id="cobod-bod2-standard"
    )
    assert result["status"] == "outside_qualified_envelope"
    assert any(x["code"] == "interlayer_interval_exceeded" for x in result["issues"])


def test_unqualified_mix_cannot_be_treated_as_print_ready():
    raw = {
        "qualification_id": "draft", "mix_name": "Unqualified",
        "binder_content_kg_m3": 500, "water_content_kg_m3": 180,
        "maximum_aggregate_size_mm": 5, "qualification_evidence_status": "unqualified",
        "tested_printer_profile_ids": []
    }
    result = evaluate_print_exposure(
        MixQualification.from_dict(raw), _weather(),
        interlayer_interval_minutes=10, printer_profile_id="cobod-bod2-standard"
    )
    assert result["status"] == "outside_qualified_envelope"
    assert any(x["code"] == "mix_not_qualified" for x in result["issues"])


def test_hybrid_slab_process_has_prerequisite_chain():
    sequence = build_hybrid_slab_sequence(
        slab_id="slab-A", printed_formwork=True, reinforcement_required=True,
        cast_topping_required=True,
        event_durations_hours={
            "print_formwork": 3, "maturation_before_loading": 12,
            "place_reinforcement": 2, "cast_topping": 1,
            "curing_before_striking": 72, "remove_temporary_supports": 1
        }
    )
    assert sequence.status == "time_scheduled"
    assert len(sequence.events) == 6
    assert sequence.events[0].start_offset_hours == 0
    assert sequence.events[-1].start_offset_hours == 90
    assert validate_event_dependencies(sequence.events) == ()


def test_unknown_slab_curing_duration_does_not_invent_timestamps():
    sequence = build_hybrid_slab_sequence(
        slab_id="slab-B", printed_formwork=True, reinforcement_required=True,
        cast_topping_required=True
    )
    assert sequence.status == "sequence_only"
    assert sequence.events[0].start_offset_hours == 0
    assert sequence.events[1].start_offset_hours is None
    assert sequence.events[-1].start_offset_hours is None


def test_stair_sequence_covers_printed_formwork_and_inspection():
    sequence = build_stair_sequence(
        stair_id="stair-1", method="printed_formwork_cast_infill",
        reinforcement_required=True
    )
    assert sequence.events[0].action.startswith("Print stair")
    assert sequence.events[-1].phase == "quality_control"
    assert validate_event_dependencies(sequence.events) == ()


def test_building_project_expands_repeated_floor_into_absolute_z():
    from aster_core.project import ProjectDefinition
    raw = {
        "project_id": "multi-floor", "project_name": "Two level test",
        "design_service_life_years": 70, "assessment_horizons_years": [15, 50, 70],
        "site": {
            "country": "Nigeria", "state_or_region": "Lagos State",
            "local_government_area": "Eti-Osa", "locality": "Lekki",
            "street": None, "latitude": None, "longitude": None,
            "geospatial_source": None, "geospatial_dataset_version": None
        },
        "weather_observations": [],
        "geotechnical": {"investigation_status": "not_provided", "layers": []},
        "building": {"floors": [
            {"level_id": "ground", "name": "Ground floor", "elevation_mm": 0,
             "wall_paths": [{"height_mm": 3000, "points_mm": [[0, 0], [4000, 0], [4000, 200], [0, 200], [0, 0]}]},
             "slab_options": []},
            {"level_id": "first", "name": "First floor", "elevation_mm": 3000,
             "repeated_from_level_id": "ground", "wall_paths": [], "slab_options": []}
        ]}
    }
    project = ProjectDefinition.from_dict(raw)
    request = project.make_plan_request(layer_height_mm=25, bead_width_mm=100, requested_speed_mm_s=200)
    assert request.floor_count == 2
    assert len(request.wall_paths) == 2
    assert request.wall_paths[0].base_elevation_mm == 0
    assert request.wall_paths[1].base_elevation_mm == 3000


def test_project_rejects_forward_reference_to_a_floor_not_yet_defined():
    from aster_core.project import ProjectDefinition
    raw = {
        "project_id": "bad-repeat", "project_name": "Bad floor reference",
        "site": {
            "country": "Nigeria", "state_or_region": "Lagos State",
            "local_government_area": None, "locality": None, "street": None,
            "latitude": None, "longitude": None, "geospatial_source": None,
            "geospatial_dataset_version": None
        },
        "weather_observations": [],
        "geotechnical": {"investigation_status": "not_provided", "layers": []},
        "building": {"floors": [
            {"level_id": "first", "name": "First", "elevation_mm": 3000,
             "repeated_from_level_id": "ground", "wall_paths": [], "slab_options": []}
        ]}
    }
    import pytest
    with pytest.raises(ValueError, match="earlier existing floor"):
        ProjectDefinition.from_dict(raw)


def test_offline_geojson_imports_osm_style_road_features(tmp_path):
    source = tmp_path / "roads.geojson"
    source.write_text(json.dumps({
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature", "id": "way/123",
            "properties": {
                "name": "Admiralty Way", "state": "Lagos State",
                "lga": "Eti-Osa", "locality": "Lekki"
            },
            "geometry": {"type": "LineString", "coordinates": [[3.5, 6.4], [3.51, 6.41]]}
        }]
    }), encoding="utf-8")
    index = OfflineStreetIndex.load(source)
    found = index.search(
        street_name="Admiralty Way", state_or_region="Lagos State",
        local_government_area="Eti-Osa", locality="Lekki"
    )
    assert len(found) == 1
    assert found[0].latitude is not None and found[0].longitude is not None


def test_foundation_depth_uses_matching_tested_soil_stratum():
    from aster_core.soil import evaluate_foundation_on_site_profile
    context = SiteContext.from_dict({
        "site": {
            "country": "Nigeria", "state_or_region": "Lagos State",
            "local_government_area": "Eti-Osa", "locality": "Lekki",
            "street": "Test Street", "latitude": 6.4, "longitude": 3.5,
            "geospatial_source": "survey", "geospatial_dataset_version": "1"
        },
        "weather_observations": [],
        "geotechnical": {
            "investigation_status": "field_investigation",
            "investigation_reference": "GEO-REPORT-01",
            "layers": [{
                "top_depth_m": 0, "bottom_depth_m": 3,
                "description": "Tested founding stratum",
                "soil_classification": "site-specific classification",
                "unit_weight_kN_m3": 19,
                "undrained_shear_strength_kPa": None,
                "effective_cohesion_kPa": 0,
                "effective_friction_angle_deg": 32,
                "spt_n_value": 20, "groundwater_depth_m": 4,
                "allowable_bearing_pressure_kPa": 200,
                "allowable_pressure_basis": "gross",
                "evidence_status": "independently_tested",
                "investigation_reference": "GEO-REPORT-01"
            }]
        }
    })
    scenario = FoundationScenario(
        scenario_id="pad-1", foundation_type="pad",
        founding_depth_m=1.5, loaded_area_m2=2, service_load_kN=300,
        design_contact_pressure_kPa=150, design_pressure_basis="gross",
        allowable_bearing_pressure_kPa=None, allowable_pressure_basis=None,
        allowable_pressure_evidence="unknown", settlement_mm=None,
        settlement_limit_mm=None, settlement_evidence="unknown",
        assessment_horizon_years=70
    )
    result = evaluate_foundation_on_site_profile(scenario, context)
    assert result["status"] == "within_reported_limit"
    assert result["founding_stratum"] == "Tested founding stratum"
    assert result["utilisation"] == 0.75


def test_foundation_depth_without_profile_coverage_is_not_assessed():
    from aster_core.soil import evaluate_foundation_on_site_profile
    context = SiteContext.from_dict({
        "site": {
            "country": "Nigeria", "state_or_region": "Lagos State",
            "local_government_area": None, "locality": None, "street": None,
            "latitude": None, "longitude": None, "geospatial_source": None,
            "geospatial_dataset_version": None
        },
        "weather_observations": [],
        "geotechnical": {
            "investigation_status": "field_investigation",
            "layers": [{
                "top_depth_m": 0, "bottom_depth_m": 1,
                "description": "Upper stratum", "evidence_status": "independently_tested"
            }]
        }
    })
    scenario = FoundationScenario(
        scenario_id="deep-1", foundation_type="pad",
        founding_depth_m=2, loaded_area_m2=3, service_load_kN=100,
        design_contact_pressure_kPa=33, design_pressure_basis="gross",
        allowable_bearing_pressure_kPa=None, allowable_pressure_basis=None,
        allowable_pressure_evidence="unknown", settlement_mm=None,
        settlement_limit_mm=None, settlement_evidence="unknown"
    )
    result = evaluate_foundation_on_site_profile(scenario, context)
    assert result["status"] == "not_assessable"


def test_load_bearing_wall_needs_engineering_reference():
    from aster_core.wall_systems import WallSystemOption, assess_wall_system, build_wall_construction_sequence
    option = WallSystemOption(
        option_id="wall-1", wall_system="double_shell_reinforced_infill",
        structural_role="load_bearing", reinforcement_method="manually_inserted_vertical_bars",
        printed_shell_count=2, core_infill_required=True,
        structural_design_reference=None, reinforcement_detail_reference=None,
        design_status="concept_only"
    )
    assessment = assess_wall_system(option)
    assert assessment["status"] == "blocked_for_design"
    sequence = build_wall_construction_sequence(option=option)
    assert sequence.events[0].phase == "fabrication"
    assert sequence.events[-1].phase == "quality_control"
    assert validate_event_dependencies(sequence.events) == ()


def test_engine_orders_multistorey_wall_paths_by_absolute_z():
    from pathlib import Path
    from aster_core.engine import PlanRequest, WallPath, plan_print
    from aster_core.profiles import load_printer_profiles
    catalogue = Path(__file__).resolve().parents[1] / "data" / "printers" / "printer_profiles.json"
    printer = load_printer_profiles(catalogue)["cobod-bod2-standard"]
    request = PlanRequest(
        job_id="multi-level-wall",
        wall_paths=(
            WallPath(((0, 0), (1000, 0)), 50, 0),
            WallPath(((0, 0), (1000, 0)), 50, 3000),
        ),
        layer_height_mm=25, bead_width_mm=100,
        requested_speed_mm_s=200, floor_count=2
    )
    plan = plan_print(request, printer)
    assert [move.z_mm for move in plan.moves] == [25, 50, 3025, 3050]
    assert plan.moves[0].end_time_seconds < plan.moves[2].start_time_seconds
    assert plan.moves[0].deposit_height_mm == 25

def test_repeated_floor_expands_slab_alternatives_to_each_elevation():
    from aster_core.project import ProjectDefinition
    raw = {
        "project_id": "slab-repeat", "project_name": "Repeated slab option test",
        "site": {
            "country": "Nigeria", "state_or_region": "Lagos State",
            "local_government_area": None, "locality": None, "street": None,
            "latitude": None, "longitude": None, "geospatial_source": None,
            "geospatial_dataset_version": None
        },
        "weather_observations": [],
        "geotechnical": {"investigation_status": "not_provided", "layers": []},
        "building": {"floors": [
            {"level_id": "ground", "name": "Ground", "elevation_mm": 0,
             "wall_paths": [], "slab_options": [{
                 "option_id": "slab-rib", "slab_system": "ribbed",
                 "construction_method": "printed_permanent_formwork_and_cast_topping",
                 "span_x_m": 5, "span_y_m": 4, "overall_depth_mm": 250,
                 "printed_formwork": True, "reinforcement_layers": [],
                 "design_status": "concept_only"
             }]},
            {"level_id": "first", "name": "First", "elevation_mm": 3200,
             "repeated_from_level_id": "ground", "wall_paths": [], "slab_options": []}
        ]}
    }
    project = ProjectDefinition.from_dict(raw)
    options = project.flattened_slab_options()
    assert len(options) == 2
    assert [item.floor_level_id for item in options] == ["ground", "first"]
    assert [item.slab_elevation_mm for item in options] == [0, 3200]
    assert options[0].option.option_id == options[1].option.option_id


def test_reinforced_stair_method_rejects_missing_reinforcement():
    import pytest
    with pytest.raises(ValueError, match="requires a reinforcement process"):
        build_stair_sequence(
            stair_id="stair-no-steel",
            method="conventional_reinforced_cast",
            reinforcement_required=False
        )


def test_duplicate_construction_event_ids_are_rejected():
    from aster_core.construction import ConstructionEvent
    events = (
        ConstructionEvent("same", "build", "wall", "first", 0, 1, ()),
        ConstructionEvent("same", "build", "wall", "second", 1, 1, ()),
    )
    assert any("IDs must be unique" in issue for issue in validate_event_dependencies(events))


def test_foundation_pressure_mismatch_is_flagged_for_review():
    scenario = FoundationScenario(
        scenario_id="pad-mismatch", foundation_type="pad",
        founding_depth_m=1.2, loaded_area_m2=2, service_load_kN=300,
        design_contact_pressure_kPa=100, design_pressure_basis="gross",
        allowable_bearing_pressure_kPa=200, allowable_pressure_basis="gross",
        allowable_pressure_evidence="independently_tested",
        settlement_mm=None, settlement_limit_mm=None, settlement_evidence="unknown"
    )
    result = evaluate_foundation_scenario(scenario)
    assert result["bearing_status"] == "within_input_limit"
    assert result["pressure_from_load_and_area_kPa"] == 150
    assert any("does not reconcile" in item for item in result["issues"])


def test_foundation_settlement_is_compared_at_15_50_and_70_years():
    from aster_core.soil import evaluate_settlement_horizons
    scenario = FoundationScenario(
        scenario_id="raft-long-term", foundation_type="raft",
        founding_depth_m=2, loaded_area_m2=100, service_load_kN=15000,
        design_contact_pressure_kPa=150, design_pressure_basis="gross",
        allowable_bearing_pressure_kPa=200, allowable_pressure_basis="gross",
        allowable_pressure_evidence="independently_tested",
        settlement_mm=None, settlement_limit_mm=None, settlement_evidence="unknown",
        assessment_horizon_years=70,
        settlement_predictions_mm=(
            (15, 12, "engineer_checked"),
            (50, 18, "engineer_checked"),
            (70, 23, "research_reported"),
        ),
        settlement_limits_mm=((15, 25), (50, 30), (70, 35))
    )
    results = evaluate_settlement_horizons(scenario)
    assert [item["horizon_years"] for item in results] == [15, 50, 70]
    assert results[0]["status"] == "within_input_limit"
    assert results[1]["status"] == "within_input_limit"
    assert results[2]["status"] == "not_assessable"


def test_slab_and_foundation_catalogues_load_and_instantiate_options():
    from aster_core.slabs import load_slab_system_catalogue, instantiate_slab_option
    from aster_core.foundations import load_foundation_system_catalogue
    slabs = load_slab_system_catalogue()
    foundations = load_foundation_system_catalogue()
    assert len(slabs) >= 25
    assert len(foundations) == 25
    printed = instantiate_slab_option(
        "printed-ribbed-formwork",
        span_x_m=5, span_y_m=4, overall_depth_mm=300,
        design_status="concept_only",
        catalogue=slabs
    )
    assert printed.printed_formwork is True
    assert printed.design_status == "concept_only"
    assert foundations["raft-mat"].family == "shallow"
    assert "geotechnical investigation" in " ".join(foundations["raft-mat"].evidence_requirements).lower()
