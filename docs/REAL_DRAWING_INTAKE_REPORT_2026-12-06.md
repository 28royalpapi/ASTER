# ASTER Real Drawing Intake Report — 6 December 2026

## Executive result

**Newly acquired into the ASTER intake branch: 41 original CC0 DXF drawing sheets and 41 validated PNG previews.**

The drawings are indexed in the existing architectural, structural and combined drawing curriculum. The original vector CAD files are retained unchanged; each image is a separately rendered derivative. All 41 originals passed the source-content checks, all 41 previews rendered successfully at 300 DPI, and the renderer reported zero failures.

| Measure | Verified result |
|---|---:|
| Original DXF drawing sheets acquired | **41** |
| Architectural sheets | **17** |
| Structural sheets | **23** |
| Combined architecture/structure sheets | **1** |
| Validated PNG previews | **41** |
| Preview render failures | **0** |
| Original DXF bytes | **5,412,401 bytes** |
| PNG preview bytes | **6,810,939 bytes** |
| Source asset/project groups | **15** |
| Confirmed matched architecture + structural project sets | **0** |

The PNG derivatives are not additional drawing sheets and are not counted again against the drawing-corpus target.

## What the 41 new drawings cover

### Architectural — 17 original sheets

| Building type / drawing family | Sheets | Classification and notes |
|---|---:|---|
| Three-bedroom bungalow | 2 | Two separate single-storey bungalow examples |
| Four-bedroom duplex | 5 | One two-storey set: ground floor, first floor, roof plan, elevations and section |
| Five-bedroom duplex | 5 | One two-storey set: ground floor, first floor, roof plan, elevations and section |
| Health post | 2 | Single-storey institutional/healthcare plan, section and room schedule |
| Factory | 1 | 56 × 40 m industrial site and floor plan; production hall, office block and loading yard |
| Warehouse / godown | 1 | 30 × 20 m warehouse plan with loading dock |
| Separate four-bedroom house | 1 | First-floor sheet A-03 from a ten-sheet two-storey house set; **incomplete set** |
| Raised Scandinavian cabin | 1 | Combined plan-and-section sheet with screw piles, slab, columns, walls and roof; counted under combined discipline |
| **Total** | **17 architectural + 1 combined** | The combined cabin sheet is separated from the 17 architecture-only sheets |

### Structural — 23 original sheets

| Structural building family | Sheets | Known scope |
|---|---:|---|
| Reinforced-concrete house, 10 × 12 m model | 6 | Foundation, columns/schedule, first-floor beams, slab reinforcement, roof slab and typical beam/column/slab details; storey count not established |
| Masonry house, 9 × 10 m model | 4 | Foundation, ground/first-floor structural plans, slab reinforcement and stair structure; two-level house |
| Timber house, 12 × 9 m model | 5 | Foundation, floor framing, wall framing elevations, roof framing and typical section; storey count not established |
| Steel circular pavilion, 12 m | 4 | Roof framing, foundations, connection details and section |
| Timber circular pavilion, 8 m | 3 | Structural plan, details and section |
| Concrete circular pavilion, 16 m | 1 | Column/beam layout and section |
| **Total** | **23** | Structural examples across RC, masonry, timber, steel and concrete |

## Classification totals for the new intake

| Classification | Original sheets |
|---|---:|
| Explicit bungalow / single-storey residential | **2** |
| Two-storey duplex | **10** |
| Other two-storey residential example | **1** |
| Single-storey healthcare / institutional | **2** |
| Industrial factory | **1** |
| Industrial warehouse | **1** |
| Raised cabin / special residential | **1** |
| RC house, storey count unknown | **6** |
| Two-level masonry house | **4** |
| Timber house, storey count unknown | **5** |
| Steel circular pavilion | **4** |
| Timber circular pavilion | **3** |
| Concrete circular pavilion | **1** |
| **Total** | **41** |

Do not infer a storey count for the RC or timber structural examples from their structural sheet labels alone. The separate A-03 first-floor drawing is evidence of an upper floor in that source project, but one sheet does not complete the ten-sheet package.

## Existing inventory kept separate

The work before this intake had two earlier acquisition lanes:

| Earlier source lane | Previously acquired originals | Discipline / limitations |
|---|---:|---|
| HABS / historic measured building drawings | 66 TIFF sheets | Architectural measured/as-built documentation; historic building records rather than modern issued design packages |
| Private Hugging Face structural-detail set | 23 PNG images | Generic foundations, beams, columns and walls; internal training use allowed under its stated licence, raw public redistribution is restricted |
| **Earlier total** | **89** | Kept separate from the 41 new CC0 DXF sheets |

Across these separately tracked lanes plus this new intake, the current working inventory is **83 architectural originals, 46 structural originals and 1 combined-discipline original**. The 23 private structural images are not in this public GitHub intake folder. If their separate rights/storage restrictions change, update their inventory record rather than copying them into this branch.

The earlier Chinese Detached House dataset is also excluded from these sheet totals: it contains 318 low-resolution 64 × 64 semantic floor-plan label images and masks, not 318 full-resolution construction drawing sheets. Its structural MATLAB payload was not present in the ZIP that was inspected.

## Project pairing: no confirmed architecture–structure pairs yet

The 15 source groups include coherent multi-sheet architectural sets and coherent structural sets. However, the architectural duplex sets and the RC/masonry/timber structural sets are separate Innerscene models. Similar building labels, room counts or dimensions do not prove that they represent the same project.

Therefore:
- **Matched architectural + structural project sets verified: 0**
- **Combined-discipline source sheets: 1** — the cabin plan-and-section sheet shows architectural and support-system information together, but it is not a matched multi-sheet project package.
- The 4-bedroom A-03 source set is incomplete; only one of its ten advertised sheets has been acquired.

## Source rights and engineering-use limits

Each acquired DXF's raw source text was checked for the embedded statement that the file is dedicated to the public domain under **CC0 1.0 Universal**. That notice is retained inside the original DXF. The asset manifest records the source item page, source download URL, licence evidence, byte count, SHA-256 checksum, local path, discipline, building classification, view type and project group.

These files are genuine, source-authored CAD drawing assets; they are **not all verified real-world issued construction documents**. Some are expressly described as generic models or not for construction. No engineer has yet reviewed every drawing for completeness, dimension consistency, technical correctness or fitness for a real project. They are learning/reference data only and must not be used as approved design or construction instructions.

## What is actually implemented in ASTER

- 41 original DXF vector files committed under `data/drawings/acquired/innerscene_cc0/`.
- 41 PNG previews rendered from original DXF modelspace at 300 DPI using the ezdxf drawing add-on and Matplotlib.
- Source manifest with checksums and item-level CC0 evidence.
- Curriculum asset index mapped to architecture, structural and architecture–structural coordination teaching courses.
- Acquisition summary and a contact sheet of the rendered previews.
- Repeatable DXF-to-PNG rendering workflow for future acquired DXF files.

The renderer is based on the ezdxf drawing add-on's documented DXF recovery/audit and Matplotlib export workflow. Its known limits include top-view rendering for 3D entities; the previews are 2D drawing views, not 3D engineering models.

## Remaining gaps and next steps

1. Acquire more independent architectural and structural drawing families, especially complete matching architecture/structure project packages.
2. Add more building types: apartments, schools, hospitals, commercial buildings, industrial plants, stadiums and historic projects.
3. Human-review each sheet for title block, scale, units, view type, building level, geometry and technical correctness.
4. Build verified project-level pairing and annotation. Current group labels are source groupings, not proof of cross-discipline matches.
5. Generate labelled curriculum examples from these sources only after visual review; the 500,000-example training target is not complete and model training has not started.

## Repository locations

- Original CAD + previews: `data/drawings/acquired/innerscene_cc0/`
- Source manifest: `data/drawings/acquired/innerscene_cc0/manifest.jsonl`
- Acquisition summary: `data/drawings/acquired/innerscene_cc0/acquisition_summary.json`
- Curriculum asset index: `data/curriculum/aster_real_drawing_examples_v1.json`
- Contact sheet: `data/drawings/acquired/innerscene_cc0/previews/contact_sheets/innerscene_all_drawings.jpg`
- Drawing-intelligence curriculum: `data/curriculum/aster_drawing_intelligence_curriculum_v1.json`

**Status: real source acquisition and image previewing completed for this 41-sheet pilot; human validation, matched-project acquisition and training-example generation remain outstanding.**
