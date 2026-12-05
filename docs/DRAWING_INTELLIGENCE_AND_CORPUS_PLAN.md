# ASTER Drawing Intelligence and Real-World Corpus Plan

## Why this work exists

ASTER must begin from the user's actual architectural document set. A multi-page PDF is not one picture: it may contain a site plan, several floor plans, roof plan, elevations, sections, schedules and details. The application must index every sheet, preserve its page identity, read the explicit level labels, and show page previews before attempting building interpretation.

Architectural and structural sets must be treated as separate but linkable sources. A matching floor label is only a first-pass coverage check; it does not prove that columns, beams, walls, foundations or openings align geometrically.

## Implemented in this branch

- Optional PDF intake using PyMuPDF, with page count, extracted text, per-page SHA-256 identity at file level and optional PNG page previews.
- Transparent first-pass labels for architectural/structural/civil/MEP/unknown discipline and floor, roof, foundation, column, beam, slab, reinforcement, elevation, section, schedule and detail sheets.
- Storey labels are detected only from explicit text; page order is not used as evidence.
- A ground-floor-only set is not automatically called a bungalow. ASTER marks it as a bungalow candidate only when an explicit ground-floor label and a roof-plan sheet are both found.
- Image-only pages remain unclassified and are flagged for visual review. This initial implementation does not run OCR or claim visual understanding.
- A first-pass architecture/structure level-coverage comparison reports unmatched levels for human review.
- Existing ASCII DXF support remains separate and unchanged.

## Real drawing corpus: 10,000 + 10,000

The current acquisition milestone is:
- 10,000 real architectural drawing sheets.
- 10,000 real structural drawing sheets.
- 2,000 paired architectural/structural project sets, counted inside the sheet targets rather than added to them.

These are acquisition targets, not current counts. A source counts only when the original file is retained under a licence that permits the intended ASTER use, it has provenance and a checksum, it passes file integrity and duplicate checks, and a reviewer confirms its drawing type and labels.

### Source research findings

The source register in ../data/drawings/source_registry.json records all evidence and permission gaps. Important findings:

- ResPlan describes 17,000 residential floor plans derived from public real-estate listings, with vector geometry and room graphs. The Kaggle page and embedded README show conflicting data-licence labels. It is blocked until maintainers clarify the exact data licence and rights to the source drawings.
- FloorPlanCAD reports 15,663 real residential/commercial CAD drawings, with SVG and PNG files. Its website says its CC BY-NC 4.0 licence covers annotations and the website, but the authors do not own the underlying drawings. This is not automatically a commercially trainable drawing corpus.
- CubiCasa5K is useful annotated floor-plan research data, but its upstream CC BY-NC 4.0 licence does not satisfy ASTER's commercial-product training requirement without separate permission.
- ArchCAD-400K reports 413,062 annotated chunks from 5,538 complete real-world CAD drawings selected from 11,917 industry-standard drawings. The paper is open access, but the underlying dataset's own terms and commercial training rights still need verification.
- A peer-reviewed multi-unit residential plan dataset reports 954 high-resolution images with wall/slab annotations; dataset access and training rights remain unverified.
- Two public structural drawing packages were identified for taxonomy and sheet-type reconnaissance. Neither is copied into ASTER because no reuse/training licence was established.

### Firecrawl-assisted collection and review flow

1. Search for project and institutional drawing archives with Firecrawl; retain the search query, result URL, retrieval time and source page.
2. Scrape the source's licence/terms page and, where necessary, the individual dataset landing page. A search result alone is never sufficient.
3. Reject or quarantine non-commercial, unclear, conflicting or third-party copyrighted drawings until written permission is obtained.
4. For eligible PDF drawing sets, capture the original PDF, source metadata, SHA-256 and retrieval date. Do not keep only detached screenshots.
5. Render each sheet, index page text and sheet metadata, and validate page labels against human review.
6. Link architecture and structure only when project identifier, revision and source evidence establish they are a true pair.
7. Split by building project/source before train/validation/test assignment to prevent near-identical sheets from leaking across splits.

Firecrawl search/scrape is used by the research operator during acquisition. The local ASTER runtime does not require a Firecrawl API key or make network calls; curated source files are imported locally after rights approval.

## Dataset schema and quality gates

Every drawing source record should include:
- original source URL, publisher/owner, project identifier and permission evidence;
- exact licence version, commercial-training permission, redistribution permission and attribution terms;
- source filename, SHA-256, file size, media type, retrieval date and revision;
- page number, sheet number, title, discipline, sheet class, level, scale, units and coordinate-system metadata where available;
- building type and storey count with the evidence page(s) supporting those labels;
- source class: original real drawing, reviewed annotation, derived vector geometry or synthetic teaching example;
- annotation author/reviewer, confidence, validation report and any unresolved issues.

Quality checks:
- PDF opens and page count is stable.
- Page previews can be rendered and are linked to the original page.
- Duplicate files and near-duplicate pages are detected before splitting.
- No page is classified only from page order or file name.
- Scanned/illegible pages are flagged; unverified OCR output is not accepted as a ground-truth label.
- Dimensions and units are preserved; values are never filled with zero because they are absent.
- One drawing set with several sheets remains grouped under one project/revision identity.
- A paired structural drawing set is not inferred from a similar architectural plan.

## Expanded course coverage

The structured course map is ../data/curriculum/aster_drawing_intelligence_curriculum_v1.json. It adds explicit teaching paths for architectural documents, storey and roof recognition, architectural geometry, structural drawing reading, architectural/structural coordination, structural analysis, existing-building diagnosis, geotechnical/foundation engineering, concrete/materials, steel/masonry/special structures, temporary works/4D construction, and jurisdiction/assurance.

The new course map extends the parent's 187 topics and 193 lessons. It does not claim those topics have been trained, and does not increase the existing 500,000 total target. The current parent specification records 59 generated examples; all example-generation work must be measured separately from authored lessons and quotas.

## Engineering boundary

This intake stage does not generate a structural design or predict the maximum service life of a building. Drawings alone cannot establish soil capacity, material strengths, reinforcement actually installed, construction quality, exposure, maintenance history or current condition.

ASTER may propose candidate structural systems only after it has sufficient reviewed architectural geometry, loads, site investigation, materials, applicable design basis and project constraints. Structural calculations must be performed by deterministic, validated engineering software and independently reviewed by a qualified engineer. Service-life assessment requires exposure and condition evidence and must report uncertainty; it must not be a single confident number derived from an image.
