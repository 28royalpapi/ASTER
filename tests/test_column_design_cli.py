import json

from aster_core.column_design_cli import main


def _write_input(tmp_path, *, biaxial=False):
    data = {
        "column_mark": "C1",
        "width_x_mm": 225.0,
        "depth_y_mm": 225.0,
        "clear_height_x_mm": 3000.0,
        "clear_height_y_mm": 3000.0,
        "effective_length_factor_x": 0.75,
        "effective_length_factor_y": 0.75,
        "braced_x": True,
        "braced_y": True,
        "design_axial_load_kN": 590.0,
        "design_moment_x_kNm": 0.0 if not biaxial else 20.0,
        "design_moment_y_kNm": 0.0 if not biaxial else 10.0,
        "concrete_cube_strength_mpa": 25.0,
        "longitudinal_steel_yield_mpa": 460.0,
        "longitudinal_steel_product_standard": "Project-certified reinforcement product",
        "longitudinal_steel_grade_label": "fy460",
        "link_steel_yield_mpa": 460.0,
        "link_steel_product_standard": "Project-certified link product",
        "link_steel_grade_label": "fy460",
        "clear_cover_to_links_mm": 30.0,
        "maximum_aggregate_size_mm": 20.0,
        "analysis_combination_id": "ULS-1",
        "analysis_action_source": "Test fixture: external analysis action envelope",
        "design_basis": "approximately_symmetric_beam_arrangement" if not biaxial else "analysis_moment_envelope",
        "beam_span_imbalance_ratio": 0.0,
        "approximately_symmetrical_beams": True,
        "uniformly_distributed_imposed_loads": True,
        "link_available_diameters_mm": [8.0, 10.0, 12.0],
        "longitudinal_available_diameters_mm": [12.0, 16.0, 20.0, 25.0, 32.0],
        "allowed_longitudinal_bar_counts": [4, 8],
        "link_spacing_increment_mm": 25.0,
    }
    path = tmp_path / "column.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_column_design_cli_writes_calculation_report_json(tmp_path, monkeypatch, capsys):
    source = _write_input(tmp_path)
    output = tmp_path / "result.json"
    monkeypatch.setattr(
        "sys.argv",
        ["aster-column-design", "--input", str(source), "--output", str(output)],
    )

    exit_code = main()
    printed_path = capsys.readouterr().out.strip()
    result = json.loads(output.read_text(encoding="utf-8"))

    assert exit_code == 0
    assert printed_path == str(output.resolve())
    assert result["status"] == "preliminary_member_check_pass_engineering_review_required"
    assert result["longitudinal_bar_designation"] == "4Y16"
    assert result["column_links"]["designation"] == "Y8"
    assert result["issue_for_construction"] is False
    assert result["professional_review_required"] is True
    assert any("4Y12" in step and "reject" in step for step in result["calculation_steps"])


def test_column_design_cli_returns_blocked_for_biaxial_case(tmp_path, monkeypatch, capsys):
    source = _write_input(tmp_path, biaxial=True)
    monkeypatch.setattr(
        "sys.argv", ["aster-column-design", "--input", str(source)]
    )

    exit_code = main()
    result = json.loads(capsys.readouterr().out)

    assert exit_code == 2
    assert result["status"] == "not_supported_requires_additional_engineering"
    assert any("Biaxial column interaction" in reason
               for reason in result["unsupported_reasons"])
    assert result["issue_for_construction"] is False
