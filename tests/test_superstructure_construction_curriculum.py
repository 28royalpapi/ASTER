import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_multi_storey_and_bungalow_paths_are_distinct_and_complete():
    curriculum = _load(
        "data/curriculum/aster_superstructure_construction_curriculum_v1.json"
    )
    multi = curriculum["multi_storey_pathway"]["stages"]
    bungalow = curriculum["bungalow_pathway"]["stages"]

    assert len(multi) == 11
    assert len(bungalow) == 8
    assert len({stage["id"] for stage in multi + bungalow}) == 19
    assert [stage["order"] for stage in multi] == list(range(1, 12))
    assert [stage["order"] for stage in bungalow] == list(range(1, 9))
    assert all(stage["path"] == "multi_storey_rc_frame" for stage in multi)
    assert all(stage["path"] == "bungalow_masonry_or_hybrid" for stage in bungalow)
    assert all(stage.get("dependencies") for stage in multi + bungalow)
    assert all(stage.get("engineering_reason") for stage in multi + bungalow)
    assert all(stage.get("hold_points") for stage in multi + bungalow)


def test_each_construction_stage_has_5000_examples_but_none_are_claimed_generated():
    curriculum = _load(
        "data/curriculum/aster_superstructure_construction_curriculum_v1.json"
    )
    all_stages = (
        curriculum["multi_storey_pathway"]["stages"]
        + curriculum["bungalow_pathway"]["stages"]
    )
    programme = curriculum["example_programme"]

    assert len(all_stages) == 19
    assert all(stage["target_examples"] == 5_000 for stage in all_stages)
    assert programme["stage_count"] == 19
    assert programme["target_records_per_stage"] == 5_000
    assert programme["total_target_records"] == 95_000
    assert programme["generated_records"] == 0
    assert programme["accepted_records"] == 0
    assert programme["trained_records"] == 0
    assert len(programme["required_case_families"]) == 10
    assert programme["equal_quota_per_case_family"] == 500


def test_starter_bars_kickers_and_falsework_are_not_confused():
    curriculum = _load(
        "data/curriculum/aster_superstructure_construction_curriculum_v1.json"
    )
    multi = curriculum["multi_storey_pathway"]["stages"]
    starter = next(stage for stage in multi if stage["id"] == "ms-01-column-starter-bars-and-kickers")
    decking = next(stage for stage in multi if stage["id"] == "ms-03-first-floor-falsework-and-decking")
    text = " ".join(starter["actions"] + [starter["engineering_reason"]]).lower()

    assert "starter" in text
    assert "kicker" in text
    assert "not a substitute" in text
    assert "falsework" in " ".join(decking["actions"]).lower()
    assert "scaffold access is not a substitute for designed falsework" in decking["engineering_reason"].lower()


def test_bungalow_base_is_not_assumed_to_be_a_wall_bearing_slab():
    curriculum = _load(
        "data/curriculum/aster_superstructure_construction_curriculum_v1.json"
    )
    stage = curriculum["bungalow_pathway"]["stages"][0]
    text = " ".join(stage["actions"] + [stage["engineering_reason"]]).lower()

    assert "oversite" in text
    assert "do not assume" in text
    assert "wall loads" in text


def test_stair_geometry_and_stair_structural_design_are_separate():
    curriculum = _load(
        "data/curriculum/aster_superstructure_construction_curriculum_v1.json"
    )
    stair = next(
        stage
        for stage in curriculum["multi_storey_pathway"]["stages"]
        if stage["id"] == "ms-06-staircase-geometry-and-structure"
    )
    reference = stair["code_reference_dimensions"]

    assert reference["source"] == "Nigeria National Building Code 2006, Section 7.17, interior exit stairways; use only after confirming adoption, applicable use group and current authority requirements"
    assert reference["general_exit_stair_reference"]["minimum_riser_mm"] == 100
    assert reference["general_exit_stair_reference"]["maximum_riser_mm"] == 180
    assert reference["general_exit_stair_reference"]["minimum_tread_depth_mm"] == 280
    assert reference["general_exit_stair_reference"]["minimum_headroom_mm"] == 2100
    assert "not universal" in reference["warning"].lower()
    assert "does not prove structural adequacy" in stair["engineering_reason"].lower()


def test_construction_standards_registry_records_local_codes_and_edition_status():
    registry = _load(
        "data/standards/aster_construction_execution_registry_v1.json"
    )
    by_id = {item["id"]: item for item in registry["standards"]}

    assert len(by_id) == 13
    assert "NIS 117:2024" in by_id["NIS-117-2024"]["title"]
    assert "NIS 978:2017" in by_id["NIS-978-2017"]["title"]
    assert by_id["BS-EN-13670-2009"]["status"] == "current_under_review_at_bsi_as_of_2026-12-07"
    assert by_id["BS-EN-13670-2026"]["status"] == "planned_publication_not_yet_published_as_of_2026-12-07"
    assert by_id["BS-5975-2-2024"]["status"] == "current_bsi_publication"
    assert by_id["BS-8666-2020"]["status"] == "current_bsi_publication"
    stair = registry["nigeria_stair_reference"]["requirements"]
    assert stair["minimum_riser_mm"] == 100
    assert stair["maximum_riser_mm"] == 180
    assert stair["minimum_tread_depth_mm"] == 280
    assert "universal residential-stair dimensions" in registry["nigeria_stair_reference"]["safety_note"].lower()


def test_structural_system_and_construction_hold_points_are_mandatory():
    curriculum = _load(
        "data/curriculum/aster_superstructure_construction_curriculum_v1.json"
    )
    assert curriculum["structural_system_classifier"]["required_before_path_selection"] is True
    assert len(curriculum["structural_system_classifier"]["systems"]) >= 4
    assert len(curriculum["structural_system_classifier"]["abstention_conditions"]) >= 5
    assert curriculum["construction_stage_record_contract"]["required_fields"]
    assert any("hold point" in x.lower() for x in curriculum["governing_principles"])


def test_every_stage_has_a_normal_and_hold_point_seed_case():
    pack = _load(
        "data/curriculum/aster_superstructure_construction_seed_cases_v1.json"
    )
    curriculum = _load(
        "data/curriculum/aster_superstructure_construction_curriculum_v1.json"
    )
    all_stages = (
        curriculum["multi_storey_pathway"]["stages"]
        + curriculum["bungalow_pathway"]["stages"]
    )
    stage_ids = {stage["id"] for stage in all_stages}
    records = pack["records"]

    assert pack["seed_record_count"] == 38
    assert pack["stage_coverage_count"] == 19
    assert pack["generated_training_records"] == 0
    assert pack["accepted_training_records"] == 0
    assert pack["trained_records"] == 0
    assert {record["stage_id"] for record in records} == stage_ids
    for stage_id in stage_ids:
        stage_records = [record for record in records if record["stage_id"] == stage_id]
        assert len(stage_records) == 2
        assert {record["case_family"] for record in stage_records} == {
            "complete_normal_case_with_drawing_and_specification_evidence",
            "missing_information_and_safe_abstention_or_nonconforming_work",
        }
        assert all(record["review_status"] == "authored_seed_pending_qualified_review"
                   for record in stage_records)
        assert all(record["training_status"] == "not_accepted_not_trained"
                   for record in stage_records)


def test_curriculum_counts_seed_cases_separately_from_generated_training_data():
    curriculum = _load(
        "data/curriculum/aster_superstructure_construction_curriculum_v1.json"
    )
    programme = curriculum["example_programme"]
    assert programme["authored_seed_case_records"] == 38
    assert programme["seed_stage_coverage"] == 19
    assert programme["generated_records"] == 0
    assert programme["accepted_records"] == 0
    assert programme["trained_records"] == 0


def test_seed_cases_have_reference_answers_and_stage_specific_validation_checks():
    pack = _load(
        "data/curriculum/aster_superstructure_construction_seed_cases_v1.json"
    )
    assert pack["records_with_expected_answer"] == 38
    for record in pack["records"]:
        assert record["expected_answer"]
        assert len(record["validation_checklist"]) >= 4
        assert record["prohibited_shortcuts"]
        assert record["answer_status"] == "authored_reference_guidance_pending_qualified_review"
        assert record["example_scope"] == "qualitative_process_and_evidence_case_no_project_specific_numeric_design"
        assert record["numeric_oracle_status"] == "not_applicable_no_project_geometry_or_design_actions_supplied"
        assert record["training_status"] == "not_accepted_not_trained"
