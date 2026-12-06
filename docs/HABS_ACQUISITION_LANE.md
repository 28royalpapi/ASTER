# HABS acquisition lane

This lane uses the Library of Congress Prints & Photographs Online Catalog JSON API to discover HABS records and retain archival TIFF drawing masters. The API is public and requires no key. It is deliberately separate from the Innerscene CC0 CAD lane.

## Rights and interpretation

The National Park Service states that materials created by the HABS/HAER/HALS programs are public domain. The workflow nevertheless checks item-level restriction metadata, retains the source item and resource URLs, and records the public-domain basis. HABS sheets are measured documentation of existing buildings; they are not automatically original issued construction drawings or verified structural design packages.

## Acquisition safeguards

- Only HABS collection records whose item description indicates a drawing, plan, elevation, section, detail or framing sheet are candidates.
- Original TIFF masters are retained; reduced service images are not substituted for archival masters.
- TIFF magic bytes, non-empty content and SHA-256 are checked.
- A source sheet is counted once; image derivatives do not create extra sheet counts.
- Human sheet classification and review remain pending until the drawing is inspected.
- Batches stop at 40 files or 500 MB and resume from manifest entries whose local files still exist.

Official references:
- Library of Congress PPOC API: https://www.loc.gov/pictures/api
- Library of Congress JSON API: https://www.loc.gov/apis/json-and-yaml
- NPS HABS/HAER/HALS rights statement: https://www.nps.gov/subjects/heritagedocumentation/collection.htm
- LOC measured drawing digitisation specifications: https://www.loc.gov/collections/historic-american-buildings-landscapes-and-engineering-records/about-this-collection/technical-information/
