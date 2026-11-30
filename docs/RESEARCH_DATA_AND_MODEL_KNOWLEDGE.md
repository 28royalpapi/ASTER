# Research Data and the ASTER Engineering Model

## The model is an engineering operator, not a chat assistant

ASTER's model must be able to work with the actual application:

- inspect project files, typed data structures and geometry;
- read and write code in the ASTER workspace;
- call deterministic CAD, slicing, material and geotechnical tools through strict contracts;
- construct a plan, execute operations, validate outputs and repair failures;
- cite the source, engine version, assumptions and test evidence behind its decisions;
- say "unknown" and stop when the evidence is missing.

The model is not allowed to turn a text prediction into a structural calculation. Engineering computations remain in versioned code or verified solvers; the model coordinates those tools and explains the results.

## Code and technical knowledge

The eventual local engineering model should be supported by a versioned knowledge corpus containing:

1. ASTER source code, public APIs, type definitions, schemas and tests.
2. Upstream open-source code and docs, respecting the source repository's licence.
3. CAD/BIM geometry and exchange-format documentation.
4. Slicing, deposition, robot kinematics and machine manuals for exact printer variants.
5. Concrete mix and admixture technical data sheets, batch records and laboratory trials.
6. Rheology, open-time, extrusion, buildability, interlayer-bond and early-age material test data.
7. Geotechnical investigation reports, soil profiles, groundwater and settlement analyses.
8. Structural design examples with loads, assumptions, calculation traces and independent checks.
9. Time-stamped simulation traces paired with expected results and failure labels.

Code understanding should be evaluated by reproducible tasks: add a supported geometry operation, change a printer profile, repair a failing test, import a drawing, produce a layer sequence and satisfy the stated validation gates. A fluent explanation is not an evaluation pass.

## Training and retrieval provenance

Each ingested record must store:
- original source URL or DOI;
- author/organisation and publication/version date where known;
- exact file name, checksum and dataset version;
- licence and whether commercial use, redistribution and training are allowed;
- test method, units, test conditions, equipment, specimen geometry and orientation;
- target printer/pump/nozzle/material configuration;
- site and environmental conditions where relevant;
- measured, derived, estimated and missing fields separately;
- transformation script, ASTER schema version and validation report.

Do not merge values from different test methods or specimen orientations into a single unlabeled target. Do not fill missing values with zero. Synthetic examples must be labelled synthetic and should not be treated as physical measurements.

## Candidate data sources

See the research registry at ../data/research/3dcp_data_registry.json. It records public 3DCP datasets and repositories as candidates, not as material already ingested.

The 3DCP.data project publishes a data-record framework and experimental records concerning material flow, tracer residence time, inline sensing, early-age material response and fresh-state yield stress. The individual Zenodo data licences still need verification before the data is copied or used for model training.

Open3DCP provides a useful draft data schema for mix constituents, commercial premix identity, admixture basis, aggregate conditioning, fresh-state rheology, hardened properties, durability, process parameters and interlayer-bond measurements. Its repository describes v1.8.0 as a draft under review. ASTER may create a versioned crosswalk, but must not present this draft as a certified standard or as a source of validated mix recommendations.

## Local-only runtime

The first product runtime is local:
- local project files and SQLite records;
- local road/geospatial/weather datasets imported by the user;
- local engineering and mesh-processing code;
- local model weights and local retrieval index when a model is introduced;
- no required cloud model inference or paid API call.

A local dataset can be stale. A local forecast can be expired. ASTER must show the source, validity time and spatial resolution instead of calling cached data current.

## Engineering and construction safety

A conceptual design can still be rendered when investigation data is missing. In that state, ASTER should label the relevant engineering outputs as conceptual or not assessable. It must not turn missing site tests into a foundation capacity, missing concrete trials into an admixture dosage, or an unreviewed reinforcement sketch into a structural design.
