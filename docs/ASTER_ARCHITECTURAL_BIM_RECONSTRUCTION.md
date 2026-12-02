# ASTER Architectural Drawing Geometry to Multi-Storey BIM

## What is implemented

src/aster_core/architectural_bim.py is a dependency-free parametric building reconstruction core. It consumes a structured, source-linked geometry package in millimetres and generates semantic building elements with triangle geometry.

Implemented element types:
- IfcWall semantic objects for interior and exterior walls;
- hosted IfcDoor and IfcWindow elements with opening voids cut from the host wall geometry;
- IfcSlab floor slabs, including concave polygon triangulation;
- IfcSpace room volumes, with calculated floor area, perimeter and volume;
- IfcColumn and IfcBeam when explicit member geometry is supplied;
- quadrilateral IfcRoof panels.

Each object keeps a stable ASTER element ID, storey ID, source references and type-specific properties. Room/space objects preserve their room-use label and calculated area, perimeter and volume for room schedules and downstream occupancy/load zoning. GLB nodes carry the same identity and metadata in glTF extras. The GLB is a viewable 3D scene, while the companion JSON is the semantic model/property tree source.

## Multi-storey logic

Each storey has an ID, elevation and height, and links to its own floor-plan source. Repeated upper floors can refer to an earlier storey with repeated_from_storey_id; geometry is placed again at the target storey's elevation without duplicating source geometry in the input.

The project must set one of:
- single_storey_confirmed
- multi_storey_confirmed
- unknown

When unknown, ASTER still creates a provisional one-floor geometry preview but returns storey_confirmation_required and a prompt that asks whether the supplied plan is the entire building or only one floor. This is a workflow gate, not a claim that a PDF has already been interpreted.

## Four-sided elevations and view correspondence

The input supports separate front, rear, left and right elevations, each with explicit storey links and evidence. A facade label is not itself proof of floor scope. Elevations may cover the whole building and link to multiple storeys.

When elevation_cross_check_enabled is true, every elevation can provide level_observations (levels/datum values seen in that drawing) and opening_observations (observed door/window IDs and dimensions). The engine compares these observations to the floor-plan-derived model, with explicit tolerances. Missing, unknown or dimensionally inconsistent openings and floor levels remain visible as discrepancies. A four-sided model is not considered view-verified unless each facade has a linked elevation and its observations match.

The engine does not yet infer orientation from a north arrow, entrance annotation or automatically classified facade image. The four facade assignments in the current canonical input must come from source extraction or user correction.

## Geometry and unit rules

- Architectural input is explicitly millimetres.
- Wall paths are centreline polylines with explicit thickness, height and base offset.
- Door/window offsets are measured along the host wall polyline from its first point.
- Door openings begin at the wall base in this version.
- Slabs and room spaces are extruded polygons; concave polygons are triangulated. Space volumes are transparent in the GLB. Slab openings/shafts are not yet cut from the slab.
- Roof geometry currently supports quadrilateral planar panels.
- GLB exports coordinates in metres, as required by glTF's metre convention.

Invalid geometry, overlapping host-wall openings, openings beyond the host wall, missing storeys, unknown view-storey links and invalid floor-plan scopes raise explicit errors instead of producing guessed geometry.

## Structural handoff

An optional structural grid can generate candidate column axes at grid intersections inside the supplied footprint, plus beam-axis candidates between adjacent grid points. These are tagged concept_candidate_not_designed.

They are not designed columns or beams. The engine does not select structural member dimensions, determine load-bearing wall status, calculate actions, analyse frame/slab response, design reinforcement or verify the chosen code. The structural solver and member-design workflow must consume this semantic geometry and produce traceable, independently checked calculations before any structural drawing is marked design-verified.

## Run

```bash
python -m pip install -e ".[dev]"
aster-model --input examples/architectural_two_storey_house.json --output-json build/house-model.json --output-glb build/house-model.glb
```

The test fixture uses synthetic geometry to verify two storeys, all four facade links, explicit doors/windows, repeated floor elevation placement, unconfirmed storey handling, invalid openings, structural grid candidates and the GLB binary container.

## Not yet implemented

1. PDF and raster drawing extraction, OCR, symbol recognition or AI vision.
2. Automatic recognition of rooms, wall lines, dimensions, door swings, window symbols, north arrows and title blocks from arbitrary plans.
3. Automatic inference of front/rear/left/right orientation from plan annotations.
4. Full CAD entity coverage for DWG/DXF and lossless source-to-element mapping.
5. Opening/shaft cuts in slabs, stairs, railings, MEP and detailed roof components.
6. IFC STEP serialization and round-trip exchange. The current deliverable is a semantic ASTER JSON model and a glTF 2.0 GLB visual scene.
7. Defensible structural design, reinforcement calculations, foundation sizing or remaining service-life estimation.

This is an implemented geometry/model-generation foundation, not a complete architectural drawing AI or construction-ready BIM authoring system.

## Direct DXF input

The architectural_dxf module reads a local ASCII DXF plan through ASTER's existing conservative DXF reader. It maps configured layers to wall centrelines (with required wall thickness, height and optional facade identity) and closed room boundary polylines to IfcSpace objects. DXF units must be declared or explicitly overridden. Unsupported entity types and unmapped layers remain warnings/reference-only; they are never silently converted into walls or openings.

Example:

```bash
aster-dxf-model --config examples/dxf_architectural_import.json --output-json build/dxf-house.json --output-glb build/dxf-house.glb
```

The DXF route still needs project-specific layer mapping and does not detect door/window symbols or swing arcs automatically. Door/window openings must be provided as explicit wall-hosted offsets/widths/heights in the canonical model. PDFs and scanned drawings are not yet automatically converted to this geometry representation.
