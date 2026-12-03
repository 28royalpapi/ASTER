# ASTER Master Conventional-Building Curriculum

**Status:** curriculum specification and example blueprints only. No training examples have been generated or independently labelled; no model has been fine-tuned. The curriculum audit validates completeness and internal structure, not engineering capability.

## Product learning contract

ASTER is a desktop engineering workspace, not a chat application with a CAD viewer attached. Its main surface is the project/drawing/model workspace. A contextual assistant panel is available throughout the project and stays bound to the active project, file, drawing page, revision, floor, member, design basis and calculation run. Uploading a package starts a project workflow; the assistant asks concise questions as missing decisions become relevant.

The local model has two required capabilities:

1. **Engineering intelligence:** understand building documents, structural behaviour, code logic, design assumptions, materials, construction methods, quantities, resource planning and limitations.
2. **Operational intelligence:** invoke and interpret ASTER's actual document, geometry, structural, BIM, reinforcement, quantity, scheduling, review and simulation tools.

The model may explain, plan, select tools and request information. Safety-critical numerical results must come from versioned deterministic engineering tools and independent reference checks. Model-generated text is never itself proof of design correctness. ASTER cannot self-certify or approve construction.

## Phase-one scope

Phase one concentrates on conventional building construction, especially the superstructure from ground floor through upper floors and roof. It includes drawing-package reading, design-basis capture, structural analysis/design within implemented scope, structural BIM, reinforcement detail, blockwork, concrete specification, roof structure/drainage, unpriced BOQ, workforce planning, calendars/Gantt and operation-level 4D (long-term product scope; implementation currently parked).

Geotechnical investigation and foundation engineering are core dependencies of the structural design workflow, not a later optional phase. ASTER must build an evidence-based ground model and compare feasible foundation solutions before a complete building design can be defended. 3D concrete printing and additive/hybrid construction are explicitly deferred research tracks, not active phase-one training priorities.

## Learning-school structure

The machine-readable file `data/curriculum/aster_master_conventional_building_curriculum.json` defines five learning schools, 29 modules, 58 lessons and 145 structured worked-example blueprints.

### 1. Document and building intelligence

- Multi-page PDF, Word and image ingestion.
- Drawing sheet and view classification.
- Architectural plan interpretation.
- Elevations, sections, storeys and roof geometry.
- Cross-sheet coordination and revision control.
- Project intake and contextual assistant dialogue.

ASTER must process every supplied page or explicitly report a page-level failure. It must preserve page/entity evidence, dimensions, revisions and source identity. It must correlate views as different representations of one building. Architectural drawings do not automatically establish columns, beams or reinforcement; uncertain structural features must remain proposals or unknowns pending confirmation.

### 2. Engineering, structural analysis and code intelligence

- Code family, jurisdiction, edition and National Annex selection.
- Design basis, building use, actions and combinations.
- Structural mechanics and boundary conditions.
- Structural analysis, load paths and global stability.
- Reinforced-concrete slab, beam and column design.
- Stairs, lintels, masonry and roof structural systems.
- Durability, fire, serviceability and design working life.
- Existing structural drawing assessment and lifespan evidence.

The code selection is a required design-basis dialogue. ASTER must distinguish legacy BS standards from BS EN Eurocode adoptions, select an edition and applicable National Annex for the project jurisdiction, and refuse code-dependent calculations when the applicable source/basis is unavailable. A Nigerian project must not inherit the UK National Annex merely because the user selected BS EN.

The knowledge map is a curriculum target, not a claim that every listed design engine or code part is already implemented. The standards library must be versioned, clause-mapped, amendment-aware and based on lawful/licensed source material. Exact design parameters and clauses must not be guessed or stored only in model weights.

### 3. Structural BIM, detailing, materials and quantities

- Structural BIM generation from approved design decisions.
- Reinforcement detailing, bar marks and schedules.
- Concrete materials, specification and mix qualification.
- Block dimensions, blockwork model and quantities.
- Roof systems, coverings, gutters and rainwater drainage.
- Model-based quantity take-off and unpriced BOQ.

A block is not fully specified by “225 × 225 mm” unless all required dimensions are known. ASTER needs length, height, thickness and units, plus product/type, bond, mortar joint, openings and waste/cut assumptions as applicable. It should show block placement in the model and reconcile the per-wall, per-floor and total quantities.

The concrete workflow separates the required strength/durability specification, the approved mix design or supplier mix record, and the ratio/conversion inputs used for quantity take-off. A quantity-only ratio edit must not silently change the structural concrete specification. An unqualified mix must not be called compliant structural concrete.

### 4. Conventional construction methodology and project planning

- Construction methodology and operation sequence.
- Workforce, crew productivity and resource capacity.
- Calendars, dependencies, critical path and working days.
- Material, equipment, delivery and site logistics.
- Construction quality, safety and inspection.

Workforce changes recalculate resource capacity, task durations, conflicts, critical path and completion dates. They do not silently change structural calculations, reinforcement or geometric BOQ quantities. ASTER must use measured or explicitly assumed productivity with units and conditions, plus workface, skill, equipment, shift, quality and safety limits. More workers do not automatically reduce duration linearly.

The programme must use the actual project start date, shift calendar, working hours, weekends, public holidays and shutdowns. Dependencies, hold points, lead times, plant and crew availability determine the working-day forecast.

### 5. 4D construction intelligence

- BIM element, BOQ and schedule mapping.
- Operation-level construction states and sequencing.
- Workers, tools, equipment and safe site choreography.
- 4D validation, progress tracking and local export.

Visible model changes must be tied to real activities and states such as prepared, inspected, executed, cured and accepted. Workers and plant must have task assignments, time windows and safety checks. Planned, measured actual and forecast progress must be distinguishable.

## Two project workflows ASTER must learn

### Architectural drawing package to new structural design

1. Upload and index every architectural document and drawing page.
2. Classify plans, sections, elevations, schedules, roof plans and details.
3. Build a source-linked architectural evidence model and store floor/level/grid relationships.
4. Ask for unresolved design-basis inputs: jurisdiction, code family, edition, National Annex, project use, location, loads, materials, exposure and design working life.
5. Present feasible structural-system alternatives; do not silently infer columns or beams from architectural walls.
6. Obtain the user's design choices and qualified engineering decisions.
7. Analyse the structural model with explicit support conditions and boundary conditions.
8. Design only member types/checks supported by validated, versioned calculation engines.
9. Independently verify results and record unresolved assumptions.
10. Generate structural BIM, floor-specific structural drawings, sections, reinforcement details and schedules.
11. Derive traceable quantities and an unpriced BOQ.
12. Build the method-linked resource programme and map activities to model elements.
13. Validate and play the operation-level 4D model.

No structural drawing is marked design-verified until design basis, required inputs, calculations, independent checks and human review gates are satisfied.

### Uploaded structural drawing package to assessment

1. Process every structural page and build a sheet/evidence register.
2. Extract grids, levels, member sizes, reinforcement annotations, schedules, sections and material notes.
3. Reconstruct the intended structural system and identify missing design information.
4. Ask for the original code/edition, design basis, calculations, loading/use changes and as-built records.
5. Re-run only supported checks for which geometry, actions, material information and calculation engines are available.
6. Identify what site inspection, testing or monitoring is needed.
7. Produce an evidence-linked assessment report and keep the contextual conversation attached to the project revision.

ASTER must distinguish **design working life** from actual service life. Design working life is a design-basis period under stated assumptions, not a guarantee of actual survival. Actual service life depends on materials, workmanship, exposure, loading, maintenance, alterations and deterioration. Remaining service life cannot be established from drawings alone; the report must request condition evidence and provide an investigation plan where information is insufficient.

## User-editable assumptions and impact analysis

Every user-editable value stores its source, unit, author, value, revision and approval state. An edit triggers a dependency analysis and a before/after impact report.

- **Crew size/productivity:** recalculate output capacity, duration, resource conflicts, critical path, completion date and 4D actor allocation. Do not silently alter design checks or geometric quantities.
- **Concrete mix:** recalculate constituent quantities for an approved quantity basis. Changes to required strength/durability or an approved mix design require engineering and QA review and may affect workability, curing assumptions, acceptance gates and schedule.
- **Block type/dimensions/bond/joint:** rebuild wall module placement and per-wall/per-floor quantities; recalculate mortar and relevant activity quantities.
- **Roof choice:** update roof geometry, member design inputs, covering, drainage, gutter/downpipe quantities, schedule and 4D. A user-selected roof form is not proof of structural adequacy or drainage capacity.

A changed input invalidates dependent stale checks, drawings, quantities, schedules and review packets. ASTER must expose what changed and why.

## Example and training-record policy

Each module includes at least four worked-example families. The master file expands these into structured example blueprints containing a scenario, required inputs, expected evidence, expected outputs, failure traps and a review method. These blueprints are not yet generated training records.

A real training record must additionally contain:

- The lawful source files and precise page/entity references.
- Project and revision identity, with leakage-safe project split membership.
- Human-verified labels or independently computed numerical references.
- Exact tool/schema/engine version and actual tool-execution trace.
- Units, assumptions, tolerances and a pass/fail/not-assessable result.
- Negative and refusal cases, including intentionally conflicting or incomplete evidence.
- Reviewer identity and sign-off for high-consequence reference answers.

The dataset must be split by whole building/project and revision lineage, not random rows or pages. Near-duplicate drawings and derived outputs must not leak between training and evaluation. Synthetic examples must be labelled as synthetic and never presented as site measurements.

## Training and release gates

The curriculum's 98% lesson thresholds are specification targets, not observed model performance. Critical engineering errors have zero tolerance in acceptance tests. A curriculum audit pass means only that the specification is internally complete; it does not mean training data exist or that the model is competent.

Before fine-tuning, ASTER still needs implemented native tools, lawful standards sources, annotated drawing corpora, independently checked calculations, representative complete projects, adversarial cases and qualified reviewers. Model selection and fine-tuning begin only after those prerequisites are measurable.

Run:

```bash
aster-audit-curriculum
```

The JSON report includes school, module, lesson, example-family, example-blueprint and practical-task counts. The audit checks required scopes, safety contracts, example structure and prerequisite graph. It does not certify training readiness or construction fitness.


## Standards-family learning map

The machine-readable catalogue maps the following subject families to learning topics:

- **Eurocode 0 (BS EN 1990):** basis, reliability, limit states, design situations, combinations and partial factors.
- **Eurocode 1 (BS EN 1991):** permanent/imposed, wind, snow where applicable, thermal, accidental, execution and fire actions.
- **Eurocode 2 (BS EN 1992):** concrete material rules, durability, analysis, bending, axial resistance, shear, punching, serviceability, detailing and fire.
- **Eurocode 3 (BS EN 1993):** steel member resistance, section classification, buckling, connections, serviceability and fire.
- **Eurocode 4 (BS EN 1994):** composite beams/slabs, shear connection and construction stages.
- **Eurocode 5 (BS EN 1995):** timber material classes, member design, stability, connections and moisture/durability.
- **Eurocode 6 (BS EN 1996):** masonry units/mortar, compression, shear, slenderness, stability, lintels and execution.
- **Eurocode 7 (BS EN 1997):** ground models, bearing, settlement, retaining structures, groundwater and excavations; detailed design belongs to the later substructure phase.
- **Eurocode 8 (BS EN 1998):** seismic hazard, regularity, lateral systems, ductility and seismic detailing where applicable.
- **Eurocode 9 (BS EN 1999):** aluminium member resistance, stability, connections and serviceability.
- **Legacy BS families:** BS 8110 (concrete), BS 5950 (steel), BS 5628 (masonry) and BS 5268 (timber) are mapped for historical drawing interpretation and legacy assessments. They are not silently selected as the default for new design.
- **Supporting material/execution references:** BS EN 206, BS 8500, BS EN 13670, BS EN 10080 and BS EN 1090.

This is a topic map, not a version/status determination. Before applying any provision, ASTER must verify the exact part, edition, amendments, jurisdictional adoption, applicable National Annex/NDPs, project contract requirements and lawful source access. Inclusion in the curriculum does not mean a corresponding calculation engine is implemented.


## Answer-bearing example bank (supplements the blueprints)

The 145 module blueprints specify example families; they must not be confused with worked training records. The separate `data/training/aster_foundational_worked_examples_v1.json` bank now contains 51 synthetic answer-bearing cases: 17 source-gated code-learning cases, 19 transparent numeric examples, 6 drawing/document cases, 8 planning/4D cases and 2 existing-structure/service-life cases. Every case carries inputs, worked reasoning, expected output, independent checks, negative variants and limitations.

Run `aster-audit-examples` to validate the case-bank structure. A passing audit does not make these cases fine-tuning-ready: numeric oracles require independent validation, code records require lawful edition-specific sources and exact National Annex/parameter references, drawing cases require annotated source assets, and high-consequence labels require qualified review. The bank remains synthetic and pending review. Do not report its 51 cases as generated or approved training records.
