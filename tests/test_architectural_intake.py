from aster_core.architectural_intake import SheetEvidence, classify_text, group_sheets_into_floors


def test_adjacent_ground_and_first_floor_sheets_are_kept_as_distinct_storeys():
    ground = SheetEvidence("sheet-a", "a.dxf", "dxf", extracted_text=["GROUND FLOOR PLAN"])
    first = SheetEvidence("sheet-b", "b.dxf", "dxf", extracted_text=["FIRST FLOOR PLAN"])
    index = group_sheets_into_floors([ground, first])
    assert index["floor_order"] == ["ground", "first"]
    assert index["floors"] == [
        {"floor_id": "ground", "sheet_ids": ["sheet-a"]},
        {"floor_id": "first", "sheet_ids": ["sheet-b"]},
    ]
    assert index["unassigned_sheet_ids"] == []


def test_ambiguous_or_multi_label_sheet_is_not_assigned_by_guess():
    ambiguous = SheetEvidence("sheet-a", "a.dxf", "dxf", extracted_text=["PLAN"])
    mixed = SheetEvidence("sheet-b", "b.dxf", "dxf", extracted_text=["GROUND FLOOR", "FIRST FLOOR"])
    mixed.floor_candidates, _, _ = classify_text(mixed.extracted_text)
    index = group_sheets_into_floors([ambiguous, mixed])
    assert index["floor_order"] == []
    assert index["unassigned_sheet_ids"] == ["sheet-a", "sheet-b"]


def test_architectural_opening_is_not_relabelled_as_structural_column():
    _, _, evidence = classify_text(["WINDOW", "DOOR OPENING", "GRID A", "LEVEL 1"])
    assert "opening" in evidence
    assert "grid" in evidence
    assert "level" in evidence
    assert "column" not in evidence
