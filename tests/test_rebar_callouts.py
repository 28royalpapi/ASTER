import math

import pytest

from aster_core.rebar_callouts import (
    RebarCalloutError,
    compare_longitudinal_area_to_required,
    parse_column_link_callout,
    parse_longitudinal_bar_callout,
)


def _legend():
    return {
        "longitudinal_bars":{
            "pattern":"^(?P<count>\\d+)(?P<bar_type>[A-Za-z])(?P<diameter>\\d+(?:\\.\\d+)?)$",
            "bar_types":{
                "Y":{
                    "material_id":"REBAR-GRADE-500",
                    "material_grade":"Grade 500 (project legend definition)",
                    "product_standard":"Project-specified reinforcement product standard",
                    "legend_reference":"S-001 reinforcement legend note 4",
                }
            },
        },
        "transverse_links":{
            "pattern":"^(?P<bar_type>[A-Za-z])(?P<diameter>\\d+(?:\\.\\d+)?)[-@](?P<spacing>\\d+(?:\\.\\d+)?)$",
            "bar_types":{
                "R":{
                    "material_id":"REBAR-LINK-GRADE",
                    "material_grade":"Link grade per project legend",
                    "product_standard":"Project-specified reinforcement product standard",
                    "legend_reference":"S-001 reinforcement legend note 5",
                }
            },
        },
    }


def test_4y16_is_parsed_from_project_legend_and_steel_area_is_calculated():
    parsed=parse_longitudinal_bar_callout("4Y16",_legend())
    expected=4*math.pi*16**2/4
    assert parsed.count==4
    assert parsed.nominal_diameter_mm==16
    assert parsed.total_area_mm2==pytest.approx(expected)
    assert parsed.material_grade=="Grade 500 (project legend definition)"
    assert parsed.arrangement_status=="not_interpreted_from_callout_alone"


def test_area_comparison_is_explicitly_not_a_column_design_check():
    parsed=parse_longitudinal_bar_callout("4Y16",_legend())
    result=compare_longitudinal_area_to_required(
        parsed,700,required_area_source_reference="verified column section design demand calculation C-01"
    )
    assert result["area_only_result"]=="provided_area_meets_supplied_area_demand"
    assert result["engineering_use_status"]=="steel_area_comparison_only_not_a_column_design_check"


def test_column_links_parse_spacing_but_leave_leg_count_and_confinement_unknown():
    parsed=parse_column_link_callout("R8-150",_legend())
    assert parsed.nominal_diameter_mm==8
    assert parsed.spacing_mm==150
    assert parsed.leg_count_status=="unknown_until_detail_or_schedule_is_interpreted"
    assert any("No generic code spacing" in item for item in parsed.notes)


def test_bar_token_without_drawing_legend_definition_is_rejected():
    legend=_legend()
    legend["longitudinal_bars"]["bar_types"]={}
    with pytest.raises(RebarCalloutError,match="bar_types"):
        parse_longitudinal_bar_callout("4Y16",legend)


def test_notation_pattern_mismatch_is_not_guessed():
    with pytest.raises(RebarCalloutError,match="does not match"):
        parse_longitudinal_bar_callout("4Y16 T&B",_legend())


def test_missing_legend_reference_or_invalid_required_area_is_rejected():
    legend=_legend()
    legend["longitudinal_bars"]["bar_types"]["Y"]["legend_reference"]=""
    with pytest.raises(RebarCalloutError,match="legend_reference"):
        parse_longitudinal_bar_callout("4Y16",legend)
    parsed=parse_longitudinal_bar_callout("4Y16",_legend())
    with pytest.raises(RebarCalloutError,match="positive"):
        compare_longitudinal_area_to_required(parsed,0,required_area_source_reference="source")
