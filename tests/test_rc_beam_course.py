import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COURSE_PATH = ROOT / "data/curriculum/aster_rc_beam_course_v1.json"


def _course():
    return json.loads(COURSE_PATH.read_text(encoding="utf-8"))


def test_rc_beam_course_has_a_complete_and_ordered_lesson_path():
    course = _course()
    lessons = course["lessons"]
    lesson_ids = [lesson["lesson_id"] for lesson in lessons]

    assert len(lessons) == 12
    assert len(lesson_ids) == len(set(lesson_ids))
    assert lesson_ids[0] == "BM-01-beam-role-and-load-path"
    assert lesson_ids[-1] == "BM-12-drawings-constructability-and-quality"
    assert all(lesson.get("outcomes") for lesson in lessons)
    assert all(lesson.get("content") for lesson in lessons)
    assert all(lesson.get("required_example") for lesson in lessons)
    assert all(lesson.get("assessment") for lesson in lessons)


def test_rc_beam_example_quotas_are_exact_but_not_misreported_as_generated():
    course = _course()
    programme = course["example_programme"]
    quotas = programme["quota_by_lesson"]
    lesson_ids = {lesson["lesson_id"] for lesson in course["lessons"]}

    assert len(quotas) == len(course["lessons"])
    assert {item["lesson_id"] for item in quotas} == lesson_ids
    assert sum(item["target"] for item in quotas) == 10_000
    assert programme["target_record_count"] == 10_000
    assert programme["generated_record_count"] == 0
    assert programme["accepted_record_count"] == 0
    assert programme["status"] == "target_and_generation_contract_only"


def test_beam_course_has_code_family_and_jurisdiction_guards():
    course = _course()
    policy = course["standards_policy"]
    families = {item["family"] for item in policy["concrete_design_code_families"]}

    assert "Eurocode 2" in families
    assert "ACI" in families
    assert "Legacy British Standard" in families
    assert "Indian Standard" in families
    assert "Australian Standard" in families
    assert "project_country" in policy["mandatory_project_fields"]
    assert "standard_edition_and_amendments" in policy["mandatory_project_fields"]
    assert "never blend" in policy["rule"].lower()
    assert "Do not reproduce" in policy["licensed_content_rule"]


def test_rc_frame_is_not_confused_with_load_bearing_masonry_or_lintels():
    course = _course()
    guardrails = " ".join(course["engineering_guardrails"]).lower()

    assert "masonry infill is not automatically part" in guardrails
    assert "load-bearing masonry" in guardrails
    assert "lintel" in guardrails
    assert "ceiling is not a roof" in guardrails
    assert "may be visually concealed" in guardrails


def test_beam_course_is_not_claimed_to_be_taught_or_model_trained():
    course = _course()

    assert course["status"] == "authored_course_specification_examples_not_generated_not_trained"
    assert course["example_programme"]["status"] == "target_and_generation_contract_only"
    assert course["example_programme"]["generated_record_count"] == 0
    assert any("not reported as generated" in gate for gate in course["release_gates"])


def test_prota_visible_code_candidates_are_catalogued_without_false_support_claims():
    raw = json.loads(
        (ROOT / "data/standards/aster_design_code_registry_v1.json").read_text(
            encoding="utf-8"
        )
    )
    assert raw["status"] == "catalogue_of_candidate_code_routes_not_implemented_support"
    assert len(raw["disciplines"]) == 6
    routes = [
        route
        for discipline in raw["disciplines"]
        for route in discipline["candidate_routes"]
    ]
    assert len(routes) == 36
    labels = {route["display_label"] for route in routes}
    assert {"EN 1992", "ACI 318", "BS 8110", "EN 1998", "AISC 360",
            "AISI S100", "EN 1991", "ASCE 7", "EN 1996 (Eurocode 6)",
            "BS 5628"} <= labels
    assert all(route["identity_status"] != "implemented" for route in routes)
    assert len(raw["discipline_gaps_to_resolve"]) >= 6
    assert raw["global_policy"]["no_cross_code_formula_mixing"] is True
