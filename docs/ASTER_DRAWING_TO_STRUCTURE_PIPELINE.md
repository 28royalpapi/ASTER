# ASTER drawing-to-structure workflow

## Order of operations

1. Import the whole architectural PDF. Record its hash and inspect/render every page.
2. Show the page previews and classify floor plans, roof plans, elevations, sections, details and schedules.
3. Build the floor matrix from explicitly labelled floor-plan pages. Keep roof sheets separate from occupied floors. Elevation labels corroborate levels but do not prove that a floor-plan sheet exists.
4. Ask whether a single supplied ground-floor plan represents the whole building. Do not call it a bungalow without complete scope confirmation and roof evidence.
5. Import structural drawings separately. Coordinate floor-by-floor grids, member marks, beam/column/slab layouts, openings, sections, schedules, supports, details and revisions.
6. Propose structural system candidates only after architecture is understood. Distinguish primary frame columns, facade supports and architectural features through structural GA, schedules, continuity, sections, connections and load-path analysis.
7. Run deterministic engineering calculations only with verified project actions, materials, ground data, boundary conditions and the exact adopted code edition/amendments/National Annex.
8. Produce reviewed calculation and drawing packages for qualified structural-engineer review. Do not issue construction approval.

## This implementation

The new \`aster-assess-drawing-packages\` command consumes the existing per-page PDF intake manifests. It produces a per-level matrix linking architectural and structural pages to their PNG preview paths, flags unmatched levels and keeps all original page inventory records.

Example:

\`\`\`bash
aster-pdf-intake --input project/architecture.pdf --output-dir build/architecture
aster-pdf-intake --input project/structure.pdf --output-dir build/structure
aster-assess-drawing-packages \\
  --architectural-manifest build/architecture/drawing-intake-manifest.json \\
  --structural-manifest build/structure/drawing-intake-manifest.json \\
  --whole-building-scope unknown \\
  --output build/drawing-package-assessment.json
\`\`\`

For architecture-only intake, omit \`--structural-manifest\`. If one plan page is supplied, ASTER asks whether it is the complete building. The confirmation only settles scope; it does not verify structural adequacy.

The existing intake counter was corrected so floor labels appearing only on elevations or sections are not counted as separate floor-plan storeys. This is important: a rear elevation showing ground and first-floor levels does not prove that a first-floor plan sheet is present.

## Roof, bungalow and storey logic

A bungalow is only a candidate when the package contains one above-grade ground-floor plan level, the user confirms that the supplied plan represents the complete building, and roof evidence is present. One page alone is not proof of a bungalow. A confirmed single-storey plan without a roof sheet remains roof-form-unknown.

## Structural design and lifespan boundary

The report does not design a structure. A proposed structural scheme must be checked for load path, stability, drift, robustness, supports/restraints, connections, foundations, soil conditions, loads, materials, constructability and the exact adopted code basis.

Design working life is a project requirement checked against the governing design basis and durability provisions; ASTER must not invent a maximum number of years. Remaining service life of an existing structure cannot be inferred from drawings alone. It requires condition surveys, defects, material testing, environmental exposure, repairs/alterations, maintenance history and qualified assessment.

## Real drawing source research and permissions

Source register: \`data/datasets/aster_drawing_source_registry_v1.json\`.

- **FreeFarmhouse / Jay Osborne** publishes architectural drawing and CAD files and describes the work as CC BY-SA 3.0, which permits commercial adaptation subject to attribution and share-alike. Its American Farmhouse PDF is a promising first package, but individual asset rights still need to be confirmed before ingestion.
- **ResPlan** contains 17,000 residential vector floor plans. The current Kaggle dataset card says CC BY-NC-SA 4.0, so it is blocked from a commercial ASTER corpus unless the authors grant separate permission. The arXiv paper licence does not override the dataset licence.
- **FloorPlanCAD** reports 15,663 real CAD floor plans, but the dataset page says the authors do not own the underlying drawings. Its CC BY-NC licence covers annotations and the website, not blanket commercial reuse of the drawing source files.
- **Mendeley low/mid-rise RC dataset** declares CC BY 4.0 and contains 8,747 procedurally generated structural layouts plus lateral-response data. It is supplemental structural-layout/analysis data, not real structural drawing-sheet imagery.
- **IOM structural PDF** and the community-reported **PNED** drawing sets are rights-unverified leads and are not included in training.

No third-party images have been downloaded or used for training in this change. Public access is not equivalent to permission. The register stays fail-closed until the licence covers the underlying content and commercial training.

## Remaining work

- OCR and visual understanding for scanned/image-only drawings.
- Multi-viewport recognition and coordinate-linked dimensions.
- Semantic extraction of walls, rooms, openings, grids, columns, beams, slabs, sections and rebar across arbitrary sheets.
- Actual architectural BIM reconstruction and structural GA generation.
- Structural alternative design and deterministic member/foundation checks.
- Bulk collection of real structural drawing sets whose underlying rights explicitly allow commercial use.
- Qualified engineer review, independent drawing oracles, and whole-project held-out evaluation.

Synthetic vector drawings remain useful for controlled tests, but they do not replace varied real project drawing packages and engineer-verified ground truth.


## Additional high-value image datasets found on 4 December 2026

- **ArchCAD-400k** has a gated first release advertised as 40,000 multimodal drawing slices (raster, SVG, JSON, Q&A and point clouds), with semantic labels for walls, concrete/steel columns, concrete/steel beams, foundations, piles and rebar. It is valuable for visual primitive recognition and linking raster to vector semantics, but it is not a collection of complete multi-page project packages. The Hugging Face dataset access gate says non-commercial use only; the paper's CC BY 4.0 does not supersede this dataset restriction.
- **PN Engineering Datasets** advertises real RC foundation, beam, column, precast-column and wall packs. Each listing describes 25 high-resolution PNGs and 25 PDFs plus a README/licence. The seller explicitly claims AI training and commercial model use are allowed inside the buyer's own models/tools, while raw image/data redistribution and resale are prohibited. This is the first structural-drawing image pack found whose listing explicitly addresses commercial AI training. However, the underlying engineering-office drawing rights and the actual included licence file have not been independently verified. It is marked pending seller confirmation, not approved for ingestion or purchase.

The next acquisition gate for this seller is a written confirmation that it owns or is authorised by the originating engineering office to license these anonymised drawings for commercial model training, including resulting model weights; that attribution requirement and all restrictions are clear; and that the supplied README/LICENCE matches the listing. The packs are member/detail datasets, not complete paired architecture-plus-structure building packages.


## Rights-cleared real drawing cases added to the formal drawing course

The new case index `data/datasets/aster_real_drawing_reference_cases_v1.json` links eight case families and 14 per-item asset records. **Sixteen assets passed the per-item CC0/source-page check after checking all seven located A-sheets in the two-storey set**; the three not-yet-located sheets A-02, A-05 and A-06 are not invented or counted and are excluded from the rights-cleared source record until their individual pages are checked.

- Real 3-bedroom bungalow drawing, 14 x 11 m, with roof type, plan, room schedule, dimensions, north arrow and a section visible from the same sheet.
- Real 5-bedroom single-storey plan, 22 x 13 m, with wall thicknesses, room schedule, grids and dimensions (but no roof plan/elevations supplied on that page).
- Partial multi-sheet 4-bedroom two-storey architectural package: 7 identified A-sheets of advertised 10; do not fill the missing A-02/A-05/A-06 sheets by guessing.
- RC residential structural column layout and schedule.
- Three related masonry structural sheets: ground/first-floor plans, first-floor slab reinforcement, stair structure.
- Timber-house foundation structural plan.
- Industrial factory ground/site plan, production hall, stores, two-storey office and 6 m column grid (architectural/site layout; not a structural frame package).
- General structural notes sheet, instructional only.

The per-item pages display CC0 and "Source: Innerscene - original model"; library terms say contributors warrant creation/rights and dedicate submitted files to CC0. The rights gate applies to the selected individually verified files only, not every item in the catalogue. Asset file downloads and local SHA256 verification have not yet been performed.

Four additional lessons DR-23 through DR-26 formally add these real drawing labs to C00. They are source-linked practice, not completed model training or engineer-reviewed ground truth.
