# Open-Source Audit — 3D Concrete Construction

This is a source-level first pass, not a completed legal, dependency, performance or physical validation audit. ASTER must inspect a candidate's source, commit history, licence, runtime dependencies, supported geometry, tests and maintenance status before adoption.

| Project | Relevant capability | ASTER assessment | Licence / caution |
|---|---|---|---|
| [SaladSlicer](https://github.com/3DCP-TUe/SaladSlicer) | Concrete-printing mesh slicing, contours, paths/frames, G-code and robot-plane export | Strong closest-domain code reference. Its C# core is separate from Grasshopper UI projects but currently references RhinoCommon geometry APIs, so it is not a standalone dependency for an independent local ASTER runtime. | GPL-3.0-or-later. Do not copy code into Apache-2.0 ASTER without a deliberate licence decision. |
| [3DCP.data](https://github.com/3DCP-TUe/3DCP.data) | Research data framework, test methods, material/system component libraries, processing templates | Valuable source for experimentally observed print process, tracer/flow behaviour, inline pressure/temperature, early-age material behaviour, rheology and sensor validation datasets. | Repository declares documentation/data framework CC BY-SA 4.0 and software GPL-3.0. Verify the licence of each DOI record separately before ingestion/training. |
| [Open3DCP](https://github.com/sunnyday-technologies/Open3DCP) | Machine-readable mix design/process/material test schema | Useful crosswalk for constituent, admixture, moisture conditioning, rheology, hardened property, durability, process and interlayer-bond records. It is a schema, not a mix engine or dataset. | Apache-2.0 repository; v1.8.0 is marked draft under review. Not a certified standard or mix recommendation. |
| [ClayPrinting-Slicer](https://github.com/digitaldesignunit/clayprinting-slicer) | Grasshopper slicer, non-planar paths and custom curve injection | Useful algorithmic reference; designed for clay/LDM. Its material-process assumptions cannot be transferred to concrete without validation. | MIT; Rhino/Grasshopper and Clipper2GH dependencies. |
| [LARGER.slicer](https://github.com/moeewe/larger.slicer) | Large-format robotic-print paths, path checks, machine output and printer simulation | Useful reference for continuous paths, robot-facing post-processing and simulator UX; it is not automatically suitable for concrete rheology or construction-machine control. | Repository page identifies CC BY-NC 4.0 for its latest Rhino platform; review exact source/licence boundaries before reuse. |
| [M3-CRETE](https://github.com/sunnyday-technologies/m3-crete) | Open hardware and concrete-printing machine design, validation and kinematics | Potential reference for machine architecture, BOM, kinematics and verification discipline; not a building-design/slicer engine. | CERN-OHL-W-2.0 reported by the repository; review included third-party components. |

## SaladSlicer source inspection notes

The source audit identified:
- SaladSlicer/Geometry/Meshes.cs — planar contours by fixed distance or explicit layer heights, plus non-planar contours along guide-curve frames;
- SaladSlicer/Slicers/OpenPlanarMeshSlicer.cs — separates contour creation, path creation and frame creation;
- SaladSlicer/Slicers/ClosedPlanarMeshSlicer.cs — closed-contour handling and seam controls;
- SaladSlicer/SaladSlicer.csproj — a separate core library project which references RhinoCommon;
- SaladSlicer.Gh/SaladSlicer.Gh.csproj — Grasshopper UI integration separate from the core.

ASTER has started an independent dependency-free triangle-mesh sectioning kernel. It is not a copied port of SaladSlicer. It needs more robust topology handling, mesh repair, nozzle-centreline offsets, infill, non-planar slicing, path ordering, machine kinematics and physical validation before it can replace a production slicer.

## 3DCP.data research coverage

The upstream data registry includes records concerning:
- tracer experiments and material residence time under varying flow rates;
- continuous mass flow and inline pressure/temperature;
- inline sensing correlated with hardened material properties;
- early-age indentation, modulus, cohesion and internal-friction characterisation;
- functionally graded lightweight wall printing and dosing;
- online/in-line bulk yield-stress quality control.

ASTER records those sources in data/research/3dcp_data_registry.json. The records are metadata-only and are not yet downloaded or included in a training corpus.

## Open3DCP schema boundary

Open3DCP's schema can inform ASTER's normalized data contracts and lossless source crosswalks. Preserve NULL as unknown, distinguish source basis such as solids vs as-delivered admixture, and keep premix supplier/lot identity separate from inferred constituent chemistry. Do not imply an ASTER record conforms to a final standard while the schema itself is marked draft.

## Recommended integration strategy

1. Treat repositories as reference and interoperability targets first.
2. Do not copy code until ASTER has a file-level licence/dependency audit.
3. Define ASTER's own neutral geometry, layer, path and machine-capability contracts.
4. Build adapters around reusable projects where technically and legally appropriate.
5. Store research datasets with source, licence, method, units, equipment, geometry and test conditions.
6. Keep geometry algorithms, printer-specific post-processors, material models, structural calculations and visualisation separate.
7. Require regression tests and deterministic output comparisons for every adapter.
8. Require physical-print validation before describing a path or mixture as production-ready.

## Next audit tasks

- inspect SaladSlicer code generation, nozzle, printer settings and frame/path ordering in detail;
- identify whether parts can be isolated from RhinoCommon or whether ASTER should maintain its own kernel;
- inspect the remaining 3DCP.data record manifests and individual Zenodo licences;
- create an Open3DCP-to-ASTER crosswalk with schema version pins and lossless unknown handling;
- audit machine-specific post-processors and exact vendor protocols;
- add open, redistributable test fixtures and record their provenance.
