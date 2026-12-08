# ASTER Architectural Drawing Understanding — First Implementation Increment

## Objective

ASTER must read a drawing set as a coordinated representation of one building, not treat every page or view as an unrelated floor plan. The system must preserve the original drawing evidence, identify candidate floor/view labels, distinguish plans from elevations/sections/roof/foundation/structural sheets, and build a reviewable per-storey index before any structural analysis.

## Existing source drawings selected for the first teaching/review set

All three are original DXF source files already acquired in the repository. Their item-level DXF headers were recorded as CC0 1.0 Universal in the acquisition manifest. Their previews were rendered from the original DXF modelspace. Their human review remains pending; they are not construction-approved designs.

1. **Bungalow** — `three-bedroom-bungalow-120-m2-d049de51.dxf`; single-storey floor plan.
2. **Duplex ground floor** — `4-bedroom-duplex-house-ground-floor-plan-55275fdc.dxf`.
3. **Duplex first floor** — `4-bedroom-duplex-house-first-floor-plan-92d6f74b.dxf`.

The latter two share project group `4bed-duplex-house-12x13m`; they are the paired example for understanding distinct adjacent/related floor plans in one two-storey building. The source manifest also contains the matching roof plan, section A-A and elevations. Use those sheets to reconcile storey count and vertical relationships rather than assuming page count equals floor count.

Source previews:
- `data/drawings/acquired/innerscene_cc0/previews/architectural/bungalow_single_storey_residential/three-bedroom-bungalow-120-m2-d049de51.png`
- `data/drawings/acquired/innerscene_cc0/previews/architectural/two_storey_duplex_residential/4-bedroom-duplex-house-ground-floor-plan-55275fdc.png`
- `data/drawings/acquired/innerscene_cc0/previews/architectural/two_storey_duplex_residential/4-bedroom-duplex-house-first-floor-plan-92d6f74b.png`

## Implemented in this increment

`src/aster_core/architectural_intake.py` extracts source-authored DXF text, layer names, block names and entity counts. It proposes explicit floor and view labels from text evidence and records evidence terms for grids, levels, openings and structural-element mentions. It creates a floor index that only assigns a sheet when exactly one floor label is present. Ambiguous sheets remain unassigned for review.

The output deliberately separates:
- architectural evidence (walls, doors, windows, openings, stairs, shafts, room/dimension annotations);
- candidate structural references (grid labels, levels, column/beam/slab mentions);
- information that cannot be established from architecture alone (structural column identity/section, beam identity/section, slab thickness/reinforcement, structural wall status, supports/restraints, reinforcement grade/detailing).

## What the next stage must do

1. PDF multi-page intake: render each page, OCR title blocks and labels, detect viewports/sheet frames, and retain page coordinates.
2. Multi-view association: link ground/first/roof/section/elevation sheets using project identity, sheet number, title, revision, grids, dimensions and geometric correspondence. Do not use adjacency on the page as the only clue.
3. CAD geometry: inspect modelspace and paper-space layouts, viewports, units, blocks, xrefs, layer semantics, dimensions and coordinate transforms. Retain original coordinates and source handles.
4. Per-storey building graph: represent levels, grids, rooms, architectural walls, openings, stairs, shafts and candidate vertical alignment across floors.
5. Structural interpretation: infer only candidate column/beam/slab/wall locations from explicit drawing evidence and cross-sheet consistency; every candidate carries source sheet, entity handles/bounding region, confidence and review status.
6. Engineer review gate: confirm structural system, supports, member sections, materials, loads and code basis before analysis. Architectural plans alone are insufficient to determine these.
7. Connect the reviewed model to the existing 3D frame and member-design solvers. Only after geometry, connectivity, loads and boundary conditions pass checks may a structural analysis run.

## Hard acceptance rules

- Never count sheets as storeys.
- Never assume that two plans side-by-side are separate buildings; test title, project identity and floor labels.
- Never assume that two plans side-by-side are different storeys either; require evidence.
- Never invent a missing level/elevation/grid or silently choose between conflicting labels.
- Preserve all floors separately and link them into one building model only with evidence.
- Never identify a structural column merely because a plan contains a square symbol; it may be a pier, furniture, annotation or architectural symbol.
- Never infer reinforcement, structural member sizes, supports or design loads from an architectural plan alone.
- A model prediction is not a reviewed structural model and must not automatically enter the design solver.
- Source drawing, extracted geometry, model prediction, human correction and engineer-approved design remain separately traceable.

## Status

This is an initial deterministic DXF evidence-extraction and floor-indexing increment. It is not yet an AI vision model, a general PDF/CAD reader, or an automatic architectural-to-structural design system. The three source drawings are registered as the first review/teaching set, not as three completed annotated training examples.
