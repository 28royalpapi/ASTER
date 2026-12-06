# ASTER Drawing Corpus Acquisition — Three Targets Only

**Scope of this phase:** 10,000 real architectural sheets, 10,000 real structural sheets, and 2,000 verified architectural/structural project pairs. Other courses and curriculum expansion are deliberately out of scope.

The machine-readable quotas and progress counters are in `data/drawings/corpus_targets_v1.json`. The source register is `data/drawings/source_registry.json`.

## The three targets

| Collection | Target | Count unit |
|---|---:|---|
| Architectural drawings | 10,000 | Unique real drawing sheets |
| Structural drawings | 10,000 | Unique real drawing sheets |
| Paired building projects | 2,000 | Same-project, same-revision architecture + structure sets |

The 2,000 paired projects are a subset of the two 10,000 sheet targets. They are not an additional 4,000 sheets. A pair must be proven by project identity, title blocks, revision and level/grid references; visual resemblance is not enough.

A PDF containing 15 actual drawing sheets can contribute 15 sheets after page review. A PNG exported from one of those same pages is another representation, not a second drawing. Cover pages, blank pages, photographs and duplicated revisions do not count.

## Source research completed

### Architectural and existing-building drawings

**HABS / HAER / HALS — Library of Congress**

The Library of Congress describes more than 581,000 measured drawings, large-format photographs and written histories for more than 43,000 historic structures and sites. Its archive includes houses, schools, industrial buildings, bridges, civic buildings and infrastructure. Many images are digitised. This is a strong real-world source for architectural plan, elevation, section and engineering-document recognition.

Rights are conditional, not blanket permission. The LOC advisory states that there are no known restrictions on images made by the U.S. Government, while images copied from other sources may be restricted. Every item must be checked. The collection must also be labelled accurately: HABS measured sheets document existing buildings and are not automatically original construction/approved design drawings.

A 14-sheet pilot project was identified:
- Project: HABS-CT0332, Mark Twain House
- Sheets include basement, first, second and third floors, attic, roof, elevations and sections
- [Project record](https://www.loc.gov/pictures/collection/hh/item/CT0332/)
- [Drawing-only item index](https://www.loc.gov/pictures/search/?q=Drawing%3A%20ct0332&fi=number&op=PHRASE&va=exact&co%20=hh&st=gallery&sg%20=true)

These 14 sheets are discovered candidates only. They have not been downloaded, checked one by one for source/rights, or included in the accepted count.

**Library of Congress Architecture, Design & Engineering Drawings**

The catalogue describes about 40,000 drawings in roughly 3,900 records. It contains real historical house, commercial, institutional and structural drawings. A structural framing plan was identified:
- Item: 95860786, *Architectural drawing for framing of a building*
- [LOC item](https://www.loc.gov/pictures/collection/ade/item/95860786/)
- Rights metadata says “No known restrictions on publication.”
- The resource record exposes a high-resolution TIFF, but this sample has not been downloaded or counted.

The collection's availability snapshot showed 617 records with larger images available anywhere, 1,184 whose larger images are only available at the Library of Congress, and 2,276 not digitised. This source therefore requires item-by-item rights and off-site availability screening.

**Other well-known floor-plan datasets remain gated**

- ResPlan reports 17,000 plans derived from public real-estate listings, but the Kaggle data card and embedded README show conflicting licence terms.
- FloorPlanCAD reports 15,663 real-world CAD drawings, but the project says its authors do not own the underlying drawing copyright; its CC BY-NC 4.0 annotations licence does not transfer drawing copyright.
- CubiCasa5K is CC BY-NC 4.0 and is not suitable for commercial ASTER training without separate permission.
- ArchCAD-400K reports 5,538 complete industry drawings, but an open paper does not prove the underlying CAD drawings are licensed for commercial ML training.

These candidates do not count until the underlying drawings are cleared for the intended use.

### Structural drawings

**PN Engineering Datasets**

Six real reinforced-concrete drawing packages were found on the publisher's Hugging Face organisation:

| Package | Publisher-declared unique drawings |
|---|---:|
| RC Columns V1 | 50 |
| RC Walls V1 | 25 |
| RC Precast Columns V1 | 25 |
| RC Foundations V1 | 25 |
| RC Beams V1 | 25 |
| RC Walls V2 | 25 |
| **Total declared** | **175** |

The individual `LICENSE.txt` files use the CEDL — Commercial Engineering Dataset License (Extended). They expressly permit commercial use and internal AI/ML/OCR/BIM training. They prohibit raw-dataset redistribution and public reposting. The files are stated to be for training/research, not construction use.

Important retrieval finding: the current Hugging Face mirrors expose only small preview subsets in their dataset viewers and repository trees; the repositories inspected do not expose all of the PDF/PNG files described by the data dictionaries. The published 175-sheet count is therefore a declared package total, not a locally downloaded or checksum-verified ASTER total. The complete packages must be obtained from the publisher and kept in private licensed storage, not copied into this public GitHub repository.

Publisher: [PN Engineering Datasets](https://huggingface.co/PNEngineeringDatasets). The dataset documentation lists a contact for full/bulk packages.

**Other structural reference packages**

A small number of public procurement structural PDFs were identified for sheet taxonomy (foundation plans, columns, beams, roof framing and specifications), but no commercial AI training permission was established. They are reference leads only and must not be ingested until the owner grants permission.

## Pairing target — 2,000 projects

This is the most important quality constraint. A project pair is not an architectural sheet found near a structural sheet on the internet. It must be the same real building/project and compatible revision.

Each pair requires:
1. Same project name or identifier, site and building.
2. Architecture and structure title blocks with matching project and revision/issue evidence.
3. An architectural sheet index and structural sheet index (where available).
4. Compatible floor levels, grid references and datums.
5. At least one manual project-level pairing review.
6. Commercial training permissions for both sides of the pair.

The primary acquisition route is permission-based collection from architecture/engineering consultancies, developers, public estate/facilities teams and project owners. Seek complete multi-discipline drawing packages with a written right to use the sheets for commercial AI training. Keep unpaired packages in their respective 10,000-sheet collections; do not invent a pair.

The machine-readable quotas distribute the 2,000 sets across single-storey houses, duplexes, apartments, commercial, institutional, industrial and high-rise/special projects.

## Crash-resistant collection method

Large collection work must not run as one giant crawl or one giant output. The acquisition contract sets hard limits:
- At most 20 source documents per batch.
- At most 250 pages per batch.
- At most 500 MB per batch.
- Stop at whichever limit is reached first.
- Save the source URL, licence evidence, project ID, revision, file path, page index and checksum after every completed file.
- Resume from the last checksum-confirmed file.
- Keep discovery, rights review, download, visual inspection and indexing as separate stages.
- Store raw licensed files in private storage. Public GitHub receives only code, metadata and references unless redistribution is explicitly permitted.

This avoids repeating downloads after a crash and prevents large multi-page document jobs from exhausting one process or tool call.

## Honest progress as of 2026-12-05

| Measure | Accepted / acquired |
|---|---:|
| Architectural sheets | 0 / 10,000 |
| Structural sheets | 0 / 10,000 |
| Verified paired project sets | 0 / 2,000 |

There are now real source candidates and a 14-sheet architectural pilot project plus one structural framing reference identified. The six RC packages declare 175 structural drawings and offer a commercial training licence, but full bulk availability and file-level checksums still need verification. Discovered sources and published package claims are deliberately not presented as acquired files.

The next acquisition action is to obtain the full PN Engineering packages and begin the HABS/HALS per-sheet rights-screened architecture batch, while opening a dedicated permission-based paired-project collection. The accepted counts move only after the original file is present, rights are cleared, checksums pass and sheet labels are reviewed.
