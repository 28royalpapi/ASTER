import pytest

from aster_core.research_models import estimate_interlayer_bond_from_2026_study


def test_interlayer_research_model_requires_explicit_calibration_match():
    with pytest.raises(ValueError, match="explicit confirmation"):
        estimate_interlayer_bond_from_2026_study(
            printing_interval_hours=0.5,
            air_temperature_c=30,
            relative_humidity_pct=55,
            wind_speed_m_s=2,
            calibration_match_confirmed=False,
            calibration_reference="LAB-01",
        )


def test_interlayer_research_model_returns_bounded_labeled_estimate():
    result = estimate_interlayer_bond_from_2026_study(
        printing_interval_hours=0.5,
        air_temperature_c=30,
        relative_humidity_pct=55,
        wind_speed_m_s=2,
        calibration_match_confirmed=True,
        calibration_reference="LAB-RESEARCH-MATCH-01",
    )
    assert result.value == pytest.approx(1.3788)
    assert result.unit == "MPa"
    assert result.source_reported_r_squared == 0.9565
    assert result.status == "research_estimate_not_design_value"
    assert any("must not be generalised" in item for item in result.limitations)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"printing_interval_hours": 2.1, "air_temperature_c": 20, "relative_humidity_pct": 70, "wind_speed_m_s": 1},
        {"printing_interval_hours": 1, "air_temperature_c": 31, "relative_humidity_pct": 70, "wind_speed_m_s": 1},
        {"printing_interval_hours": 1, "air_temperature_c": 20, "relative_humidity_pct": 50, "wind_speed_m_s": 1},
        {"printing_interval_hours": 1, "air_temperature_c": 20, "relative_humidity_pct": 70, "wind_speed_m_s": 2.1},
    ],
)
def test_interlayer_research_model_rejects_inputs_outside_domain(kwargs):
    with pytest.raises(ValueError):
        estimate_interlayer_bond_from_2026_study(
            **kwargs,
            calibration_match_confirmed=True,
            calibration_reference="LAB-01",
        )
