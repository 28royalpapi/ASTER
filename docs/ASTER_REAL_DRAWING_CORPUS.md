# ASTER real drawing corpus and course expansion

## Why this work exists

The controlled SVG drawing generators are useful for deterministic software tests. They are not a substitute for real architectural and structural drawing sheets. ASTER therefore treats real project/source drawings as a distinct evidence stream. No synthetic SVG fixture is counted as a real drawing, and no catalogue title is treated as a verified visual annotation.

## Current real-source acquisition

The first acquisition lane uses Historic American Buildings Survey (HABS) and Historic American Engineering Record (HAER) files hosted on Wikimedia Commons. The collector:

1. Discovers file pages through HABS/HAER category membership.
2. Requests hidden Commons categories so rights categories such as PD-US-NPS can be examined.
3. Downloads only image files whose page has both an explicit public-domain usage label and a PD-US-NPS or PD-US-Gov rights category.
4. Preserves source page and original file URLs, author/credit/date metadata, dimensions, local image checksum, source grouping and the catalogue-based candidate class.
5. Writes a manifest and a separate audit. The output remains \`training_ready: false\`, \`annotation_ready: false\` and \`engineering_design_ready: false\`.

The standard command is:

\`\`\`bash
aster-collect-real-drawings \\
  --output-dir build/aster-real-drawings \\
  --max-assets 1000 \\
  --max-candidates 10000 \\
  --width 3840
\`\`\`

The GitHub Actions acquisition workflow has a 20-minute job timeout and uploads its source images, JSONL manifest and audit as an artifact. It does not commit downloaded image binaries into the source repository. A zero-download run is an explicit acquisition failure to investigate, not permission to silently fall back to synthetic images.

## Verified source-page leads

The Firecrawl discovery manifest is \`data/drawing_sources/firecrawl_discovered_real_drawing_sources_v1.json\`. It records candidate sources and their individual rights states.

- **Fort Benning Building No. 296, HABS GA-2392-A:** a real bungalow described as vernacular with Craftsman features. The six-sheet package links a floor plan, site/cover sheet, elevations and door/window details. The Commons page identifies NPS official-duty work and displays U.S. public-domain status. This is a promising real bungalow package for drawing reading, not a modern structural design reference.
- **National Orange Company Packing House, HAER CA-121:** a real industrial packing-house drawing package. The discovered floor plan belongs to an eight-sheet record with linked framing/truss details, elevations and sections. The Commons page identifies NPS official-duty work and U.S. public-domain status.
- **Amoureaux House, HAER MO-1113:** a basement floor and structural plan source, useful for reading foundation/basement drawing content.
- **Bugbee Ranch House, HABS TX-3528:** a six-sheet residential package with basement/first-floor and second-floor/elevation references; the source page identifies NPS official-duty work and U.S. public-domain status.
- **Lagos State Primary School, Nigeria (1976):** a real Nigerian architect's ground-floor/elevation/section drawing. The Commons file page records CC BY-SA 4.0 and a reviewed VRT permission, but this source is quarantined pending legal review of attribution, share-alike and model-training implications. It is not included by the U.S. public-domain-only collector.
- The NYPL six-storey apartment plan, Craftsman Bungalow PDF and several other search leads remain quarantined until territorial rights and the exact underlying drawing licence are resolved.

HABS/HAER public-domain status shown on Commons is U.S.-specific. Before worldwide commercial deployment, ASTER still needs legal review of the intended distribution territories. No source is granted global clearance by this registry.

## Important limits

The collector performs rights-screened image acquisition and metadata-only sheet candidate classification. It does **not** visually understand symbols, dimensions, structural function or load paths. It does not turn an image into a verified architectural or structural BIM model. It also does not infer member capacity, code compliance or service life.

The following are separate work stages and must not be conflated:

1. **Acquisition:** original image/PDF, rights and provenance.
2. **Page/sheet segmentation:** every page, sheet number, title block, revision, scale, view, project and floor.
3. **Visual annotation:** region boxes/polygons, dimensions, grids, walls, openings, columns, beams, supports, schedules, levels and cross-sheet correspondences.
4. **Independent review:** drawing-domain annotator plus an independent geometric/schedule oracle; uncertainty and conflicts retained.
5. **Training eligibility:** only after provenance, legal scope, annotation quality, project-family split, duplication and leakage audits.
6. **Engineering examples:** require code/source evidence and deterministic calculations checked against independent oracles. Historic drawing appearance alone is not design guidance.

For paired package learning, all sheets from the same project stay together in one split. ASTER must not place a floor plan in training and its corresponding section or structural detail in validation/test.

## PDF intake and building scope

ASTER's existing \`aster-pdf-intake\` writes page manifests and visual previews. The existing drawing-package assessor produces a floor matrix, retains per-page preview-image references and coordinates architectural plans with structural floor/framing plans. It deliberately requires whole-building scope confirmation and roof evidence before labelling a single ground-floor plan as a bungalow. A plan alone does not prove the building has only one storey, and a roof type must not be invented.

The PDF intake is an evidence/preview pipeline, not yet a general visual-recognition model. Scanned or image-only pages still need explicit OCR/visual review; arbitrary PDF-to-BIM reconstruction is not claimed complete.

## Teaching curriculum extension

The student path now has **21 courses and 237 lesson records**. Five applied courses were added:

- Existing-structure inspection, defect mapping, testing and service-life evidence.
- Structural repair, strengthening and rehabilitation.
- Construction quality, material testing, hold points and as-built deviations.
- Quantity measurement, unpriced BOQ, procurement and project controls.
- Integrated building case studies for bungalow, multi-storey residential, industrial and existing structural drawing sets.

The master topic catalogue now has 202 topics across 17 domains. At 10,000 records per topic, the *planned allocation* is 2,020,000 examples. This is a target, not a generated count. The five new quantity/project-control topics have per-topic quotas of 10,000; the total quota ledger now sums to 2.02 million. Actual generated examples, annotations and qualified reviews remain separately reported.

## Acceptance criteria before real-drawing fine-tuning

- Thousands of legally eligible original sheets across distinct projects and typologies, not thousands of crops counted as separate projects.
- Coverage across bungalow/single-storey, multi-storey residential, institutional/commercial and industrial/long-span buildings.
- Both architectural and structural disciplines; where possible, paired sets from the same project with plans, elevations, sections, roof/framing layouts, details and schedules.
- Per-sheet source/licence/checksum/author/date/revision metadata and project-family split identity.
- Human annotations with exact source page and region, normalized units, geometry and confidence.
- Explicit uncertainty/abstention cases: illegible scans, missing roof plans, contradictory revisions, unmatched levels, unsupported dimensions and unknown structural roles.
- Independent held-out evaluation by project family and a qualified drawing-domain review.
- A separate, licensed modern construction dataset for design computations; HABS/HAER historic records must not be used as contemporary code-compliance or member-capacity truth.

ASTER must never use an unreviewed architectural drawing to declare an architectural column structural, or use drawings alone to state a building's actual or remaining service life.

### Acquisition modes

The default CI job uses `--seed-only` to download the small set of individually Firecrawl-reviewed file pages first. This validates the actual image transfer and creates an auditable artifact without depending on a broad Commons category crawl. For a bulk HABS/HAER collection, run the workflow manually and enable `include_bulk_scan`; it crawls up to 10,000 page candidates and remains capped by the 20-minute workflow timeout. API rate-limit or image-host failures are written to the audit as source-acquisition blockers. The seed mode proves only that the named sample files can be acquired; it is not a substitute for the bulk target.


## First real-image acquisition result

The seed-only GitHub Actions run completed successfully on 5 December 2026. It downloaded **5 original image files** from individually checked HABS/HAER Commons pages into artifact `ASTER-real-HABS-HAER-drawing-assets` (artifact ID `15921157537`, run `47492660648`). The archive is 14,316,015 bytes and contains `manifest.jsonl`, `audit.json`, and five PNG sheets.

The five pages comprise two structural/foundation sheets, two architectural floor-plan candidates, and one bungalow elevation sheet. They represent four project families. The National Orange Company Packing House contributes the strongest paired case: its ground-floor plan (sheet 3 of 8) and framing-system/truss-details sheet (sheet 8 of 8) are from the same HAER project. The image files were visually checked as genuine technical drawing sheets, but they remain unannotated and are not training-ready.

The collector audit reported five unique asset IDs, no acquisition errors and a valid source-rights gate. It deliberately retained `annotation_ready: false`, `training_ready: false`, and `engineering_design_ready: false`. This is a first verified seed tranche, not the requested thousands; the optional bulk HABS/HAER category scan remains a separate 20-minute workflow operation. No model training was started.
