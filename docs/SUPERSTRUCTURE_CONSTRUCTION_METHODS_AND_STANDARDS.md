# ASTER superstructure construction methods, stage controls and standards

**As-of date:** 7 December 2026  
**Curriculum:** `data/curriculum/aster_superstructure_construction_curriculum_v1.json`  
**Standards registry:** `data/standards/aster_construction_execution_registry_v1.json`  
**Scope:** multi-storey reinforced-concrete frame and bungalow masonry/hybrid construction.

## 1. Construction sequence is part of the engineering model

ASTER must understand what is being built, why each operation occurs, what carries the load at that stage, what temporary support is required, what inspection evidence is needed and what permits the next operation.

It must not simply animate a worker placing bars or blocks. The stage should be tied to:
- the approved drawing and revision;
- the design member and structural system;
- its material/product specification;
- the applicable design, execution and temporary-works standards;
- inspection, test and release records;
- the actual construction method selected by the responsible project team.

The curriculum separates multi-storey RC-frame construction from bungalow masonry/hybrid construction. They are not interchangeable templates.

## 2. Nigerian and Lagos regulatory controls

The National Building Code of Nigeria is a 2006 first-edition publication. Its preface asks state governments to integrate provisions into their local laws; it is therefore not safe for ASTER to assume that a menu entry or national publication alone establishes the governing requirements for every project. The Code itself divides requirements between administration, technical design, construction-stage materials/components and building construction, enforcement, and referenced standards.

For a Lagos project, the Lagos State Building Control Agency identifies the Lagos State Urban and Regional Planning and Development Law, LASBCA Regulations and National Building Codes as the governing framework. The LASBCA Regulations 2019 add direct construction-stage controls:
- notice before construction (the Regulation specifies seven days);
- approved permit drawings, specifications and project documents;
- stage certification at completion of construction stages;
- site logbook, photographs/sketches and inspection findings;
- professional supervision and stage responsibility;
- material testing, including concrete cubes and reinforcement where required;
- work-stage release forms that include setting-out, formwork and steelwork;
- new methods outside accepted codes of practice require specific agency approval.

ASTER should therefore model a **hold point** as an actual workflow state. A stage is not released merely because its planned duration has elapsed or the 4D animation has finished.

Official source records are linked in the standards registry. The project must still resolve the actual approving authority and current application of the law before design or construction release.

## 3. Multi-storey RC-frame sequence

The new curriculum contains eleven work packages. The order below is a learning/dependency map, not a mandatory universal programme. The approved project method statement may coordinate some operations in parallel.

### 3.1 Column starter bars and kickers

The stage begins only after the foundation, raft, pedestal or ground-beam details have been approved.

**Starter bars/dowels** are reinforcement projecting from a previous concrete pour or installed into the foundation so the next column lift can develop the designed force transfer and reinforcement continuity. The required anchorage/development, lap or coupler, bar grade, bar arrangement, projection, cover and confinement are calculated from the selected code and actual geometry.

A **kicker** is a short concrete upstand sometimes used to locate column formwork and help control grout leakage at the base. A kicker is not a starter bar, does not create reinforcement anchorage and is not universally required. Its location, size, interface and pour arrangement belong to the approved detail and construction method.

ASTER must keep these concepts separate. No universal starter projection, lap length or kicker height is to be hard-coded.

### 3.2 Ground-floor columns

The work package covers the reinforcement cage and links, cover/spacers, column orientation, timber/steel/proprietary formwork, ties, bracing, concrete placement, vibration, curing and release.

Formwork is a temporary structure. Its stability, tie arrangement, fresh-concrete pressure, bracing, bearing and dimensional control have to be checked. The column is not ready for the next operation just because its formwork has been removed. The release condition depends on the specified concrete strength, design, construction loading and temporary-works arrangement.

### 3.3 First-floor falsework, decking and beam/slab reinforcement

The curriculum deliberately divides the floor stage:
1. falsework and decking: props, frames, sole plates, bearers, joists, beam soffits/sides, slab deck, bracing and the load path into the ground or lower floors;
2. reinforcement and embeds: beam bars/links, slab bars, support reinforcement, anchorage, openings, sleeves, cast-ins, cover, vibrator access and pre-pour release;
3. concrete placement, compaction, curing, testing, reshoring and strength-based release.

A scaffold used for worker access is not automatically a falsework system. ASTER must not use “scaffold” as a substitute for designing props and falsework that support the wet concrete and construction loads.

### 3.4 Staircase construction

The stair is both a structural member and a means of circulation/egress. ASTER must recognise:
- **riser:** vertical rise between successive treads;
- **tread/going:** horizontal distance between successive nosings;
- **flight:** uninterrupted run of steps;
- **landing:** level platform between flights or at a floor;
- **waist slab/stringer/supports:** the structural system carrying the flight;
- **headroom:** clear vertical distance above the walking line.

The 2006 Nigerian National Building Code section 7.17 provides dimensions for *interior exit stairways*. In that cited edition it states: width at least 1118 mm, with listed 914 mm exceptions including stairways within a single residential dwelling unit; minimum headroom 2100 mm; maximum vertical rise between landings 3000 mm; risers 100 mm to 180 mm; minimum tread depth 280 mm; and dimensional-uniformity limits. These are not universal values for every private stair, use group or jurisdiction. The applicable code edition, occupancy, exceptions, accessibility and local approval must be resolved.

Those provisions are building/egress geometry, not a structural reinforcement calculation. Stair flight and landing strength, reinforcement, anchorage, deflection and formwork are separately checked under the selected structural design and execution standards.

The stair can be poured with the floor, immediately after it or in another approved sequence depending on its support detail and temporary works. ASTER must not hard-code a single universal order.

### 3.5 Repeating upper-floor cycles

The next floor repeats the column, falsework, beam/slab reinforcement, concrete and release work packages. It must not blindly copy the previous storey. ASTER checks grid and level transfer, cumulative column actions, member-size changes, splice/coupler locations, transfer floors, floor openings, lateral stability and multi-level reshoring.

### 3.6 Blockwork and partitions

ASTER first classifies each wall as load-bearing masonry, RC-frame infill, partition, external envelope, fire wall or another designed type.

A nominal 225 mm block thickness is a geometry label, not proof of compressive strength, density, load-bearing capacity or out-of-plane resistance. The actual unit type, manufacturer/product specification, test results, mortar, bond, wall height, support, restraint and movement requirements are needed. For Nigeria, the SON catalogue lists NIS 978:2017 as a sandcrete-block standard. ASTER must obtain the controlled standard and the product test evidence before using its requirements as a design/material acceptance rule.

### 3.7 Lintels

A lintel is the member over a wall opening that supports the masonry and other actions assigned above that opening and transfers those actions to the bearings. It is not the same member as a floor beam.

ASTER must identify whether the lintel is reinforced concrete, steel, precast or proprietary. Section, reinforcement/connection, span, deflection, bearing, temporary propping and release must follow the corresponding material design route and actual supported load. There is no universal lintel depth, bar arrangement or bearing length.

### 3.8 Roof-level beams, ring/tie beams and parapets

A roof beam, ring/tie beam and parapet are separate concepts. The beam/ring beam carries and/or distributes the designed roof and wall actions. A parapet is a wall above the roof line and must be checked for its own stability, restraint, wind effects, durability and waterproofing interfaces. The parapet is not automatically the ring beam.

### 3.9 Roof carpentry and covering

The roof-system classifier distinguishes timber trusses, rafters/purlins, steel trusses/portal frames, concrete roof slabs and other solutions. ASTER then checks member grade, section, connections, bracing, anchorage, wind uplift and the full load path to columns, walls and foundations. Roof covering, fasteners, underlay, flashings, ridges, valleys, gutters and drainage are separate product/execution layers.

A ceiling is a separate non-structural finish unless the design explicitly assigns it a structural function. It must not be confused with the roof structure.

## 4. Bungalow sequence

The bungalow pathway excludes the multi-storey staircase by default and contains eight work packages:
1. setting out the wall lines on the approved foundation, ground beam, raft or base;
2. blockwork to window/sill level;
3. blockwork to lintel level and opening coordination;
4. lintels and columns/tie-columns where the selected system requires them;
5. overhead masonry courses to roof bearing/gable level, with headroom measured separately;
6. roof beam/ring beam and separately designed concrete parapet where specified;
7. roof carpentry/framing, bracing and connections;
8. roof covering/weatherproofing and optional ceiling/finish coordination.

An important safety gate applies to the phrase “set out walls on the slab”: a thin oversite or floor slab must not be assumed to carry wall line loads. ASTER must verify the approved foundation/base design and its ability to support the wall load before setting out the masonry. For a load-bearing masonry bungalow, the walls form part of the primary structure; for an RC-frame bungalow, they may be infill or partitions. The system classifier decides the route.

“Headroom” means a clear spatial height under the relevant ceiling/soffit/roof surface. “Overhead courses” are simply the masonry courses above lintel level up to the designed roof bearing or gable. They are not the same measurement.

## 5. Standards map: separate the jobs

| Layer | Candidate reference | ASTER responsibility |
|---|---|---|
| Local building control | National Building Code 2006; Lagos LASBCA Regulations 2019 | Permit, approved plans, local adoption, professional responsibility, inspections, stage records and completion |
| RC member design | Exact project-selected concrete design code, for example EN 1992 or ACI 318 | Column, beam, slab, stair, lintel, ring-beam/parapet calculations |
| Reinforcement product | NIS 117:2024 Grade 420 where applicable | Confirm grade/product identity, certificates and tests; a label is not enough |
| Reinforcement scheduling | BS 8666:2020 where adopted | Bar marks, shape codes, schedules, cutting/bending dimensions and tolerances |
| Concrete execution | BS EN 13670:2009 where adopted | Reinforcement fixing, formwork/falsework interfaces, execution, inspection, curing and tolerances |
| Temporary works | BS 5975-1:2024 and BS 5975-2:2024 where adopted | Temporary-works control and falsework design/implementation |
| Masonry product | NIS 978:2017 for sandcrete blocks where applicable | Verify block type and actual product/test data |
| Masonry design/execution | Exact project-selected masonry code; EN 1996 where adopted | Wall role, resistance, restraint, movement joints, material selection and execution |
| Timber/steel roof | Exact timber or steel code and selected wind/actions standard | Members, connections, bracing, uplift and support load path |
| Roof covering | Product standard, approved specification and manufacturer installation requirements | Fasteners, waterproofing, flashings, gutters, drainage and product compatibility |

### Important edition status on 7 December 2026

- BSI lists BS EN 13670:2009 as current but under review. BSI's project page gives 6 January 2027 as the planned publication date for BS EN 13670:2026. That future edition must not be labelled published on 7 December 2026.
- BSI lists BS 5975-1:2024 and BS 5975-2:2024 as current temporary-works/falsework publications.
- BSI lists BS 8666:2020 as current for reinforcement scheduling and cutting/bending.
- BSI lists BS EN 1992-1-1:2023, BS EN 1995-1-1:2025 and BS EN 1991-1-4:2026 as second-generation Eurocode publications. UK transition information is not Nigerian adoption. ASTER must resolve each project's jurisdiction, contract and adopted National Annex/parameters; it must never select a standard just because it is newer or appears in a software menu.

The complete candidate record and source links are in `data/standards/aster_construction_execution_registry_v1.json`.

## 6. Example programme

The new curriculum contains **19 work packages**, each with a **5,000-record target**, giving **95,000 planned construction-stage teaching records** across both pathways.

A first set of **38 authored seed scenarios** has now been added at `data/curriculum/aster_superstructure_construction_seed_cases_v1.json`: one complete/normal case and one missing-evidence/hold-point case for each of the 19 work packages. Each seed now includes an authored reference explanation, stage-specific validation checklist and prohibited-shortcut list. They are qualitative construction/evidence exercises, not real projects or independently checked numeric design solutions.

Current record counts:
- authored seed scenarios: **38** (pending qualified review);
- generated training records: **0**;
- accepted training records: **0**;
- used for training: **0**.

The target is not a claim that these records already exist. Each stage is divided into ten case families: complete normal cases, physical reasoning, product verification, geometry variation, load-path/staging variation, missing inputs/abstention, wrong units/scales, conflicting revisions, defects/inspection holds and independent verification.

ASTer must not inflate the count with paraphrases. A new record must change an engineering variable, construction method, material/product, drawing condition, stage dependency, code route or failure scenario. Numerical cases require an independent calculation oracle or qualified professional reference. Workmanship/execution cases require provenance from the applicable controlled standard, approved specification, accepted method statement or qualified reviewer.

## 7. Current implementation boundary

This PR adds:
- a machine-readable multi-storey and bungalow construction curriculum;
- per-stage purpose, actions, engineering reasons, inputs, outputs, standards routes, failure modes, inspection hold points and lesson identifiers;
- a 5,000-example target for each work package;
- a standards registry for Nigerian/Lagos controls, reinforcement, concrete execution, falsework, masonry, stairs and roofing;
- automated tests that protect the two pathways, stage targets, safety gates and honest zero-generated-data status.

It does **not** claim:
- that 95,000 examples have been generated;
- that ASTER has already implemented every listed code;
- that starter lengths, column reinforcement, stair reinforcement, lintel sizes, prop spacings or roof members can be designed without inputs;
- that the construction work packages alone are a complete construction approval system.

The evidence evaluator is now callable as `aster-stage-check`. It reads a JSON package containing a stage ID, completed predecessor stage IDs and evidence records. It requires every predecessor stage to have a traceable `released_by_responsible_professional` record with a reference, reviewer role and registration identifier; a bare stage ID is not accepted. Verified evidence items also require reviewer identity and a source reference. The evaluator checks these fields but does not authenticate the person, registration or signature—the supplied records must ultimately come from a trusted project system.

It returns one of four readiness states:
- `blocked_dependency`
- `blocked_missing_or_pending_evidence`
- `blocked_rejected_evidence`
- `ready_for_professional_signoff`

A ready result is **not** a construction release. The command always reports `released: false`; an authorised professional and the relevant building-control authority remain responsible for actual approval/certification. A sample blocked package is provided at `examples/stage_check_starter_bars_missing_evidence.json`.

Example:

```bash
aster-stage-check --input examples/stage_check_starter_bars_missing_evidence.json
```

The remaining engineering integration is to bind the evidence IDs to ASTER drawing/BIM element IDs, document storage, site photographs, material certificates, test records, professional identities and authority inspection records. The current CLI consumes a supplied JSON evidence package; it is not yet connected to a project database, document repository or regulator API.
