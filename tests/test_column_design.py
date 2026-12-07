import math

import pytest

from aster_core.column_design import (
    ColumnDesignRequest,
    design_rectangular_rc_column,
)


def _base_request(**overrides):
    values = dict(
        column_mark="C1",
        width_x_mm=225.0,
        depth_y_mm=225.0,
        clear_height_x_mm=3000.0,
        clear_height_y_mm=3000.0,
        effective_length_factor_x=0.75,
        effective_length_factor_y=0.75,
        braced_x=True,
        braced_y=True,
        design_axial_load_kN=590.0,
        design_moment_x_kNm=0.0,
        design_moment_y_kNm=0.0,
        concrete_cube_strength_mpa=25.0,
        longitudinal_steel_yield_mpa=460.0,
        longitudinal_steel_product_standard="Project-specified certified high-yield reinforcement",
        longitudinal_steel_grade_label="fy460",
        link_steel_yield_mpa=460.0,
        link_steel_product_standard="Project-specified certified link reinforcement",
        link_steel_grade_label="fy460",
        clear_cover_to_links_mm=30.0,
        maximum_aggregate_size_mm=20.0,
        analysis_combination_id="ULS-1",
        analysis_action_source="independently supplied column load-take-down envelope",
        design_basis="approximately_symmetric_beam_arrangement",
        beam_span_imbalance_ratio=0.0,
        approximately_symmetrical_beams=True,
        uniformly_distributed_imposed_loads=True,
        link_available_diameters_mm=(8.0, 10.0, 12.0),
        longitudinal_available_diameters_mm=(12.0, 16.0, 20.0, 25.0, 32.0),
        allowed_longitudinal_bar_counts=(4, 8),
        link_spacing_increment_mm=25.0,
    )
    values.update(overrides)
    return ColumnDesignRequest(**values)


def test_bs8110_equation_39_axial_column_matches_independent_hand_calculation():
    result = design_rectangular_rc_column(_base_request())

    gross_area = 225.0 * 225.0
    required_area = (
        590_000.0 - 0.35 * 25.0 * gross_area
    ) / (0.67 * 460.0 - 0.35 * 25.0)
    provided_area = 4.0 * math.pi * 16.0**2 / 4.0
    expected_capacity = (
        0.35 * 25.0 * (gross_area - provided_area)
        + 0.67 * 460.0 * provided_area
    ) / 1000.0

    assert result.status == "preliminary_member_check_pass_engineering_review_required"
    assert result.method == "BS8110_eq39_short_braced_symmetric_beam_arrangement"
    assert result.classification_x == "short"
    assert result.classification_y == "short"
    assert result.slenderness_x == pytest.approx(10.0)
    assert result.slenderness_y == pytest.approx(10.0)
    assert result.required_steel_area_mm2 == pytest.approx(required_area, abs=0.2)
    assert result.longitudinal_bar_designation == "4T16"
    assert result.provided_steel_area_mm2 == pytest.approx(provided_area)
    assert result.axial_capacity_kN == pytest.approx(expected_capacity, abs=0.1)
    assert result.axial_capacity_kN >= result.design_axial_load_kN
    assert any("4T12" in step and "reject" in step for step in result.calculation_steps)
    assert any("4T16" in step and "selected" in step for step in result.calculation_steps)
    assert result.column_links.designation == "T8"
    assert result.column_links.code_minimum_diameter_mm == pytest.approx(6.0)
    assert result.column_links.code_maximum_spacing_mm == pytest.approx(192.0)
    assert result.column_links.spacing_mm == pytest.approx(175.0)
    assert result.shear_design_status == "not_evaluated"
    assert result.issue_for_construction is False


def test_bs8110_equation_38_is_an_explicit_nominal_eccentricity_route():
    request = _base_request(
        design_axial_load_kN=400.0,
        design_basis="nominal_eccentricity_only",
        approximately_symmetrical_beams=False,
        beam_span_imbalance_ratio=None,
    )
    result = design_rectangular_rc_column(request)

    gross = 225.0 * 225.0
    required = (
        400_000.0 - 0.40 * 25.0 * gross
    ) / (0.75 * 460.0 - 0.40 * 25.0)
    assert result.method == "BS8110_eq38_short_axial_nominal_eccentricity"
    assert result.required_steel_area_mm2 == pytest.approx(max(0.004 * gross, required))
    assert result.minimum_moment_x_kNm == 0.0
    assert result.minimum_moment_y_kNm == 0.0


def test_equation_39_rejects_beam_span_imbalance_over_fifteen_percent():
    with pytest.raises(ValueError, match="no more than 15%"):
        _base_request(beam_span_imbalance_ratio=0.16)


def test_equation_39_requires_uniformly_distributed_imposed_loading():
    with pytest.raises(ValueError, match="uniformly distributed imposed loads"):
        _base_request(uniformly_distributed_imposed_loads=False)


def test_short_column_with_uniaxial_moment_uses_section_strain_compatibility():
    result = design_rectangular_rc_column(
        _base_request(
            column_mark="C2",
            width_x_mm=300.0,
            depth_y_mm=300.0,
            design_axial_load_kN=400.0,
            design_moment_x_kNm=25.0,
            design_basis="analysis_moment_envelope",
        )
    )
    assert result.method == "BS8110_uniaxial_rectangular_strain_compatibility"
    assert result.design_moment_axis == "x"
    assert result.design_moment_kNm >= 25.0
    assert result.moment_capacity_kNm >= result.design_moment_kNm
    assert result.utilisation_ratio <= 1.0
    assert result.longitudinal_bar_designation is not None
    assert result.required_steel_area_mm2 is None
    assert any("continuous As,req interpolation is not reported" in step
               for step in result.calculation_steps)


def test_minimum_eccentricity_is_applied_to_moment_designed_short_column():
    result = design_rectangular_rc_column(
        _base_request(
            width_x_mm=300.0,
            depth_y_mm=300.0,
            design_axial_load_kN=400.0,
            design_moment_x_kNm=1.0,
            design_basis="analysis_moment_envelope",
        )
    )
    # min(0.05 x 300 mm, 20 mm) = 15 mm; 400 kN x 0.015 m = 6 kN m
    assert result.minimum_moment_x_kNm == pytest.approx(6.0)
    assert result.design_moment_kNm >= 6.0


def test_braced_slender_column_uses_bs8110_end_moment_envelope():
    result = design_rectangular_rc_column(
        _base_request(
            column_mark="C3",
            width_x_mm=300.0,
            depth_y_mm=300.0,
            clear_height_x_mm=6000.0,
            effective_length_factor_x=1.0,
            design_axial_load_kN=400.0,
            design_moment_x_kNm=20.0,
            design_basis="analysis_moment_envelope",
            end_moment_1_x_kNm=-5.0,
            end_moment_2_x_kNm=20.0,
        )
    )
    assert result.classification_x == "slender"
    assert result.additional_moment_x_kNm == pytest.approx(24.0)
    assert result.method == "BS8110_uniaxial_rectangular_strain_compatibility"
    assert result.design_moment_kNm == pytest.approx(34.0)
    assert any("Mi + Madd" in step and "governing" in step
               for step in result.calculation_steps)


def test_braced_slender_column_abstains_without_signed_end_moments():
    result = design_rectangular_rc_column(
        _base_request(
            column_mark="C4",
            clear_height_x_mm=6000.0,
            effective_length_factor_x=1.0,
            design_axial_load_kN=400.0,
            design_basis="analysis_moment_envelope",
            design_moment_x_kNm=20.0,
        )
    )
    assert result.status == "not_supported_requires_additional_engineering"
    assert any("signed end moments M1 and M2" in item
               for item in result.unsupported_reasons)


def test_unbraced_slender_column_abstains_instead_of_claiming_a_design():
    result = design_rectangular_rc_column(
        _base_request(
            clear_height_x_mm=6000.0,
            effective_length_factor_x=1.0,
            braced_x=False,
            design_axial_load_kN=400.0,
        )
    )
    assert result.status == "not_supported_requires_additional_engineering"
    assert any("global sway/P-Delta" in item for item in result.unsupported_reasons)
    assert result.issue_for_construction is False
    assert result.longitudinal_bar_designation is None


def test_biaxial_moment_column_abstains_instead_of_checking_axes_separately():
    result = design_rectangular_rc_column(
        _base_request(
            width_x_mm=300.0,
            depth_y_mm=300.0,
            design_axial_load_kN=400.0,
            design_moment_x_kNm=25.0,
            design_moment_y_kNm=10.0,
            design_basis="analysis_moment_envelope",
        )
    )
    assert result.status == "not_supported_requires_additional_engineering"
    assert any("Biaxial column interaction" in item for item in result.unsupported_reasons)


def test_link_diameter_and_spacing_follow_longitudinal_bar_containment_rules():
    result = design_rectangular_rc_column(_base_request())
    links = result.column_links
    assert links.code_minimum_diameter_mm == max(6.0, 16.0 / 4.0)
    assert links.diameter_mm >= links.code_minimum_diameter_mm
    assert links.spacing_mm <= links.code_maximum_spacing_mm
    assert links.spacing_mm == 175.0
    assert "compression bars" in " ".join(links.purpose)


def test_project_spacing_cap_is_reported_separately_from_code_spacing():
    result = design_rectangular_rc_column(
        _base_request(project_link_spacing_cap_mm=150.0)
    )
    assert result.column_links.code_maximum_spacing_mm == pytest.approx(192.0)
    assert result.column_links.spacing_mm == pytest.approx(150.0)
    assert any("not labelled as a BS 8110" in note for note in result.column_links.notes)


def test_bars_fit_inside_cover_and_aggregate_clearance():
    result = design_rectangular_rc_column(_base_request())
    assert len(result.bars) == 4
    offset = 30.0 + result.column_links.diameter_mm + result.longitudinal_bar_diameter_mm / 2.0
    assert all(bar.x_mm >= offset for bar in result.bars)
    assert all(bar.y_mm >= offset for bar in result.bars)
