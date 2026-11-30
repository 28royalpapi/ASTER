# Offline site and street data

ASTER is designed to work without a cloud dependency. It does not ship a complete Lagos or Nigeria street dataset yet. A user or project team imports a local, licensed data pack before using offline street lookup.

## Street index format

The first ASTER street index format is JSON:

```json
{
  "dataset_id": "lagos-roads",
  "dataset_version": "YYYY-MM-DD-source-version",
  "source": "OpenStreetMap extract / other licensed source",
  "attribution": "Required source attribution",
  "records": [
    {
      "street_id": "source-feature-id",
      "name": "Exact road name from source",
      "state_or_region": "Lagos State",
      "local_government_area": "Eti-Osa",
      "locality": "Lekki",
      "latitude": 6.0000,
      "longitude": 3.0000
    }
  ]
}
```

Coordinates above are illustrative format examples, not a real ASTER street record.

The current `OfflineStreetIndex` performs exact normalised name matching. It does not silently fuzzy-match similarly named roads. Multiple matching records are returned so the user can disambiguate. The data source and version remain attached to each returned record.

## Weather data

Weather values must be imported as observations or forecasts with:
- valid timestamp and timezone;
- source/station/grid identifier;
- spatial resolution or station location;
- temperature, relative humidity, wind speed/gust and rainfall where available;
- forecast issue time and valid time when the record is a forecast.

A cached forecast is not live weather. ASTER must show its age and spatial resolution. For truly local live monitoring while offline, connect a site weather station and record its readings locally.

## Geotechnical data

Soil strata must be tied to a site investigation, sampling locations, depths, test methods and report. Soil names such as "clay", "sand" or "laterite" are not enough to establish bearing resistance or settlement. Record SPT/CPT, laboratory parameters, groundwater and the report reference where available.

## Licensing and provenance

Check the source licence and attribution rules before distributing any road, boundary, weather or soil dataset. For OpenStreetMap, follow the ODbL and attribution requirements: https://www.openstreetmap.org/copyright. Keep the original extract date, source and transformation script in the local dataset manifest.
