# ASTER Structural Intelligence: Engineering Core and Learning Plan

**Status:** implementation architecture and curriculum specification. This document does not claim that structural solvers, drawing recognition, code calculations or the 350,000-record corpus are already implemented.

## Current focus

4D construction animation/video is deliberately parked for this workstream. The immediate objective is the engineering intelligence that can interpret architectural and structural drawing packages, design or assess a defensible structural scheme, calculate and explain every supported check, generate coordinated structural drawings, compare foundation options using geotechnical evidence, and assess durability/service-life evidence.

ASTER is desktop-only and offline-first for **Windows, Linux and macOS**. Android, iOS, phones and tablets are excluded from the product target.

## Who is the student?

The student is not the whole application. In a fine-tuned setup, the student is the local language/reasoning model. The complete ASTER intelligence also includes:
- a drawing/document perception pipeline;
- a floor, grid, view and revision evidence graph;
- local retrieval over lawful standards material and project records;
- deterministic analysis/design/quantity tools;
- independent calculation oracles and tests;
- a stateful workflow engine that records assumptions, decisions, revisions and review outcomes.

A no-LLM workflow can still execute forms, rules and deterministic calculations, but it will be less flexible at understanding varied language and resolving ambiguous multi-sheet packages. I recommend benchmarking a local LLM, not making an LLM the calculation engine. Qwen3-0.6B is one low-resource baseline candidate only. It is not selected, and its small size is not evidence that it can perform ASTER's entire task set.

## Architectural drawings to defensible structural drawings

The first job is to understand the building before proposing a structure. ASTER must inspect every sheet and view and build a common coordinate/level graph:
- storeys and datums, floor-to-floor heights and roof level;
- grid axes, dimensions and offsets;
- plans, front/rear/side elevations, sections, roof plans, stair details and schedules;
- view extents and correspondence edges;
- openings, shafts, stairs, walls and architectural constraints;
- revision conflicts, missing dimensions and illegible evidence.

A rear elevation is an orientation label, not a floor label. An elevation may cover the full building height or only a local zone. ASTER should connect views to floors only using explicit levels, dimensions, extents, grid/section references or a recorded user decision.

Architectural information is not automatically structural information. ASTER may propose column/beam/wall locations and compare structural systems, but those proposals must remain preliminary until the load path, design basis, analysis and qualified review support them.

## Why a column has a particular bar arrangement

ASTER must not learn that a column usually has four bars and repeat that arrangement. For a column it should expose, in order:
1. geometry, storey height, end restraint and structural-system context;
2. governing axial force and biaxial bending from the correct load combinations;
3. material properties and their source;
4. slenderness and second-order effects where required;
5. section resistance/interaction check for the chosen code edition;
6. required longitudinal steel and selection of a feasible bar count/diameter;
7. minimum/maximum steel, cover, clear spacing and constructability;
8. link/tie design for shear, longitudinal bar restraint, confinement and applicable detailing rules;
9. lap, anchorage, joint and end-zone requirements;
10. independent comparison and human review.

A notation such as 4Y16 must be interpreted in the context of the drawing legend, project notation convention and reinforcement product standard. It cannot be used as a universal declaration of steel grade or strength. Column stirrup size and spacing must be calculated and checked, never copied from a generic template.

Every manual calculation page must state inputs and units, source references, assumptions, equations, substituted values, intermediate results, governing case, result, utilisation/margin where applicable, independent comparison and review status. An engineer should be able to reproduce the result without hidden model reasoning.

## Soil and foundation decisions are core, not optional

The ground model must come from investigation evidence: boreholes, SPT/CPT, laboratory tests, strata, groundwater, strength, stiffness, compressibility and chemical aggressivity. ASTER should explain the soil profile and uncertainty, then compare feasible pad, combined/strap, strip, raft and pile solutions (and ground improvement where appropriate).

Soil name alone cannot select a foundation. Column load alone cannot size a foundation. The comparison must include geotechnical resistance, total/differential settlement, structural checks, groundwater, excavation constraints, adjacent structures, constructability and durability. Different foundation types do not automatically imply different guaranteed building lifespans.

## What “lifespan” means

ASTER must report separately:
- specified design working life under the chosen code/design basis;
- intended service life and required maintenance strategy;
- observed condition at the assessment date;
- estimated remaining service life, only where a validated method and adequate evidence support an estimate.

For a new design, ASTER can explain the design working-life basis and durability provisions; it cannot promise an actual lifetime. For an existing building, drawings alone are insufficient to establish remaining life. Inspection, as-built verification, material tests, exposure, cover, cracks, corrosion, groundwater, alterations and maintenance history may all be necessary. When evidence is insufficient, report **not assessable** and specify the investigation needed.

## Standards learning

The curriculum maps EN 1990–1999, relevant supporting standards and legacy British Standards topic by topic. Each topic still requires a verified exact edition, amendment, national adoption and applicable National Annex/NDPs. Nigerian and other jurisdictions require their own verified authority and adoption records; no National Annex is assumed automatically.

The second-generation Eurocode transition is active. The European Commission JRC reports that second-generation texts were made available to national standardisation bodies by 30 March 2026; 30 September 2027 is the latest national publication/implementation date and 30 March 2028 the withdrawal date for conflicting first-generation national standards. ASTER must still check the actual national adoption and National Annex for each project.

## Candidate numerical engines: not yet integrated

- **PyNite (MIT):** candidate for 3D linear-elastic frame/plate analysis and reference benchmarks. It is not a complete code-design engine.
- **anaStruct (LGPL-3.0):** candidate for 2D frame/truss analysis and educational/independent benchmarks.
- **fib StructuralCodes (Apache-2.0):** candidate code-oriented member/material checks; exact supported parts, editions and national parameter coverage must be audited topic by topic.
- **OpenSeesPy:** broad structural analysis candidate, but its current documentation notes a commercial redistribution licence requirement. Do not redistribute/embed without resolving the licence.

No candidate is adopted merely by appearing in this register. Pin versions, review licences, run known-solution benchmarks and compare against genuinely independent references before integration.

## 350,000-example programme

The machine-readable curriculum targets 350,000 distinct records across drawing interpretation, engineering fundamentals, structural analysis, reinforced concrete, other materials, geotechnics/foundations, code application, structural BIM/drawings, durability/existing buildings and independent review.

This is a target, not generated data. Code-dependent records require lawful source provenance and exact edition mapping. Numerical records require deterministic solver outputs and independent oracles. Drawing records require original page/region evidence. Split by whole building/project to prevent near-duplicate leakage. Track generated, checked, expert-reviewed and accepted statuses separately.

The audit command validates specification structure only:

`aster-audit-structural-intelligence`

A passing audit is not a design check, model benchmark or fine-tuning-readiness result.

## Implemented architectural facade-orientation step

`aster-resolve-facades --project project.json --output facade-report.json` resolves front/rear/left/right wall labels from a reviewed primary entrance or a user-confirmed front outward vector.

- If a reviewed main entrance door is supplied, the resolver derives the exterior normal of its host wall from the footprint and uses that direction as the front.
- Rear is the opposite direction. Left and right are defined from the viewpoint of a person standing outside and facing the front.
- Exterior wall normals are derived from the footprint for simple convex footprints. Concave/irregular footprints must supply reviewed per-wall outward normals.
- The resolver applies one building orientation across all storeys, detects pre-existing facade-label conflicts and reports walls that cannot be classified.
- If no reviewed front reference is supplied, it asks the user which exterior door is the main entrance instead of guessing.
- The output project can be passed to the existing semantic BIM builder and four-facade elevation generator. Doors/windows remain explicit host-wall openings; the resolver does not pretend to recognise them from a raw PDF image.

This closes one concrete geometry gap between a reviewed floor plan and the existing multi-storey architectural BIM/elevation modules. It is not yet an automatic PDF-to-BIM perception system.

### Reproducible two-storey architectural BIM demonstration

The repository includes `examples/architectural_two_storey_house_facade_demo.json`. It is synthetic demonstration geometry, not a measured building or an approved design. It contains two storeys, exterior and internal walls, explicit door/window openings, slabs, a room, two floor-plan views and four multi-storey elevations with level/opening observations.

Run the following local commands after installing ASTER:

```bash
aster-resolve-facades --project examples/architectural_two_storey_house_facade_demo.json --output build/facade-resolution.json --resolved-project-output build/reviewed-project.json
aster-model --input build/reviewed-project.json --output-json build/house-bim.json --output-glb build/house-bim.glb
aster-generate-facades --project build/reviewed-project.json --output-dir build/facades
```

The test pipeline checks that the two storeys are preserved, the main entrance establishes the front direction, the other three sides are assigned consistently, the elevation observations reconcile to plan openings and level datums, and a valid GLB is exported. This validates the structured-geometry BIM pipeline. It does **not** claim that arbitrary PDF drawings are already automatically converted into this input without vector/vision interpretation and user review.

## Detailed student teaching path

An ordered teaching path supplements the 154-topic curriculum inventory. The path is stored in `data/curriculum/aster_structural_design_teaching_path_v1.json` and currently contains 12 courses and 92 lessons. Lessons are prerequisite-gated; the first stages teach jurisdiction, exact code edition and National Annex, characteristic/design values, limit states and action combinations before load paths, analysis or member design.

Key subject sequence includes:

- **Actions and combinations:** Gk/Qk separation, self-weight, occupancy loads, wind/seismic where applicable, tributary areas, floor-by-floor take-down, historical BS 8110 combinations and alternate-span loading, and Eurocode combination structures with project-specific factors.
- **Structural analysis:** reactions, NFD/SFD/BMD, deflection by integration/moment-area/conjugate-beam methods, slope-deflection, moment distribution, Clapeyron three-moment theorem, direct stiffness, plate/shell finite elements, second-order response and independent solver checks.
- **Slabs:** solid one-way/two-way, flat plates/flat slabs, drop panels and column heads, ribbed/waffle, precast hollowcore, composite and prestressed floors, then loading, flexure, shear, punching, deflection, reinforcement and BIM coordination.
- **Beams and columns:** continuity and pattern loading, flexure, shear, torsion, links, column bracing/slenderness, effective length, axial/biaxial interaction, second-order effects, longitudinal bars, links/ties, confinement and schedules.
- **High-rise, geotechnics and delivery:** core/frame/outrigger systems, wind/seismic, diaphragms, transfer floors, foundations and ground investigation, detailing, calculation books, structural drawings and structural-only 4D sequences.

Run `aster-teach --audit` to validate lesson/course links and prerequisites, `aster-teach --next` to select the next eligible lesson, or `aster-teach --lesson LESSON-ID` to display a lesson. A mastery JSON may mark lessons `passed` after an assessment; this is a learning-progress input, not an automatic engineering qualification.

Eight synthetic worked teaching cases are in `data/training/aster_structural_core_teaching_cases_v1.json`. They cover permanent/imposed actions, tributary load take-down, historical BS 8110 and supplied-factor Eurocode combination arithmetic, slab classification, a one-way slab strip, a three-span beam benchmark and the distinction between the two legacy BS 8110 short-column equations. All require independent engineer review. The code cases are not project design instructions.

**Training status:** curriculum and exercises are authored but not engineer-approved, and not accepted training data. Fine-tuning has not started. Code design remains blocked until licensed source editions, national parameters, deterministic implementation and independent reference oracles are in place.
