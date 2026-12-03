# PDF Intake Dependency and Licence Audit

Reviewed on 2 December 2026. This is a dependency-selection note, not a legal opinion or final binary bill-of-materials.

| Dependency | Proposed role | Upstream licence evidence | Distribution condition |
|---|---|---|---|
| [pypdf](https://github.com/py-pdf/pypdf) | PDF metadata, layout text extraction and page traversal | BSD-3-Clause | Include upstream copyright and licence notices in third-party notices. |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) | PDFium bindings, page rendering and page-object inspection | Apache-2.0 OR BSD-3-Clause | Inspect the exact wheel/build. Include PDFium licence and all bundled dependency licences with binary distributions. |
| [Pillow](https://github.com/python-pillow/Pillow) | Save PDFium bitmaps as PNG preview pages | HPND (Pillow licence) | Include its required notices in the third-party licence bundle. |

## Important implementation details

- pypdf layout extraction is text-only, not OCR. Image-only pages may return minimal or empty text.
- pypdf parsing of a large uncompressed page content stream can consume substantial memory. ASTER skips text extraction above a per-page raw stream-size limit and still records/renders the page.
- pypdfium2 is a PDFium binding. PDFium's dependency licence set can vary with the binary build; the release packager must include the licences matching the exact selected wheel.
- pypdfium2 helper APIs expose page object type and bounds, enabling text/path/image counts and a cautious raster-dominance hint, not semantic CAD geometry.

## Release gate

Before bundling into ASTER Windows, Linux and macOS installers, pin the exact versions and wheel hashes, review pypdfium2 `BUILD_LICENSES` for each selected platform binary, generate the third-party notice bundle, and test offline rendering on all three target operating systems.
