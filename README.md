# ASTER — Local 4D Construction Intelligence

ASTER is an engineering-first, local-first platform for designing and preparing additive-construction projects. It aims to connect building geometry, site context, structural concepts, material qualification, printer capabilities and a time-based construction process.

The distinctive goal is not only to show a finished 3D building. ASTER must make the construction process inspectable over time: what is printed or assembled, in what order, by which machine, with which material, and under which verified constraints.

ASTER is not a chat window attached to a 3D viewer. Its model must operate the engineering application through code and validated tools. Calculations, geometry processing and checks live in versioned software; the model coordinates these tools, explains results and exposes evidence.

## Implemented foundations

- **Local project/site model:** country, state, LGA, locality, street and optional coordinates; time-stamped weather observations; layered geotechnical records and investigation provenance.
- **Offline street lookup:** import a local JSON road index or WGS84 GeoJSON FeatureCollection; exact matching preserves source and dataset version.
- **Local persistence:** embedded SQLite project and dataset store. It does not sync to a cloud service. Database encryption is not implemented.
- **Printer profiles:** separate records for COBOD BOD2, BOD3, BOD XL and ICON Titan; capabilities carry units, official source URLs and explicit unknown values.
- **Wall and multi-storey process planning:** a basic machine-neutral layer schedule with timestamps, including repeated wall geometry at upper-floor elevations.
- **Mesh slicing:** native pure-Python horizontal triangle-mesh sectioning; returns closed contours and open section paths.
- **Local mesh import:** OBJ and ASCII/binary STL with explicit unit conversion to millimetres.
- **Mesh-to-4D preview:** compiles mesh sections into timestamped perimeter-deposition events and checks known printer constraints.
- **PDF drawing-set intake:** optional PyMuPDF-based multi-page PDF indexing, searchable text extraction, cautious architectural/structural sheet classification, explicit floor-level labels and optional page-by-page PNG previews. Image-only pages are flagged for visual review.
- **Architectural CAD interpretation (first vector increment):** reads editable DXF sheets, recovers view titles/storey labels, extracts grid-axis candidates from repeated axis labels and coordinate positions, records room/space labels and layer-derived wall/door/glazing candidates, groups side-by-side views by geometry, and checks elevation markers across sheets. Every candidate retains source file/hash, layer and entity provenance; architectural geometry is not silently promoted to a structural column, beam, slab or support.
- **Shared drawing-object ontology:** defines 16 evidence-aware architectural/structural classes, source-evidence states and annotation requirements so an architectural wall is not confused with a structural wall, an architectural floor boundary with a designed slab, or an apparent support with an analysed restraint. See `data/curriculum/aster_drawing_object_ontology_v1.json`.
- **Structural CAD interpretation (first schedule-aware increment):** reads a separate six-sheet CC0 RC-house structural package, classifies column/beam/foundation/slab/reinforcement/detail sheets, identifies explicit C1/C2, B1/B2/TB1/RB and footing marks, and extracts CAD text schedules with per-cell source handles. Modelspace geometry and paper-space schedules are read separately; extracted text remains an unverified source annotation, not a new design.
- **DXF floor-plan intake:** local ASCII DXF LINE and LWPOLYLINE import, layer preservation and unit conversion; explicit layer mapping can turn selected centreline layers into wall paths.
- **Building-level column orchestration (bounded first increment):** a reviewed multi-storey structural model can carry individually identified column stacks and storey segments, calculate floor-panel and line-load totals from geometry/intensities, allocate those loads by explicit reviewed support-reaction shares, add cumulative column self-weight, apply project-supplied load combinations and invoke the selected bounded column solver separately for every segment/combination.
- **Linear 3D space-frame analysis (first increment):** assembles beam/column Euler–Bernoulli element stiffness, solves explicit load combinations and reports nodal displacements, support reactions and local member-end actions. Supports nodal loads, uniform member loads and explicit member self-weight.
- **Frame-to-column action mapping:** a reviewed axis/sign binding maps both local member ends into each column's design axes, retaining compression, shear envelopes and signed M1/M2 end moments; the building-level column orchestrator can use the already-combined frame axial action without applying load factors twice.
- **End-to-end local building workflow:** `aster-build` loads a local JSON job, imports DXF floor plans, builds the multi-storey project, selects one slab alternative per floor, generates printer-layer events and emits a dependency/resource-aware 4D schedule.
- **Slab-specific sequencing:** conventional cast-in-place, precast, steel/concrete hybrid and printed permanent-formwork slabs use distinct process templates. Direct-print research concepts remain behind a validation gate.
- **Foundation-specific sequencing:** shallow footings/rafts, deep piles, piled rafts and ground-improvement systems have different 4D process stages. An unselected foundation stays behind an explicit design gate.
- **Slab alternatives:** slab-system records and bar-quantity schedules.
- **Construction sequences:** explicit process outlines for printed-formwork or conventional slabs, printed/conventional stairs and selected wall systems.
- **Foundation scenarios:** checks supplied pressure against a supplied allowable value with matching gross/net basis, resolves founding depth against an entered soil stratum, and compares stated settlement values at selected horizons.
- **Foundation-specific 4D sequences:** shallow footings/rafts, deep piles, piled rafts and ground-improvement systems have distinct process stages; an unselected foundation remains behind a design gate.
- **Concrete mix qualification records:** admixture supplier and trial dosage ranges, qualified printer identity, rheology/open-time/interlayer data and tested weather envelopes.
- **Research-data registry:** metadata-only records of candidate 3DCP datasets and schema references. No third-party experimental data has been copied into this repository.

## Important current limitations

This is an engineering foundation, not a finished CAD/BIM application or a construction approval system.

- Mesh slicing is an early planar triangle-mesh kernel. Robust mesh repair, booleans, true offsetting, support generation, advanced path optimisation, collision checks and non-planar slicing remain unfinished. The optional scanline infill is geometric only, not a structural lattice design.
- Mesh-to-4D and building-to-4D plans are simulation-only. They do not produce executable G-code or robot commands. Print time uses idealised constant deposition speed and excludes travel, acceleration, pump response, setup and cleaning.
- DXF import currently supports ASCII LINE and LWPOLYLINE entities. It does not yet parse blocks, arcs, dimensions, hatches or automatically recognise doors, windows, columns, beams, stairs or wall thickness.
- PDF sheet classification is an initial text-cue indexer, not a trained vision model; scanned pages are not OCR'd, and geometry alignment between architectural and structural PDFs is not yet implemented.
- The new architectural DXF recogniser reads vector/text entities only and does not yet recognise image-only raster plans, infer structural roles from architectural wall/post graphics, create a design-ready column/beam/slab/support model, or generate native IFC. Structural element identities need structural drawing evidence or explicit engineer review. Elevation conflicts are reported, not auto-resolved. The structural schedule parser currently supports the explicit text-table layouts in the six-sheet teaching candidate; it is not a universal schedule/table reader, and extracted reinforcement remains unverified source text.
- DWG, IFC and Revit/BIM ingestion is not implemented.
- **Building-level structural analysis remains partial:** the new aggregator does not infer column identities from raw architectural drawings, solve slab/beam reactions or perform global frame stiffness analysis. Column positions, support-reaction shares, load combinations and per-column moments/shears must be supplied in a reviewed normalized model. The current column member solver is only BS 8110-1:1997, with biaxial, sway and column-shear design still blocked. Its BIM output is a parametric element record, not native IFC. The building-level column aggregator requires reviewed column identities/positions, explicit load-reaction shares and verified frame-analysis moments/shears; it does not yet infer columns from architectural drawings or calculate slab/beam reactions/global frame actions. The 3D space-frame solver is linear first-order beam/column elements only. It does not include slab/shell/wall/core/foundation elements, diaphragm constraints, member releases, semi-rigid joints, P-Delta, geometric nonlinearity, imperfections, cracked stiffness or material nonlinearity. Its member-end actions are local-axis values; the separate mapping utility requires explicit reviewed column axes and sign conventions before passing actions into member design.
- Foundation process templates are sequencing aids only; they do not replace pile installation design, load testing, ground-improvement acceptance, or geotechnical/structural calculations.
- A printed slab or wall is not assumed to be reinforced or load-bearing. Design alternatives remain conceptual until structural design inputs and qualified review exist.
- Foundation bearing capacity and settlement are not inferred from soil labels, regional maps or addresses. Missing site investigation data remains not assessable. Foundation process templates are sequence aids, not geotechnical calculations, pile design, load-test approval or ground-improvement acceptance.
- Mix qualification checks compare a job with recorded test envelopes; they do not invent admixture dosages or calculate a universal printable recipe.
- Local road, weather, geotechnical and printer data packs are not bundled. Users must import properly licensed, versioned local datasets or project test records.
- The local model weights, retrieval engine and fine-tuning pipeline are not implemented yet.

## Additional public-domain measured-drawing intake

A separate Library of Congress HABS acquisition lane is implemented at `scripts/drawings/ingest_loc_habs.py`, with workflow `.github/workflows/acquire-loc-habs.yml`. It discovers HABS measured drawing records through the LOC JSON API, retains archival TIFF masters with SHA-256 provenance, and writes a separate curriculum index at `data/curriculum/aster_habs_drawing_examples_v1.json`. HABS sheets are labelled as existing-building measured documentation, not assumed to be original construction design or approved structural drawings. Human review remains required.

## Real architectural and structural drawing corpus

The three drawing acquisition targets are tracked separately in [`data/drawings/corpus_targets_v1.json`](data/drawings/corpus_targets_v1.json):
- 10,000 unique real architectural drawing sheets.
- 10,000 unique real structural drawing sheets.
- 2,000 verified same-project architectural/structural drawing sets (a subset of the two sheet targets).

See [`docs/DRAWING_CORPUS_ACQUISITION.md`](docs/DRAWING_CORPUS_ACQUISITION.md) for the source audit, building/use-case quotas, strict pairing criteria and crash-resistant batch limits. Published dataset sizes and discovered catalogue items are not counted as acquired sheets. Raw licensed drawing files must remain in private storage unless redistribution is expressly permitted.


## External drawing sources and rights

FloorPlanCAD is tracked as an external research/benchmark source pending written commercial-training permission. See [docs/FLOORPLANCAD_SOURCE_AUDIT.md](docs/FLOORPLANCAD_SOURCE_AUDIT.md). It is not part of the accepted production training corpus and its 5,308-image Hugging Face mirror is not counted as 15,663 complete vector sheets.

## Quick start

Requires Python 3.11 or newer.

```bash
python -m pip install -e ".[dev]"
pytest
```

Basic wall-plan preview:

```bash
aster-plan --job examples/demo_wall.json
```

Local OBJ/STL mesh-to-4D preview (the mesh example is authored in millimetres):

```bash
aster-mesh-plan --mesh examples/massing_block.obj --profile cobod-bod2-standard --unit-scale-to-mm 1 --layer-height-mm 25 --bead-width-mm 100 --deposition-speed-mm-s 200
```


Map frame member actions into a reviewed building's column design axes:

```bash
aster-map-frame-actions --frame-result /tmp/aster-space-frame-result.json --bindings /path/to/column-axis-bindings.json --output /tmp/aster-frame-actions.json
```

Bindings must identify the column segment, frame element, global design axes, axial-compression sign and signed end-moment conventions. The mapper does not infer these values.

First-order 3D frame analysis (illustrative cantilever mechanics benchmark):

```bash
aster-space-frame --input examples/space_frame_cantilever_benchmark_illustrative.json --output /tmp/aster-space-frame-result.json
```

The fixture checks a 3,000 mm cantilever against hand-calculated tip deflection and support reactions. It is illustrative and not for design. See [the space-frame solver notes](docs/SPACE_FRAME_ANALYSIS_ENGINE.md) for assumptions, local-axis conventions, limitations and next validation steps.

Building-level column analysis from a reviewed structural model:

```bash
aster-building-analysis --input examples/building_analysis_six_columns_two_storeys_illustrative.json --output /tmp/aster-building-analysis.json
```

This illustrative fixture has six column stacks, twelve storey-specific column segments and four loaded slab panels. It demonstrates different column demands within one building and different reinforcement between storeys in the same stack. The fixture is explicitly marked **not for design**; its load factors, frame actions and material inputs are not an approved real-project design basis. Read [docs/BUILDING_LEVEL_STRUCTURAL_ANALYSIS.md](docs/BUILDING_LEVEL_STRUCTURAL_ANALYSIS.md) before preparing any project input.

Building-level column analysis from a reviewed structural model:

```bash
aster-building-analysis --input examples/building_analysis_six_columns_two_storeys_illustrative.json --output /tmp/aster-building-analysis.json
```

The fixture represents six column stacks, twelve storey-specific segments and four loaded floor panels. It demonstrates per-column load differences and changing reinforcement between storeys in one stack. It is an illustrative test fixture, **not for design**: the factors, loads, actions and materials are not an approved project basis. See [the building-level analysis notes](docs/BUILDING_LEVEL_STRUCTURAL_ANALYSIS.md) before supplying real project data.

Structural CAD interpretation — separate reinforced-concrete teaching candidate:

```bash
aster-inspect-architecture --manifest data/curriculum/aster_rc_house_structural_teaching_set_v1.json --output /tmp/aster-rc-structural-project.json
```

This separate six-sheet project includes a foundation plan, column layout and schedule, beam layout and schedule, first-floor slab reinforcement, roof-slab plan, and typical beam/column/slab/footing details. ASTER extracts explicit C1/C2 and B1/B2/TB1/RB member marks and table values, retaining each source entity and paper-space layout. It is a different generic RC house from the four-bedroom duplex architectural project; the two sets must not be treated as an architectural/structural matched pair. The sheets say they are examples, not for construction, and the accepted gold-training count remains zero.

Private structural training sources are separately indexed at `data/curriculum/aster_private_structural_training_sources_v1.json`. The referenced Hugging Face drawing repositories are private and licensed for internal training, but prohibit redistribution of the raw PNG/PDF files. Their binaries are not copied into this public repository and no model weights have been updated.

Architectural multi-sheet CAD interpretation (first project teaching set):

```bash
python -m pip install -e ".[cad]"
aster-inspect-architecture --manifest data/curriculum/aster_architectural_floorplan_teaching_set_v1.json --output /tmp/aster-architectural-project.json
```

The teaching set contains five original CC0 DXF sheets from one two-storey duplex project: ground-floor plan, first-floor plan, roof plan, elevations and section. ASTER groups them as one project, reads the A–F / 1–5 grid candidates, identifies floor views by their own labels, and compares elevation markers. The elevation and section disagree on ridge height; ASTER preserves that conflict for review. The fixture is an architectural example, explicitly not for construction, and has not been accepted as gold training data. See [architectural drawing intelligence](docs/ARCHITECTURAL_DRAWING_INTELLIGENCE.md).

PDF drawing-set intake (install the optional PDF extra first):

```bash
python -m pip install -e ".[drawings]"
aster-inspect-drawings --pdf path/to/drawing-set.pdf --render-dir /tmp/aster-pages --output /tmp/aster-drawing-index.json
```

The index preserves page numbers, source-file SHA-256, text cues, candidate discipline/sheet type, explicit floor labels, coverage gaps and visual-review flags. Page previews are derived from the original PDF. A single ground-floor label is not enough to confirm a bungalow: ASTER also requires roof-plan evidence for that candidate label. Scanned sheets remain unclassified until visually reviewed.

End-to-end local building workflow (two-storey Lagos demonstration):

```bash
aster-build --config examples/lagos_two_storey_workflow.json --output /tmp/aster-lagos-4d.json
```

The example imports two local DXF floor plans, maps the `A-WALL-CENTRE` layer explicitly, selects a printed-ribbed-formwork slab on the upper level, checks the COBOD BOD2 profile and creates a project-wide dependency schedule. The supplied construction durations are labelled illustrative assumptions. The sample intentionally has no geotechnical investigation, precise street coordinates or street-level weather data, so its result remains conceptual and must not be treated as a construction approval.

For another project, copy the JSON example, replace the local DXF paths, set site coordinates and imported local datasets, map the drawing layers, select one slab alternative per floor, choose the actual printer profile and provide project-specific process durations with evidence references.

DXF import and explicit layer mapping are currently available through the Python API:

```python
from aster_core.dxf_io import import_dxf
from aster_core.dxf_mapping import DxfLayerRule, map_dxf_layers

drawing = import_dxf("floor-plan.dxf")
mapped = map_dxf_layers(drawing, (
    DxfLayerRule("A-WALL-CENTRE", "wall_centerline", wall_height_mm=3000),
    DxfLayerRule("A-DOOR", "reference"),
))
print(len(mapped.wall_paths), mapped.unmapped_layers)
```

## Repository map

- src/aster_core/ — deterministic geometry, site, materials, construction and process-planning modules.
- src/aster_core/construction_stages.py — evidence-gated stage readiness evaluator; it never issues professional or regulatory release.
- src/aster_core/construction_stage_cli.py — `aster-stage-check` command for evaluating stage evidence and predecessor completion.
- src/aster_core/column_design.py — first bounded BS 8110-1:1997 rectangular reinforced-concrete column analysis/design engine.
- src/aster_core/column_design_cli.py — `aster-column-design` calculation-report command.
- tests/test_column_design.py and tests/test_column_design_cli.py — column-engine formula, detailing, rejection and CLI regression tests.
- examples/column_c1_bs8110_eq39_225x225.json — short braced 225 × 225 mm axial column worked input.
- examples/column_c2_bs8110_uniaxial_moment_300x300.json — separate uniaxial moment-controlled column input.
- data/curriculum/aster_rc_column_analysis_course_v1.json — 15-lesson column analysis/design course; 5,000-example target, two input fixtures, no generated training examples.
- data/standards/aster_rc_column_bs8110_profile_v1.json — bounded concrete design clauses and separate reinforcement-product/structural-steel routes.
- docs/COLUMN_ANALYSIS_AND_DESIGN_ENGINE.md — calculation methodology, worked example, code conditions and solver limitations.
- data/printers/ — source-backed machine profile catalogue.
- data/research/ — metadata registry for candidate research datasets and licences.
- data/drawings/ — source registry for real-world architectural and structural drawing candidates, including reuse-rights gates.
- data/curriculum/aster_drawing_intelligence_curriculum_v1.json — additional drawing, diagnosis and engineering course paths.
- data/curriculum/aster_rc_beam_course_v1.json — authored 12-lesson reinforced-concrete beam course with a 10,000-example generation target (not yet generated or trained).
- data/curriculum/aster_superstructure_learning_path_v1.json — canonical frame-versus-masonry classifier, column → beam → slab learning sequence, and distinct construction-stage templates.
- data/curriculum/aster_superstructure_construction_curriculum_v1.json — 11 multi-storey and 8 bungalow work packages, each with a 5,000-example target (95,000 total target; none generated yet).
- data/curriculum/aster_superstructure_construction_seed_cases_v1.json — 38 authored qualitative scenarios with reference explanations and validation checks (pending qualified review; not yet accepted training data).
- data/standards/aster_construction_execution_registry_v1.json — Nigerian/Lagos controls, reinforcement/block products, concrete execution, falsework, stairs and roof standard edition records.
- docs/SUPERSTRUCTURE_CONSTRUCTION_METHODS_AND_STANDARDS.md — researched construction sequence, engineering reasons, hold points, dimensions and standards boundaries.
- data/standards/aster_design_code_registry_v1.json — 34 candidate code labels transcribed from Prota plus 2 masonry design routes, all catalogue-only pending edition, jurisdiction and implementation verification.
- docs/SUPERSTRUCTURE_SEQUENCE_AND_RC_BEAMS.md — structural-frame versus masonry sequence, code gates and follow-on course order.
- docs/DRAWING_INTELLIGENCE_AND_CORPUS_PLAN.md — acquisition targets, Firecrawl workflow and drawing quality gates.
- data/sites/ — offline road/weather/geotechnical data-pack guidance.
- data/mixes/ — concrete-mix evidence and qualification guidance.
- examples/ — sample wall, local site, mesh and two-storey DXF-to-4D jobs.
- docs/ — system architecture, engineering evidence policy, research-data policy and open-source audit.
- tests/ — regression tests for the current software contracts.

## Safety and evidence

A successful geometry preview does not prove concrete printability, interlayer bond strength, structural adequacy, durability, code compliance or safe construction. Machine limits are tied to identified product/configuration records. Unknown limits stay unknown. A site without a geotechnical investigation can be modelled conceptually, but foundation checks must remain not assessable.

See:
- docs/LOCAL_FIRST_ARCHITECTURE.md
- docs/ENGINEERING_INTELLIGENCE.md
- docs/ENGINEERING_EVIDENCE_POLICY.md
- docs/RESEARCH_DATA_AND_MODEL_KNOWLEDGE.md
- docs/OPEN_SOURCE_AUDIT.md
