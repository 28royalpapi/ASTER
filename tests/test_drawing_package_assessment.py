from aster_core.drawing_package_assessment import assess_drawing_packages


def p(number, kind, floors=(), views=(), text="", flags=()):
    return {
        "page_number": number, "page_id": f"page-{number:04d}", "page_type": kind,
        "floor_candidates": list(floors), "view_candidates": list(views),
        "extracted_text_preview": text, "preview_image": f"pages/page-{number:04d}.png",
        "render_status": "rendered", "review_flags": list(flags),
    }


def m(pages, digest="a" * 64):
    return {"source_sha256": digest, "page_count": len(pages), "pages": pages}


def test_elevation_level_labels_do_not_count_as_floor_plan_levels():
    arch = m([
        p(1, "floor_plan", ("ground",), ("floor_plan",), "GROUND FLOOR PLAN"),
        p(2, "elevation", ("ground", "first"), ("elevation",),
          "REAR ELEVATION GROUND FLOOR LEVEL FIRST FLOOR LEVEL"),
    ])
    report = assess_drawing_packages(arch)
    assert report["architectural_storey_candidates"] == ["ground"]
    assert report["above_grade_storey_count_candidate"] == 1
    assert report["storey_scope_status"] == "single_floor_plan_scope_confirmation_required"


def test_confirmed_complete_ground_plan_plus_roof_is_bungalow_candidate():
    arch = m([
        p(1, "floor_plan", ("ground",), ("floor_plan",), "GROUND FLOOR PLAN"),
        p(2, "roof_plan", ("roof",), ("roof_plan",), "ROOF PLAN"),
    ])
    report = assess_drawing_packages(arch, whole_building_scope_confirmed=True)
    assert report["building_typology_candidate"] == "bungalow_candidate"
    assert report["architectural_roof_plan_page_numbers"] == [2]


def test_one_floor_without_roof_does_not_infer_roof_form():
    report = assess_drawing_packages(
        m([p(1, "floor_plan", ("ground",), ("floor_plan",), "GROUND FLOOR PLAN")]),
        whole_building_scope_confirmed=True,
    )
    assert report["building_typology_candidate"] == "single_storey_roof_form_unknown"


def test_two_floor_plan_levels_are_multistorey():
    arch = m([
        p(1, "floor_plan", ("ground",), ("floor_plan",), "GROUND FLOOR PLAN"),
        p(2, "floor_plan", ("first",), ("floor_plan",), "FIRST FLOOR PLAN"),
    ])
    report = assess_drawing_packages(arch)
    assert report["above_grade_storey_count_candidate"] == 2
    assert report["building_typology_candidate"] == "multi_storey_building_candidate"


def test_architectural_and_structural_floor_mismatch_is_flagged():
    arch = m([
        p(1, "floor_plan", ("ground",), ("floor_plan",), "GROUND FLOOR PLAN"),
        p(2, "floor_plan", ("first",), ("floor_plan",), "FIRST FLOOR PLAN"),
    ])
    struct = m([p(1, "floor_plan", ("ground",), ("floor_plan",), "GROUND FLOOR FRAMING PLAN")], "b" * 64)
    report = assess_drawing_packages(arch, struct)
    assert report["structural_coordination"]["architectural_levels_without_structural_plan"] == ["first"]


def test_design_and_remaining_life_claims_are_blocked_without_evidence():
    report = assess_drawing_packages(
        m([p(1, "floor_plan", ("ground",), ("floor_plan",), "GROUND FLOOR PLAN")])
    )
    assert report["structural_design_status"] == "not_designed_not_checked_not_for_construction"
    assert report["remaining_service_life_status"].startswith("not_assessable_from_drawings_alone")
    assert report["design_working_life_status"].startswith("not_assessable_until_project_requirements")


def test_written_two_storey_description_conflicts_with_one_plan_level():
    arch = m([p(1, "floor_plan", ("ground",), ("floor_plan",), "PROPOSED TWO STOREY HOUSE GROUND FLOOR PLAN")])
    report = assess_drawing_packages(arch)
    assert report["storey_scope_status"] == "drawing_scope_conflict_with_written_storey_description"
    assert "written_storey_description_conflicts_with_distinct_plan_levels" in report["coordination_flags"]


def test_image_only_pages_remain_in_page_inventory_and_are_flagged():
    arch = m([
        p(1, "unknown", text="", flags=("raster_dominant_page_ocr_or_visual_review_required",)),
        p(2, "floor_plan", ("ground",), ("floor_plan",), "GROUND FLOOR PLAN"),
    ])
    report = assess_drawing_packages(arch)
    assert len(report["page_inventory"]["architectural"]) == 2
    assert "image_only_pages_need_ocr_or_visual_interpretation" in report["coordination_flags"]



def test_structural_framing_plan_is_detected_without_floor_plan_title():
    arch = m([
        p(1, "floor_plan", ("ground",), ("floor_plan",), "GROUND FLOOR PLAN"),
        p(2, "floor_plan", ("first",), ("floor_plan",), "FIRST FLOOR PLAN"),
    ])
    struct = m([
        p(1, "structural_drawing", ("ground",), ("structural_drawing",),
          "STRUCTURAL GROUND FLOOR FRAMING PLAN"),
        p(2, "structural_drawing", ("first",), ("structural_drawing",),
          "FIRST FLOOR BEAM AND COLUMN LAYOUT"),
    ], "b" * 64)
    report = assess_drawing_packages(arch, struct)
    assert report["structural_plan_page_numbers"] == [1, 2]
    assert report["structural_storey_candidates"] == ["ground", "first"]
    assert report["structural_coordination"]["architectural_levels_without_structural_plan"] == []


def test_raster_flags_are_promoted_to_package_review_flags():
    arch = m([
        p(1, "unknown", text="", flags=("raster_dominant_page_ocr_or_visual_review_required",)),
        p(2, "floor_plan", ("ground",), ("floor_plan",), "GROUND FLOOR PLAN"),
    ])
    report = assess_drawing_packages(arch)
    assert "image_only_pages_need_ocr_or_visual_interpretation" in report["coordination_flags"]
