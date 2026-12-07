import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_superstructure_path_distinguishes_frame_from_load_bearing_masonry():
    raw = json.loads(
        (ROOT / "data/curriculum/aster_superstructure_learning_path_v1.json").read_text(
            encoding="utf-8"
        )
    )
    systems = {item["system_id"]: item for item in raw["structural_system_classifier"]["system_options"]}
    assert "reinforced_concrete_frame" in systems
    assert "load_bearing_masonry" in systems
    assert systems["reinforced_concrete_frame"]["wall_roles"][0] == "infill"
    assert "load_bearing_masonry" in systems["load_bearing_masonry"]["wall_roles"]
    assert len(raw["structural_system_classifier"]["abstention_conditions"]) >= 5


def test_superstructure_learning_sequence_has_beams_after_columns_and_before_slabs():
    raw = json.loads(
        (ROOT / "data/curriculum/aster_superstructure_learning_path_v1.json").read_text(
            encoding="utf-8"
        )
    )
    modules = raw["learning_sequence"]
    ids = [item["module_id"] for item in modules]
    assert ids.index("reinforced_concrete_columns") < ids.index("reinforced_concrete_beams")
    assert ids.index("reinforced_concrete_beams") < ids.index("reinforced_concrete_slabs")
    beam = next(item for item in modules if item["module_id"] == "reinforced_concrete_beams")
    assert beam["lesson_count"] == 12
    assert beam["example_target"] == 10_000
    assert beam["generated_examples"] == 0
    assert beam["accepted_examples"] == 0


def test_frame_and_masonry_construction_sequences_are_separate_and_evidence_gated():
    raw = json.loads(
        (ROOT / "data/curriculum/aster_superstructure_learning_path_v1.json").read_text(
            encoding="utf-8"
        )
    )
    stages = raw["construction_stage_templates"]
    assert len(stages["reinforced_concrete_frame_typical_not_mandatory"]) >= 8
    assert len(stages["load_bearing_masonry_typical_not_mandatory"]) >= 5
    assert "not universal" in stages["stage_selection_rule"]
    invariants = " ".join(raw["critical_system_invariants"]).lower()
    assert "beam is not automatically a lintel" in invariants
    assert "ceiling finish is distinct from the roof" in invariants
    assert "concealed-column" in invariants


def test_learning_path_does_not_claim_course_delivery_or_model_training():
    raw = json.loads(
        (ROOT / "data/curriculum/aster_superstructure_learning_path_v1.json").read_text(
            encoding="utf-8"
        )
    )
    assert raw["evidence_policy"]["course_outline_is_not_taught"] is True
    assert raw["evidence_policy"]["quota_is_not_generated_data"] is True
    assert raw["evidence_policy"]["numerical_design_requires_independent_oracle"] is True


def test_canonical_path_links_construction_stage_curriculum_and_realistic_counts():
    raw = json.loads(
        (ROOT / "data/curriculum/aster_superstructure_learning_path_v1.json").read_text(
            encoding="utf-8"
        )
    )
    construction = raw["construction_methodology_reference"]
    assert construction["file"] == "data/curriculum/aster_superstructure_construction_curriculum_v1.json"
    assert construction["stage_count"] == 19
    assert construction["multi_storey_stage_count"] == 11
    assert construction["bungalow_stage_count"] == 8
    assert construction["example_target_per_stage"] == 5_000
    assert construction["total_example_target"] == 95_000
    assert construction["generated_examples"] == 0
    assert construction["accepted_examples"] == 0
