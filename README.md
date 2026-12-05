# ASTER — Local 4D Construction Intelligence

ASTER is an engineering-first, local-first construction intelligence platform. Users bring an existing building design—such as a multi-sheet architectural drawing set, CAD drawing, IFC/BIM model or supported 3D model—into ASTER. ASTER interprets the available design and engineering evidence, identifies missing inputs, develops reviewable construction and engineering models, and turns the resulting plan into an inspectable 4D construction process.

ASTER is method-neutral: it must support conventional construction, 3D concrete printing and hybrid construction workflows. The shared project, geometry, site, engineering-evidence and schedule foundations are common; construction methods contribute their own validated process templates, materials, machines, crews and acceptance gates.

The distinctive goal is not only to show a finished 3D building. ASTER must let users inspect the building being constructed over time: excavation and filling levels, reinforcement placement, formwork, concrete operations, block laying, assembly, printing layers, material deliveries, human crews and machine actions—in the correct sequence and tied to quantities, dependencies and evidence. The user should be able to pause, replay, inspect and change simulation speed without losing the engineering traceability behind what is shown.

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
- **DXF floor-plan intake:** local ASCII DXF LINE and LWPOLYLINE import, layer preservation and unit conversion; explicit layer mapping can turn selected centreline layers into wall paths.
- **End-to-end local building workflow:** `aster-build` loads a local JSON job, imports DXF floor plans, builds the multi-storey project, selects one slab alternative per floor, generates printer-layer events and emits a dependency/resource-aware 4D schedule.
- **Slab-specific sequencing:** conventional cast-in-place, precast, steel/concrete hybrid and printed permanent-formwork slabs use distinct process templates. Direct-print research concepts remain behind a validation gate.
- **Foundation-specific sequencing:** shallow footings/rafts, deep piles, piled rafts and ground-improvement systems have different 4D process stages. An unselected foundation stays behind an explicit design gate.
- **Slab alternatives:** slab-system records and bar-quantity schedules.
- **Construction sequences:** explicit process outlines for printed-formwork or conventional slabs, printed/conventional stairs and selected wall systems.
- **Foundation scenarios:** checks supplied pressure against a supplied allowable value with matching gross/net basis, resolves founding depth against an entered soil stratum, and compares stated settlement values at selected horizons.
- **Foundation-specific 4D sequences:** shallow footings/rafts, deep piles, piled rafts and ground-improvement systems have distinct process stages; an unselected foundation remains behind a design gate.
- **Concrete mix qualification records:** admixture supplier and trial dosage ranges, qualified printer identity, rheology/open-time/interlayer data and tested weather envelopes.
- **Research-data registry:** metadata-only records of candidate 3DCP datasets and schema references. No third-party experimental data has been copied into this repository.

- **Real drawing acquisition lane:** five real, rights-screened HABS/HAER sheets (14.3 MB) have been downloaded to a provenance/audit artifact, including an architectural floor plan paired with the same project's structural framing/truss sheet. They remain unannotated and not training-ready; see [real drawing corpus and course expansion](docs/ASTER_REAL_DRAWING_CORPUS.md).
- **Expanded teaching path:** 21 ordered courses and 237 lessons across 202 master topics; per-topic quotas allocate 10,000 planned records (2,020,000 total target). A quota is not a generated-record count, and the teaching path remains provisional pending qualified review.


## Important current limitations

This is an engineering foundation, not a finished CAD/BIM application or a construction approval system.

- Mesh slicing is an early planar triangle-mesh kernel. Robust mesh repair, booleans, true offsetting, support generation, advanced path optimisation, collision checks and non-planar slicing remain unfinished. The optional scanline infill is geometric only, not a structural lattice design.
- Mesh-to-4D and building-to-4D plans are simulation-only. They do not produce executable G-code or robot commands. Print time uses idealised constant deposition speed and excludes travel, acceleration, pump response, setup and cleaning.
- DXF import currently supports ASCII LINE and LWPOLYLINE entities. It does not yet parse blocks, arcs, dimensions, hatches or automatically recognise doors, windows, columns, beams, stairs or wall thickness.
- IFC/Revit/BIM ingestion is not implemented.
- Foundation process templates are sequencing aids only; they do not replace pile installation design, load testing, ground-improvement acceptance, or geotechnical/structural calculations.
- A printed slab or wall is not assumed to be reinforced or load-bearing. Design alternatives remain conceptual until structural design inputs and qualified review exist.
- Foundation bearing capacity and settlement are not inferred from soil labels, regional maps or addresses. Missing site investigation data remains not assessable. Foundation process templates are sequence aids, not geotechnical calculations, pile design, load-test approval or ground-improvement acceptance.
- Mix qualification checks compare a job with recorded test envelopes; they do not invent admixture dosages or calculate a universal printable recipe.
- Local road, weather, geotechnical and printer data packs are not bundled. Users must import properly licensed, versioned local datasets or project test records.
- The local model weights, retrieval engine and fine-tuning pipeline are not implemented yet.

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

## Multi-storey structural inventory (new)

ASTER now has a scalable structural topology generator for reviewed regular-grid projects. The default configured ceiling is 80 storeys (configurable up to 120). It creates floor-by-floor column segments, beam spans and slab panels, supports column section changes by storey and computes a transparent preliminary Gk/Qk gravity-load ledger with a global balance check. It is not yet a coupled 3D analysis or a code-based member design engine; see [the multi-storey structural model scope](docs/ASTER_MULTISTOREY_STRUCTURAL_MODEL.md).

```bash
python -m pip install -e ".[reports]"
aster-build-multistorey-structure \
  --project examples/multi_storey_40_storey_structural_demo_project.json \
  --spec examples/multi_storey_40_storey_structural_demo_spec.json \
  --output build/tower-structure.json \
  --pdf build/tower-preliminary-calculations.pdf
```

The 40-storey example is a synthetic software fixture. Its dimensions and loads are illustrative, not engineering recommendations. The PDF is a preliminary gravity-ledger calculation book, not a design certificate.

## 4DBIM schedule exchange

ASTER can export its existing dependency-aware construction schedule to the JSON interchange format accepted by the open-source 4DBIM viewer. This is a first integration seam; it does not yet embed the 4DBIM graphical viewer or provide the final native desktop application.

```bash
aster-build --config examples/lagos_two_storey_workflow.json --output /tmp/aster-lagos-4d.json
aster-export-4dbim --workflow /tmp/aster-lagos-4d.json --project-start 2026-12-01 --output /tmp/aster-lagos-4dbim.json
```

The exporter preserves ASTER's exact event-hour offsets, resources, dependencies, evidence-relevant status and untimed events in ASTER metadata. 4DBIM's present Gantt importer projects tasks to calendar dates; it does not yet offer ASTER's desired high-resolution operation playback. An IFC GlobalId crosswalk must be supplied explicitly before element links are generated.

See [the 4DBIM integration and desktop audit](docs/4DBIM_DESKTOP_INTEGRATION.md) and [the pinned upstream source revision](docs/4DBIM_SOURCE_PIN.md).

## Quantity take-off and unpriced BOQ

A workflow may include a `quantity_takeoff` section. ASTER calculates stated concrete volumes and constituent quantities from an explicit volumetric mix, reinforcement mass from explicit bar layouts or detailed bar-group cut lengths, block quantities and joint mortar, excavation, placed fill, formwork contact area, and qualified 3D-print constituent materials. BOQ and aggregated material totals are exported without prices or rates.

```bash
aster-export-boq --workflow /path/to/aster-workflow.json --output /path/to/aster-boq.json
aster-export-boq --workflow /path/to/aster-workflow.json --output /path/to/aster-boq.csv
```

BOQ entries can include exact `activity_ids` to link them into the Gantt/activity inspector. The workflow emits `activity_material_links` connecting scheduled events to BOQ and material rows. These are project-total references; stage-specific consumption quantities require explicit allocations and are not invented.

See [the quantity take-off and standards notes](docs/QUANTITY_TAKEOFF_AND_STANDARDS.md) and the [synthetic take-off fixture](examples/material_takeoff_demo.json). The fixture is for software demonstration only and is not a real building design or purchasing list. Mix factors, cement density, bag mass, bar cut lengths and material qualification must be project inputs. A BOQ is not a structural design or concrete mix approval.

## Product and integration source of truth

- [ASTER product requirements](docs/ASTER_PRODUCT_REQUIREMENTS.md) — desktop-only scope, drawing-set ingestion, engineering, geotechnical, conventional/additive/hybrid construction and 4D simulation acceptance requirements.
- [4DBIM integration and desktop audit](docs/4DBIM_DESKTOP_INTEGRATION.md) — what the uploaded source provides, what must be adapted, offline caveats and desktop workspace structure.
- [Structural code-engine candidate audit](docs/CODE_ENGINE_CANDIDATE_AUDIT.md) — reviews EC2/EC7 code-library candidates, their licences, edition coverage and adoption gates.
- [Pinned 4DBIM upstream revision](docs/4DBIM_SOURCE_PIN.md) — exact public source repository and commit, so future sessions can recover it without another upload.

## Repository map

- src/aster_core/ — deterministic geometry, site, materials, construction and process-planning modules.
- data/printers/ — source-backed machine profile catalogue.
- data/research/ — metadata registry for candidate research datasets and licences.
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


## Engineering agent panel and local-model curriculum

ASTER now defines an evidence-gated, six-role engineering review panel and an 11-module / 22-lesson curriculum for a future local engineering operator model. The review panel enforces reviewer coverage, unique run identities, same-artifact hashes, evidence references, conflict detection and an unconditional human-approval boundary. The curriculum is a specification only; its training data has **not** been generated and no model has been fine-tuned.

Audit the curriculum with:

    aster-audit-curriculum

Evaluate reviewer packets against an unchanged project artifact with:

    aster-review-package --artifact project-package.json --packets review-packets.json --output review-report.json

The review command returns a hold unless all required discipline packets cover the same artifact revision and satisfy the evidence and finding rules. A ready result is only readiness for human review, never construction approval.

See [the agent panel and training design](docs/ENGINEERING_AGENT_PANEL_AND_TRAINING.md) for architecture, training gates and current limitations.


## Structural engineering teaching path (new)

ASTER's 154-topic structural master curriculum is now linked to an ordered teaching path with 13 courses and 160 lessons. It starts with architectural/structural drawing intelligence before design basis, actions and combinations, then proceeds through analysis, slab/beam/column design, high-rise systems, geotechnics, detailing, BIM/4D and assurance. Every master topic ID is linked to at least one lesson; the curriculum auditor checks this mapping.

Run `aster-teach --audit`, `aster-teach --next` or `aster-teach --lesson CL-05-bs-formulas`. The lesson selector honours prerequisites. Code-dependent lessons remain blocked for project design until their licensed code source and national parameters are verified. Lesson content and synthetic cases are pending qualified engineer review; training has not started.

## Structural engineering intelligence (active workstream)

ASTER's structural engineering curriculum, drawing-evidence graph contract, local-model evaluation policy and solver candidate audit are documented in [`docs/ASTER_STRUCTURAL_INTELLIGENCE_ARCHITECTURE.md`](docs/ASTER_STRUCTURAL_INTELLIGENCE_ARCHITECTURE.md). The machine-readable curriculum contains 148 topics across 13 domains and a **target**, not generated data, of 350,000 quality-controlled records. Audit it with `aster-audit-structural-intelligence`. ASTER targets Windows, Linux and macOS desktop only; mobile devices are excluded. 4D video/animation is parked while the structural intelligence core is developed.

## Architectural drawing geometry to multi-storey BIM (structural-first workstream)

ASTER now has a first executable semantic architectural BIM reconstruction core. It accepts an evidence-reviewed, millimetre-based architectural project model with explicit storeys, floor-plan geometry, wall thicknesses, hosted door/window openings, slabs, roof panels, elevations and optional structural grid axes. It creates semantic building elements and exports a binary glTF 2.0 (GLB) scene with stable element IDs and properties in node extras. Elevation observations can be checked against floor-plan-derived opening dimensions and storey levels. An unconfirmed one-floor upload remains in `storey_confirmation_required` so the application can ask whether the drawing shows the entire building or only one storey.

Example:

```bash
python -m pip install -e ".[dev]"
aster-model --input examples/architectural_two_storey_house.json --output-json build/house-model.json --output-glb build/house-model.glb
```

The two-storey example is a synthetic geometry demonstrator, not an uploaded or automatically recognised PDF. PDF/image perception and extraction of the canonical geometry from arbitrary drawings are separate implementation tasks. The generated model is an architectural BIM foundation, not a verified structural design: structural grid intersections are explicitly preliminary, and no column/beam sizing, reinforcement design, structural solver or code approval is implied. See docs/ASTER_ARCHITECTURAL_BIM_RECONSTRUCTION.md.

### Direct, layer-mapped DXF intake

A second entry point converts actual supported ASCII DXF floor-plan linework into the same BIM model. It supports explicit wall-centreline layers with thickness/height/facade metadata and closed room-boundary layers. Unmapped layers and unsupported entities are reported rather than guessed.

```bash
aster-dxf-model --config examples/dxf_architectural_import.json --output-json build/dxf-house.json --output-glb build/dxf-house.glb
```

This currently covers LINE/LWPOLYLINE data through ASTER's conservative offline DXF reader. It does not automatically recognise conventional door-swing blocks, arbitrary PDF drawings or every CAD entity.

### Multi-page architectural PDF intake

ASTER now has an offline PDF intake command that enumerates every page, extracts layout text, classifies drawing clues (floor plans, elevations, sections, roof plans, details and structural sheets), records floor/facade/sheet/revision candidates, inspects PDFium text/path/image objects and renders page previews. Pages with little extractable text or large raster image content are explicitly queued for visual review/OCR; unclassified pages are not discarded. A single detected floor plan triggers a storey-confirmation question.

Install the optional PDF dependency set:

```bash
python -m pip install -e ".[pdf]"
```

Run:

```bash
aster-pdf-intake --input drawings/architectural-package.pdf --output-dir build/drawing-intake --dpi 150
```

Outputs include a page-by-page `drawing-intake-manifest.json` and one PNG preview per successfully rendered page. This is not yet automatic PDF-to-BIM geometry recognition: arbitrary wall lines, doors/windows, room boundaries and dimensions must still be interpreted and validated in a later perception/vectorization stage. See `docs/ASTER_PDF_DRAWING_INTAKE.md` and `docs/ASTER_PDF_DEPENDENCY_LICENCE_AUDIT.md`.

PDF intake also writes a raw vector-geometry sidecar for pages where the selected PDFium build exposes its path-segment API. Line and cubic Bezier paths are transformed into page coordinates, with bounded curve flattening and path/segment/vertex caps. These sidecars are **not** interpreted as walls or dimensions; they remain unscaled PDF points until calibrated against a trusted dimension or drawing scale. See `data/schemas/aster_pdf_vector_sidecar_v1.schema.json`.

Once a vector sidecar is available, the next stages are separate and evidence-gated:

```bash
aster-calibrate-pdf-vectors --sidecar build/drawing-intake/pages/page-0001-vectors.json --calibration project/calibration-page-1.json --output build/page-1-calibrated.json
aster-pdf-wall-candidates --calibrated build/page-1-calibrated.json --output build/page-1-wall-candidates.json
```

The calibration requires a user/source-verified known dimension plus independent control points; unvalidated or inconsistent scales are blocked. Wall-boundary pairs are only candidates for human review, not confirmed architectural walls or structural members. They preserve source path IDs, estimated thickness and candidate centrelines.

### Evidence-gated PDF vector to wall candidates

After PDF intake, ASTER can extract raw vector path sidecars, calibrate one page using a verified dimension and independent control points, and detect possible parallel wall boundaries. The resulting wall candidates include estimated centre lines and separations, but are not accepted walls until reviewed.

```bash
aster-calibrate-pdf-vectors --sidecar build/drawing-intake/pages/page-0001-vectors.json --calibration project/calibration-page-1.json --output build/page-1-calibrated.json
aster-pdf-wall-candidates --calibrated build/page-1-calibrated.json --output build/page-1-wall-candidates.json
```

Calibration and wall detection schemas are in `data/schemas/aster_pdf_scale_calibration_v1.schema.json` and `data/schemas/aster_pdf_wall_candidates_v1.schema.json`. The geometry remains provisional until user/reviewer acceptance and semantic BIM reconciliation.


### Human-reviewed wall promotion into BIM

A detected vector wall boundary pair remains a candidate until a reviewer accepts it. The acceptance command requires a confirmed storey, wall ID, height, thickness, exterior/facade classification and reviewer confirmation. It creates a semantic architectural wall while keeping load-bearing status unknown.

\`\`\`bash
aster-accept-pdf-walls --project build/architectural-project.json --candidates build/page-1-wall-candidates.json --decisions project/wall-decisions.json --output build/architectural-project-reviewed.json
\`\`\`

Only accepted candidates are added; rejected and unreviewed candidates are preserved in the decision report. Door/window opening records are validated and then checked against the host wall by the BIM generator.



### Room/space boundary extraction and promotion

Closed, scale-calibrated vector loops can be screened for possible room outlines. ASTER calculates area/perimeter and keeps ambiguous loops as candidates until the user confirms the storey and room use. Accepted loops become semantic `IfcSpace` objects in the architectural BIM model.

```bash
aster-pdf-space-candidates --calibrated build/page-1-calibrated.json --output build/page-1-space-candidates.json
aster-accept-pdf-spaces --project build/architectural-project.json --candidates build/page-1-space-candidates.json --decisions project/space-decisions.json --output build/architectural-project-with-spaces.json
```

This is candidate geometry, not automatic room naming, occupancy classification or code-load selection.


## Deterministic 2D frame analysis (initial structural solver)

ASTER now includes an initial linear-elastic 2D plane-frame stiffness solver. It takes explicit nodes, support restraints, E/A/I member properties, nodal actions, local uniform member loads, load cases and user-supplied linear combinations. It outputs node displacements, support reactions, member local end axial/shear/moment actions, equilibrium residuals and member calculation traces.

```bash
python -m pip install -e ".[dev]"
aster-analyse-frame2d --input examples/frame2d_cantilever.json --output build/frame2d-results.json
```

The solver has closed-form regression fixtures for a cantilever, simply supported beam and axial bar. Its current boundary is linear-elastic, small-displacement Euler-Bernoulli 2D frame analysis. It does **not** implement Eurocode/BS design resistance checks, column/beam/slab reinforcement design, P-Delta, buckling, foundations or 3D frames. It is a numerical analysis foundation, not a construction-approval tool. Input schema: `data/schemas/aster_frame2d_model_v1.schema.json`. Details: `docs/ASTER_FRAME2D_ANALYSIS.md`.

## Deterministic structural analysis

ASTER includes an initial linear-elastic 2D plane-frame direct-stiffness solver. It assembles a unit-explicit model from nodes, restraints, member E/A/I properties, nodal actions and member-local constant distributed loads; solves displacements; recovers support reactions/member end forces; checks global equilibrium; and records the actual E/A/I/L stiffness substitutions.

Build a 2D analysis elevation from a confirmed architectural grid using explicit section properties and explicit loads:

```bash
aster-build-frame2d --project examples/frame2d_builder_architectural_project.json --scheme examples/frame2d_builder_scheme.json --output build/frame2d-from-grid.json
aster-analyse-frame2d --input build/frame2d-from-grid.json --output build/frame2d-from-grid-results.json
aster-report-frame2d --input build/frame2d-from-grid-results.json --output build/frame2d-calculation-book.md
```

The solver's current scope is small-displacement, linear-elastic Euler-Bernoulli 2D frame analysis. It does not perform BS/Eurocode member resistance checks, reinforcement design, P-Delta/buckling analysis, foundation design or full 3D building analysis. A successful solve is analysis-only, not construction approval. See `docs/ASTER_FRAME2D_ANALYSIS.md`.


### Architectural facade orientation

ASTER can resolve front/rear/left/right exterior wall orientation from a reviewed primary entrance and footprint, or a user-confirmed front vector. It applies the orientation across storeys and fails closed on missing entrance evidence, irregular-footprint ambiguity and conflicting facade labels. Run `aster-resolve-facades --project project.json --output facade-report.json`. This prepares reviewed geometry for the existing BIM builder and four-facade elevation generator; it does not claim raw-PDF door recognition.
