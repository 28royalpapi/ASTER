from datetime import datetime, timezone

from aster_core.site import SiteIdentity, SiteContext, select_weather_forecast


def _site():
    return SiteIdentity(
        country="Nigeria", state_or_region="Lagos State",
        local_government_area="Eti-Osa", locality="Lekki",
        street="Test Street", latitude=6.45, longitude=3.52,
        geospatial_source="local-road-index", geospatial_dataset_version="roads-2026-11"
    )


def _forecast(issued_at="2026-11-30T06:00:00Z", valid_from="2026-12-01T06:00:00Z", valid_until="2026-12-01T07:00:00Z"):
    from aster_core.site import WeatherForecast
    return WeatherForecast.from_dict({
        "issued_at": issued_at, "valid_from": valid_from, "valid_until": valid_until,
        "source": "locally-cached-model-forecast", "dataset_version": "2026-11-30-run-1",
        "temperature_c": 31, "relative_humidity_pct": 60,
        "wind_speed_m_s": 2, "wind_gust_m_s": 3,
        "rainfall_mm_h": 0, "solar_radiation_w_m2": 700,
        "station_or_grid_id": "grid-1", "spatial_resolution_m": 1000,
        "latitude": 6.45, "longitude": 3.52
    })


def test_forecast_selection_matches_valid_time_and_local_site():
    forecast = _forecast()
    result = select_weather_forecast(
        _site(), (forecast,),
        target_time=datetime(2026, 12, 1, 6, 30, tzinfo=timezone.utc)
    )
    assert result.status == "matched"
    assert result.forecast is forecast
    assert result.site_distance_m == 0
    assert result.forecast.temperature_c == 31


def test_forecast_selection_rejects_wrong_valid_time():
    result = select_weather_forecast(
        _site(), (_forecast(),),
        target_time=datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
    )
    assert result.status == "not_assessable"
    assert result.forecast is None


def test_forecast_selection_flags_stale_forecast_issue_time():
    forecast = _forecast(issued_at="2026-11-27T06:00:00Z")
    result = select_weather_forecast(
        _site(), (forecast,),
        target_time=datetime(2026, 12, 1, 6, 30, tzinfo=timezone.utc),
        max_issue_age_hours=72
    )
    assert result.status == "review_required"
    assert any("exceeds" in issue for issue in result.issues)


def test_forecast_selection_requires_site_and_grid_coordinates():
    site = SiteIdentity(
        country="Nigeria", state_or_region="Lagos State",
        local_government_area=None, locality=None, street="Unknown Street",
        latitude=None, longitude=None, geospatial_source=None,
        geospatial_dataset_version=None
    )
    result = select_weather_forecast(
        site, (_forecast(),),
        target_time=datetime(2026, 12, 1, 6, 30, tzinfo=timezone.utc)
    )
    assert result.status == "not_assessable"
    assert "coordinates" in result.issues[0]


def test_site_assessment_handles_forecast_only_project_without_observations():
    from aster_core.site import assess_site_context
    raw = {
        "site": {
            "country": "Nigeria", "state_or_region": "Lagos State",
            "local_government_area": "Eti-Osa", "locality": "Lekki",
            "street": "Test Street", "latitude": 6.45, "longitude": 3.52,
            "geospatial_source": "local", "geospatial_dataset_version": "1"
        },
        "weather_observations": [],
        "weather_forecasts": [{
            "issued_at": "2026-11-30T06:00:00Z",
            "valid_from": "2026-12-01T06:00:00Z",
            "valid_until": "2026-12-01T07:00:00Z",
            "source": "cached test forecast",
            "temperature_c": 31, "relative_humidity_pct": 60,
            "wind_speed_m_s": 2, "wind_gust_m_s": 3,
            "rainfall_mm_h": 0, "solar_radiation_w_m2": 700,
            "station_or_grid_id": "grid-1", "spatial_resolution_m": 1000,
            "latitude": 6.45, "longitude": 3.52
        }],
        "geotechnical": {"investigation_status": "not_provided", "layers": []}
    }
    context = SiteContext.from_dict(raw)
    issues = assess_site_context(
        context, as_of=datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    )
    codes = {item.code for item in issues}
    assert "weather_forecast_not_selected" in codes
    assert "weather_observation_stale" not in codes
    assert "geotechnical_data_missing" in codes
