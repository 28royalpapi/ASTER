# ASTER Multi-Page Architectural PDF Intake

## Purpose and current boundary

`src/aster_core/pdf_drawing_intake.py` creates a page-by-page evidence package from a local architectural PDF. It extracts available text in layout mode, records page geometry/rotation, uses PDFium page-object information to estimate whether content is text/vector/raster-heavy, and renders a PNG preview for every successfully rendered page.

This is the document-intake stage, not a complete drawing-understanding model. It does not yet trace arbitrary PDF linework into wall/room geometry, recognise every door/window symbol, interpret dimensions geometrically, or create a structural design. Page classification is candidate evidence that must be checked against the rendered page.

## Implemented

- Every page is represented with page number, dimensions in PDF points, rotation, text-extraction state and render state.
- Layout-preserving text extraction captures drawing-title clues, likely sheet numbers, revisions, floor names, view types and facade labels.
- Text/path/image page-object counts are collected through PDFium. Large raster-image candidates and low-text pages are flagged for visual review or OCR.
- Every render is written as `pages/page-0001.png`, etc., and referenced in the JSON manifest.
- Vector path candidates are written to `pages/page-0001-vectors.json`. Cubic Bezier segments are flattened with a configurable bounded subdivision count, and object transforms are applied to place points in page coordinates.
- The manifest records path object count, extracted subpath/segment/vertex totals, extraction status and the sidecar reference for each page.
- Source PDF SHA-256 and per-page text SHA-256 are recorded.
- Duplicate sheet-number candidates and duplicate extracted-text pages are reported; they are not silently discarded.
- One identified floor-plan page produces `storey_confirmation_required` and a question asking whether the supplied plan represents the entire building or only one floor.
- All pages that fail extraction or rendering remain in the manifest with explicit failure states.
- Raw PDF page content streams above a configurable safety limit are not text-extracted; the page is still rendered and retained.

## Install and run

Install the optional PDF dependencies:

```bash
python -m pip install -e ".[pdf]"
```

Run intake on the entire drawing package:

```bash
aster-pdf-intake --input drawings/architectural-package.pdf --output-dir build/drawing-intake --dpi 150
```

Useful outputs:
- `build/drawing-intake/drawing-intake-manifest.json` — page/sheet/view/floor candidate evidence.
- `build/drawing-intake/pages/page-0001-vectors.json` — raw PDFium path geometry for page 1, if the selected PDFium binary exposes the required APIs.
- `build/drawing-intake/pages/page-0001.png` — visual review of the first page.

## Page and floor interpretation policy

The classifier recognises explicit text such as `GROUND FLOOR PLAN`, `FIRST FLOOR PLAN`, `SECOND FLOOR PLAN`, `ROOF PLAN`, `FRONT ELEVATION`, `REAR ELEVATION`, `SECTION` and `DETAIL`. It may find more than one floor label on an elevation or section; this records candidates, not the scope of that view. A rear elevation is not automatically a rear view of the ground floor. Storey associations require drawing-level evidence and later user/source verification.

A single floor-plan page is not treated as proof of a single-storey building. The application must ask whether there are upper floors and allow the user to add or duplicate a level.

## PDF dependencies and licence/packaging notes

- `pypdf` (BSD-3-Clause) parses text and offers layout-mode extraction. Its documentation notes that image-only/scanned pages may return little or no text; those pages need OCR or visual interpretation. It also warns that large content streams can consume significant memory, so ASTER applies a configurable per-page stream-size limit.
- `pypdfium2` (Apache-2.0 OR BSD-3-Clause) supplies PDFium rendering and page-object inspection. PDFium uses a BSD-style licence, but its bundled dependencies have additional licences that need to accompany binary distributions. The exact chosen wheel/build and its `BUILD_LICENSES` must be audited for each desktop package.
- Pillow is used to persist PDFium bitmaps as PNG previews.

The same Python intake API is used on Windows, Linux and macOS. The exact wheel availability and bundled binary notices must be checked in the final release/package pipeline for each supported OS.

## Not yet implemented

1. OCR for image-only/scanned plans.
2. Automatic orientation inference from north arrows, entrances and facade geometry.
3. Reliable extraction of all text bounding boxes and dimensions into coordinate-linked architectural entities.
4. Semantic interpretation of vector paths into wall centrelines, wall thicknesses, doors, windows, room boundaries, dimensions, stairs and roof elements.
5. CAD/BIM round-trip conversion and full IFC serialization.
6. Automatic structural analysis/design, reinforcement design, foundation sizing or remaining-service-life prediction.

These limitations are deliberate: ASTER must not turn page-title guesses or low-confidence visual detections into structural design inputs.

## PDF vector path extraction

Where the selected pypdfium2/PDFium binary exposes the required raw path API, ASTER writes a page vector sidecar. It enumerates path page objects and reads their move, line and cubic Bezier segments. Three consecutive Bezier points are interpreted as two control points plus an endpoint and flattened with a configurable subdivision count. The object's current transform is applied before points are written in PDF page coordinates.

This is geometry extraction, not architectural recognition. A single path could be a dimension line, hatch, door swing, title-block graphic or wall edge. PDF page coordinates are points (commonly 1/72 inch), not millimetres. The sidecar explicitly records `scale_status=unknown`; an engineering dimension or a trusted drawing scale must be used to calibrate and verify the page before geometry becomes a dimensioned BIM input.

Resource limits bound path-object count, segment count, vertex count and Bezier subdivisions. If the PDFium binary lacks a required raw function, the page still has its raster preview and manifest record, and the sidecar states `unsupported_pdfium_api` rather than pretending vector geometry was extracted. See `data/schemas/aster_pdf_vector_sidecar_v1.schema.json`.

## Verified scale calibration and wall-boundary candidates

Raw vector paths cannot be used as dimensions: they are expressed in PDF page points. The separate `aster-calibrate-pdf-vectors` command requires a user/source-verified known dimension and two corresponding page/model point pairs. It creates a uniform scale + rotation + translation mapping to millimetres.

The calibration may include additional independent control points. ASTER calculates the residual in millimetres for each control. With no controls, output is preview-only (`calibrated_pending_independent_check`) and blocked from candidate generation. If any control residual exceeds the configured tolerance, the calibration is rejected.

After a successful independent control-point check, `aster-pdf-wall-candidates` compares calibrated vector line segments and finds possible parallel wall-boundary pairs within a configurable thickness range and overlap criteria. It reports candidate centreline, estimated separation, overlap ratio and source segment IDs. A CPU comparison cap bounds the quadratic pair search.

Example command sequence:

```bash
aster-pdf-intake --input drawings/architectural-package.pdf --output-dir build/drawing-intake
aster-calibrate-pdf-vectors --sidecar build/drawing-intake/pages/page-0001-vectors.json --calibration project/calibration-page-1.json --output build/page-1-calibrated.json
aster-pdf-wall-candidates --calibrated build/page-1-calibrated.json --output build/page-1-wall-candidates.json
```

Wall candidates are not confirmed wall elements. Dimension lines, door/window outlines, hatching and annotations can generate false positives. The user/reviewer must correlate them with room layout, dimensions, symbols, facade drawings and structural evidence before creating semantic BIM walls. The supplied thickness interval is a search filter, not a code or blockwork specification.

## Current PDF-to-wall-candidate pipeline

The stages are deliberately separated so every transformation has an auditable source and a review gate:

1. PDF intake records every page and renders previews.
2. PDFium extraction writes vector paths in page coordinates; no scale or element semantics are assumed.
3. A user/source-verified known dimension maps page points to millimetres; independent control points check the calibration residual.
4. The wall-boundary detector compares line segments for angular alignment, plausible spacing, overlap and near-constant separation.
5. Candidate results preserve both source boundary IDs and a proposed centreline/thickness for human review.

Only a candidate with an accepted human decision, confirmed storey, checked openings, room arrangement, scale, source revision and material/specification data should be promoted into the canonical architectural BIM input.

### Calibration command

The calibration JSON contains page_number, dimension_id, source_reference, verified_by_user=true, page_point_a_pt/page_point_b_pt, model_point_a_mm/model_point_b_mm, max_control_residual_mm and one or more independent control_points. A missing control point produces preview-only output; an excessive residual rejects the calibration.

### Wall candidate command

The detector defaults to a 75–450 mm geometric separation search range, a 1.5 degree parallel tolerance and an overlap threshold. Those are configurable screening parameters only. They do not specify blockwork thickness or prove a wall type. The detector limits pair comparisons to avoid unbounded quadratic work on very dense drawings.

All candidate centre lines and estimated thicknesses remain provisional. Window/door outlines, dimensions, furniture, hatch patterns and other graphics may create false positives. It does not identify structural load-bearing status or calculate member sizes.


## Human review and promotion into semantic BIM

Wall-boundary candidates are not added to the building model automatically. A decision JSON must explicitly accept or reject each reviewed candidate. An accepted wall requires a target storey, unique wall ID, wall height, wall thickness (or explicit confirmation of the estimated separation), inside/outside classification, and a facade label for external walls. Material can be recorded, but load-bearing status remains unknown unless a later structural analysis establishes a supported classification.

Door/window openings may be attached only with explicit IDs, kinds and dimensions; the canonical BIM generator then checks that they fit the host wall and do not overlap. The promotion path never creates structural columns, beams, foundations or reinforcement.

Example decision file:

\`\`\`json
{
  "decisions": [{
    "candidate_id": "WALL-PAIR-...",
    "decision": "accept",
    "confirmed_by_user": true,
    "storey_id": "GF",
    "wall_id": "GF-W-01",
    "wall_height_mm": 2850,
    "wall_thickness_mm": 225,
    "exterior": true,
    "facade": "front",
    "material": "blockwork-specification-pending"
  }]
}
\`\`\`

Run the promotion command:

\`\`\`bash
aster-accept-pdf-walls --project build/architectural-project.json --candidates build/page-1-wall-candidates.json --decisions project/wall-decisions.json --output build/architectural-project-reviewed.json
\`\`\`

The output is a new canonical architectural BIM project JSON. It retains the original project and adds only accepted walls, reports rejected and pending candidate IDs, and preserves a source reference to the PDF page and vector candidate. It is still an architectural model: load-bearing status remains unknown and structural design checks have not been run.



## Room and space boundary candidates

The same calibrated vector sidecar can be screened for closed polygon loops that fall within a configurable floor-area/perimeter range. ASTER calculates candidate polygon area, perimeter and bounding box and rejects open paths, self-intersecting polygons, tiny symbols and exceptionally large loops. These are only room-boundary candidates: title blocks, shafts, furniture, hatches and detail outlines can also be closed polygons.

A candidate must be explicitly accepted with a room-use label and storey. The accepted polygon becomes an `IfcSpace` in the semantic BIM model, where ASTER calculates the room floor area, perimeter and volume from the confirmed boundary and height.

Commands:

```bash
aster-pdf-space-candidates --calibrated build/page-1-calibrated.json --output build/page-1-space-candidates.json
aster-accept-pdf-spaces --project build/architectural-project.json --candidates build/page-1-space-candidates.json --decisions project/space-decisions.json --output build/architectural-project-with-spaces.json
```

Decision records must include candidate_id, decision=accept, confirmed_by_user=true, storey_id, space_id, room_use and height_mm. Rejected and unreviewed candidates are retained in the report. Do not infer occupancy category, imposed floor load, fire compartment or structural diaphragm action from a room name alone.

