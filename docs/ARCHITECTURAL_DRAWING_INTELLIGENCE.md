# ASTER architectural drawing intelligence — first vector/CAD increment

**Implementation:** `src/aster_core/architecture_drawing_intelligence.py`  
**CLI:** `aster-inspect-architecture`  
**Schema:** `aster_architecture_drawing_report_v1` and `aster_architecture_project_report_v1`  
**Teaching candidate:** `data/curriculum/aster_architectural_floorplan_teaching_set_v1.json`

## 1. Product requirement

ASTER must understand a drawing set as a building, not treat each page/image as a separate building. A sheet may contain several plans side-by-side. A drawing package may include ground-floor plan, first-floor plan, roof plan, sections, elevations and schedules. The system must use the title/annotation and spatial evidence to determine what each view represents, associate those views with one project and retain which floor each plan belongs to.

The first implementation begins with editable DXF because vector CAD exposes entity types, layers, text, coordinates, block references and units. This is complementary to the PDF/image vision path; it does not replace it.

## 2. Five-sheet teaching candidate

The registered project is the Innerscene CC0 4-bedroom duplex set, project group `4bed-duplex-house-12x13m`. The five source DXFs and corresponding PNG previews are already stored in ASTER's drawing acquisition folder:

1. Ground-floor plan — grids A–F and 1–5; dimensioned main footprint; room labels; wall hatch; wall, door, glazing, dimension, grid and furniture layers.
2. First-floor plan — the same project grid; upper-floor room layout; stair and balcony/porch relationship.
3. Roof plan — roof perimeter, ridge, 30-degree fall and flat roof areas.
4. Front/side elevations — explicit level labels GF ±0.000, FF +3.300, Eaves +6.600 and Ridge +10.411.
5. Section A-A — GF ±0.000, FF +3.300, Eaves +6.600 and Ridge +9.833; includes the stair and notes for ground slab, plinth and indicative strip footings.

The ground/first-floor plan grid has A–F letter axes and 1–5 numeric axes. Observed horizontal spacings are 3000, 3000, 2500, 1500 and 2000 mm; vertical spacings are 4200, 2300, 3000 and 3500 mm. The overall grid extent is 12,000 by 13,000 mm.

**Important evidence conflict:** the elevation labels the ridge at +10.411 m, while the section labels it +9.833 m. The 0.578 m difference is retained as an explicit project conflict. The application must ask for review and must not quietly select one value.

The source sheets explicitly label themselves as generic examples and not for construction. The file-level source record reports item-specific CC0 1.0 dedication in the original DXF headers. The files are suitable as a software-learning candidate, but the annotations in the teaching-set registry are not yet qualified-engineer-approved labels. Formal accepted training examples therefore remain zero and no model weights have been fine-tuned.

## 3. DXF interpretation

The first reader uses the optional `ezdxf` package and processes DXF modelspace. It records:
- source file SHA-256, declared units and scale-to-mm;
- entity handle, entity type, source layer and geometry bounding box;
- text and multiline-text strings with source position;
- title/view type candidates and explicit floor/storey labels;
- repeated grid-bubble text and the corresponding coordinate positions;
- elevation callouts (ground, first, second, eaves, ridge, parapet);
- room/space labels and layer-derived geometry candidates;
- layer and entity-count inventory for audit/review.

The reader clusters spatially separated vector geometry, associates each detected view-title with its nearest geometry cluster and creates a separate view record. This is intended to identify multiple floor plans placed beside one another in a single CAD sheet. It is a first-pass geometric grouping algorithm, not a trained multi-view segmentation model.

### Layer-to-class evidence

Examples found in the actual ground-floor DXF:

| DXF layer | Initial ASTER interpretation |
|---|---|
| `A-GRID` | Grid-axis geometry candidate |
| `A-WALL` | Architectural wall candidate |
| `A-WALL-PATT` | Architectural wall hatch |
| `A-DOOR` | Door/opening candidate |
| `A-GLAZ` | Window/glazing candidate |
| `A-DIMS` | Dimension annotation |
| `A-TEXT` | Text annotation / room labels |
| `A-AREA` | Room-area text |
| `A-FURN` | Furniture symbol |
| `A-FLOR` | Architectural floor-extent candidate |

These are drawing-layer semantics, not structural-design truth. The architectural plan does not explicitly expose a confirmed structural-column, structural-beam or structural-wall layer. Consequently, ASTER reports that those members are not confirmed by this set. It does not count every porch post, furniture circle or wall junction as a structural column.

## 4. What the output means

The report deliberately distinguishes these states:
- **Observed CAD evidence:** entity, layer, text, position and geometry exist in the source file.
- **Layer-derived candidate:** a layer or annotation suggests a class, such as architectural wall, door or glazing.
- **Cross-sheet relationship:** project group, floor level or elevation marker is associated with another sheet.
- **Unconfirmed structural role:** no structural evidence exists to promote an architectural candidate to column, beam, structural wall, designed slab or support.
- **Reviewed structural model:** a future qualified review stage confirms the member identity, role, continuity, material, section and design assumptions.

The current output does not create a design-ready structural model. It explicitly sets `normalized_structural_model_created=false` and `design_ready=false`.

## 5. Running it

Install the optional dependencies:

```bash
python -m pip install -e ".[cad]"
```

Run the five-sheet teaching candidate:

```bash
aster-inspect-architecture \
  --manifest data/curriculum/aster_architectural_floorplan_teaching_set_v1.json \
  --output /tmp/aster-architectural-project.json
```

The manifest paths are relative to the manifest file. The output includes per-sheet view/grid/classification evidence, project-level storey levels and elevation conflicts.

## 6. Current limits

This is a vector-CAD interpretation increment. It is not yet the complete CAD-to-BIM system.

Not implemented:
1. Raster floor-plan segmentation for scanned drawings, JPG, PNG or image-only PDF pages.
2. DWG direct ingestion. Convert to a supported, reviewed DXF export while preserving original source and unit provenance.
3. Full semantic reconstruction of wall polygons/thickness, door/window opening geometry and topology from every CAD convention.
4. Automatic room-boundary polygon reconstruction and consistent room/space identifiers between floors.
5. True multi-view segmentation for dense sheets when view clusters overlap or the drawing has several viewports with no readable titles.
6. Automatic recognition of architectural posts as structural columns. Column count, mark, section and continuity must come from structural evidence or explicit review.
7. Beam layout, slab boundary/thickness/reinforcement, structural-wall/core schedule, support restraint/foundation/soil information.
8. Architecture-to-structure geometric alignment, column stack continuity, transfer-column recognition and load-path validation.
9. Native IFC export, editable BIM authoring and coordinated structural drawings.
10. Building frame analysis or code-specific member design from architectural evidence alone.

## 7. Next implementation sequence

1. Run this parser against all 17 licensed architectural DXFs and report accuracy, failure cases and duplicate/view coverage. The five-sheet project is the first traceable teaching candidate.
2. Implement raster/PDF vision using a commercially suitable training source. FloorPlan2IFC and CubiCasa5K are useful research references, but CubiCasa5K is CC BY-NC 4.0 and the FloorPlan2IFC repository has no detected licence. Do not use either as commercial ASTER training data or copy the unlicensed repo until rights are resolved.
3. Extend the entity recogniser for blocks, dynamic blocks, polylines, hatches, dimensions, leaders, xrefs and multiple viewports; build actual wall/opening topology and room polygons.
4. Add a reviewed annotation format with geometry-level labels, confidence, evidence, reviewer identity and source hash. Train/evaluate only after source rights and labels are accepted.
5. Bring in matching structural sheets (same documented project wherever possible) to identify which architectural candidate is a column, beam, load-bearing wall, slab, opening and support. Never infer structural function from room-wall graphics alone.
6. Generate a reviewed building element graph across levels; only then feed verified geometry/supports into the 3D frame solver, slab/beam/column design engines and BIM/IFC output.

## 8. External open-source references

- **pj1840/Floorplan2IFC** — closest direct research match for raster floor plan to parametric wall/door/window IFC; README describes a single-storey research prototype with a segmentation and topology-reconstruction pipeline. The repository has no detected licence file, so it is a design reference only until rights are clarified.
- **art-programmer/FloorplanTransformation** — MIT-licensed raster-to-vector research code; useful as a possible vision baseline after source-data/licence compatibility checks.
- **CubiCasa/CubiCasa5k** — 5,000 densely annotated floor-plan images with more than 80 object categories. Its dataset/repository uses CC BY-NC 4.0, so it is a non-commercial research reference, not approved for ASTER's commercial model weights.
- **mozman/ezdxf** — MIT-licensed DXF reader/writer used by this first vector intake.
- **IfcOpenShell** — IFC reading/writing and geometry engine. Its library components use LGPL-3.0-or-later; the Bonsai add-on has a GPL-3.0-or-later licence. This should be considered when packaging/distributing the desktop application.

The model should learn visual/semantic interpretation, but the CAD parser, geometry engine, evidence tracker and engineering solver must remain deterministic and separately testable.
