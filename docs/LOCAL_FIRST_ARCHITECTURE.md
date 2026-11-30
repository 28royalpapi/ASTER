# ASTER Local-First Site Intelligence

## Local execution boundary

The core workflow must operate on the user's machine without requiring an online model, hosted database or paid API. Project files, engineering calculations, printer profiles, imported road data, cached weather, geotechnical reports and 4D sequences are stored locally.

The initial embedded store is SQLite. It is not encrypted by ASTER in this milestone; users should store project databases on encrypted devices and maintain backups. The local store does not synchronise to a server.

## Street-aware project setup

The site identity is hierarchical:

`country → state → local government area → locality → street → site coordinates`

An exact street name alone may not identify a unique physical site. ASTER must return matching roads from a local, versioned road dataset and allow the user to confirm the correct segment/site. When coordinates are known, the project stores the geospatial source, dataset version and coordinate reference system.

The current offline index uses exact normalised names to avoid unsafe fuzzy matches. A future GIS subsystem should add spatial selection, road-segment topology, parcels, terrain and coordinate reference conversions using an offline GIS package.

## Weather and concrete exposure

The site context accepts time-stamped weather observations. It records spatial resolution and station/grid identity, so a broad Lagos forecast cannot masquerade as a measurement at a particular street.

The mix engine checks a job against the documented qualification envelope of a project-tested concrete mixture. It does not calculate a universal admixture dosage. It does not infer evaporation rate from a few weather fields and declare printability. Temperature, humidity, wind, substrate condition, material temperature, solar exposure and layer interval all affect moisture loss and interlayer behaviour; validated project models and test data are required.

Offline operation means:
- observations already cached in the project or imported local weather pack remain available;
- stale observations are flagged;
- no claim of current weather is made without a current source;
- an on-site sensor can provide local readings without an internet connection.

## Geotechnical and design scenarios

A project may be modelled before soil tests exist, but the UI must label foundations as conceptual and leave bearing/settlement results unverified. Users can compare explicitly entered soil scenarios and foundation options. An address, soil name or regional soil map must not be used as a substitute for site investigation.

For every foundation alternative, record:
- founding depth and foundation type;
- soil strata and groundwater conditions;
- applied load and pressure basis (gross or net);
- geotechnical source and test basis;
- settlement prediction, time horizon and allowable movement;
- assumptions and engineer review status.

The 15-, 50- and 70-year horizons are scenario inputs, not guarantees of foundation life. Long-term consolidation, creep, groundwater changes, erosion/scour, chemical exposure and durability need appropriate analysis.

## Slabs and reinforcement

ASTER should support multiple structural concepts: conventional cast-in-place reinforced slab, one-way/two-way slab, ribbed slab, printed permanent formwork with cast topping, post-tensioned hybrid slab and other validated systems.

For printed slab concepts, a typical workflow can include:
1. print ribs or stay-in-place formwork;
2. allow process-specific maturation/acceptance;
3. position engineered reinforcement or tendons;
4. cast topping/infill where required;
5. cure and verify strength;
6. remove temporary supports only after approved acceptance.

This is not the only possible system. Published research has demonstrated full-scale reinforced ribbed slabs using 3D-printed formwork, reinforcement and cast self-compacting concrete. ASTER must represent that workflow as one design option, not assume that all slabs are printed as a solid concrete layer.

Reinforcement quantity schedules are geometric quantities only. They do not prove bar diameter, spacing, anchorage, development length, shear, punching, deflection or crack-control adequacy.

## 4D construction events

Every physical or inspection stage becomes an event with:
- element ID and geometry reference;
- process phase and action;
- predecessor dependencies;
- start/duration/end where supported;
- machine and material references;
- inspection/acceptance evidence.

When a duration is unknown, the sequence can still be visualised, but absolute timestamps after that unknown duration must remain unset. The simulator must not invent curing or strength-gain times.

## Current implementation

- SQLite local project/dataset store.
- Exact-match offline street index loader.
- Time-stamped site weather and stratified soil models.
- Mix qualification envelope checks.
- Slab reinforcement quantity schedules.
- Foundation input-threshold comparisons.
- Hybrid slab and stair construction event sequences.

Not yet implemented: a full GIS viewer, OSM PBF/GeoPackage ingestion, forecast provider, building-code design modules, structural solver, settlement solver, CAD/BIM import, or 4D graphical viewer.
