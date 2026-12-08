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


## 9. Separate structural teaching candidate — six-sheet RC house

A second, independent CC0 project is registered at `data/curriculum/aster_rc_house_structural_teaching_set_v1.json`. It is a generic reinforced-concrete house package, **not** the structural companion to the four-bedroom duplex above.

The six DXF sheets are:
1. S-R01 foundation plan and footing schedule.
2. S-R02 column layout and column schedule.
3. S-R03 first-floor beam layout and beam schedule.
4. S-R04 first-floor slab reinforcement plan.
5. S-R05 roof slab plan.
6. S-R06 typical beam, column, slab-beam junction and pad-footing details.

The source drawing text contains several useful teaching distinctions:
- Column mark C1: 300×300 mm, 4 T16 longitudinal bars and T8 links at 150 mm.
- Column mark C2: 300×300 mm, 8 T16 longitudinal bars and T8 links at 150 mm.
- Column layout shows four C1 marks and eight C2 marks. These are observed schedule/plan marks, not independently checked member-design results.
- Beam B1: 250×500 mm; B2: 250×450 mm; TB1: 250×400 mm; RB: 250×450 mm. Reinforcement and link notes differ by mark.
- First-floor slab note: 150 mm thick, bottom T10 at 200 mm each way and top support reinforcement T12 at 150 mm over supports.
- Roof slab note: 125 mm thick, with separate top/bottom reinforcement notes, 1:80 falls and drainage annotations.
- Footing marks F1/F2/F3 have different stated plan dimensions, depths and bottom reinforcement.
- Typical details show a column section, beam section, slab-beam junction and footing starter bars.

The grid orientation is different from the duplex architecture set: this structural sheet uses letter axes A–D along global Y and numerical axes 1–3 along global X. ASTER now evaluates both possible axis pairings instead of always assuming that lettered grid lines run along X.

These schedules teach ASTER that a real project can have multiple column marks and that C1 and C2 can have different bar arrangements even where their stated concrete section sizes are the same. The design engine must still calculate actions and verify whether those source details are adequate. It must not copy the drawing's reinforcement as a new design result.

Every S-R sheet identifies itself as a generic example, not a structural design and not for construction. The six sheets are therefore a CC0 software-learning candidate, not a gold standard design. Entity-level labels still require qualified review. The manifest keeps `accepted_training_examples=0` and `fine_tuned_model_weights_updated=false`.

### Reading the sheet and schedule separately

These sheets store plan geometry in modelspace but place the schedules and title annotations in paper-space layout entities. ASTER now reads both:
- modelspace entities and inserted block contents for grid/plan geometry;
- paper-space layout text and table rows for sheet titles, schedules, reinforcement notes and dimensions.

Paper-space records retain their source layout name, entity handle and coordinates. They are evidence for the sheet/schedule and are not added as physical building-member geometry.

The schedule extractor is targeted at the explicit table formats in this six-sheet candidate. It is not a universal OCR/table reader. Each schedule cell keeps source handles and remains marked for engineer verification.

## 10. Private structural drawing sources

Four additional private Hugging Face repositories are registered in `data/curriculum/aster_private_structural_training_sources_v1.json`:
- 50 column drawing PNG/PDF pairs;
- 25 beam drawing PNG/PDF pairs;
- 25 wall drawing PNG/PDF pairs;
- 25 foundation drawing PNG/PDF pairs.

Their CEDL Extended licence allows internal commercial/non-commercial AI training and derived annotations/models, while prohibiting redistribution or public upload of the raw drawings. ASTER therefore stores metadata and private file references only. The raw images have not been downloaded into this GitHub branch, and the repository records that they were not visually reviewed in this task.

A metadata conflict was also found in the private wall repository: its README/data dictionary describe the element type as columns, while the item-level INDEX descriptions identify wall-detail drawings. ASTER's registry flags that inconsistency instead of silently assigning all records to one class. No private source has been accepted as training gold data yet.

## 11. Open-source projects considered

- **Floorplan2IFC** is a close research reference for raster floor-plan segmentation, topology reconstruction and IFC wall/door/window creation, but its repository has no detected licence; it is not copied into ASTER.
- **FloorplanTransformation** is MIT-licensed and offers raster-to-vector floor-plan research code; it is a possible vision baseline, not a complete structural design system.
- **CubiCasa5K** provides 5,000 annotated floor-plan images and 80+ categories, but the dataset is CC BY-NC 4.0 and is not accepted for ASTER's commercial model weights.
- **ezdxf** is the MIT-licensed DXF parser used by ASTER.
- **IfcOpenShell** offers IFC reading/writing and geometry functionality; the library uses LGPL-3.0-or-later and the Bonsai add-on is GPL-3.0-or-later. Packaging/distribution implications need separate review.

The missing core is still the image-only PDF/raster perception path, full wall/opening topology reconstruction, cross-storey entity association and creation of a reviewed native structural BIM element graph. The current work is the source-aware vector and paper-space CAD interpretation foundation.


## 12. Shared object ontology and annotation contract

ASTER's shared class vocabulary is registered in `data/curriculum/aster_drawing_object_ontology_v1.json`. It defines 16 object classes and six evidence states. The important distinctions include:
- architectural wall versus structural wall/core;
- architectural floor extent versus designed structural slab;
- door/window opening versus a load-bearing wall opening;
- a column or beam mark versus a verified structural member;
- footing geometry versus a verified foundation/support condition;
- reinforcement text versus checked reinforcement design.

Each object has expected source cues, the evidence needed to propose it and a confirmation rule. The annotation contract requires project and file identity, SHA-256, sheet, paper/model layout, source entity handles, class ID, evidence state, geometry and review status. Structural labels require qualified engineer verification before they can be accepted as training gold labels.

The ontology does not assert that all 16 classes have been automatically recognized. It is ASTER's target vocabulary and review contract. The current parser extracts a useful subset from the two CC0 teaching packages; raster vision, full topology, native IFC and reviewed element graph creation remain future steps.
