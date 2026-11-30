# Initial Open-Source Audit

This is a first-pass shortlist, not a completed code, dependency, performance or legal audit. ASTER must inspect a candidate's source, commit history, licence, runtime dependencies, supported geometry, tests and maintenance status before adopting it.

| Project | Relevant capability | Initial assessment | Licence / caution |
|---|---|---|---|
| [SaladSlicer](https://github.com/3DCP-TUe/SaladSlicer) | Concrete-printing slicing, user-defined slicers, G-code construction and robot-path export | Strong domain-specific research candidate; its Rhino/Grasshopper host dependency means it is not yet a drop-in ASTER engine | GPL-3.0-or-later; assess distribution and linking obligations before reuse |
| [ClayPrinting-Slicer](https://github.com/digitaldesignunit/clayprinting-slicer) | Open Grasshopper slicer, non-planar paths and custom curve injection | Useful algorithmic reference; designed for clay/LDM, so concrete process assumptions cannot be transferred without validation | MIT; Rhino/Grasshopper and Clipper2GH dependencies |
| [LARGER.slicer](https://github.com/moeewe/larger.slicer) | Large-format robotic-print paths, path checks, machine output and printer simulation | Useful reference for continuous-path planning and simulator UX; not automatically suitable for concrete rheology or construction-machine control | Repository page identifies CC BY-NC 4.0 for its latest Rhino platform; review exact source/licence boundaries before reuse |
| [M3-CRETE](https://github.com/sunnyday-technologies/m3-crete) | Open hardware and concrete-printing machine design, validation and kinematics | Potential reference for machine architecture and verification discipline; not a building-design/slicer engine | CERN-OHL-W-2.0 reported by the repository; review included third-party components |

## Recommended integration strategy

1. Treat these repositories as research and interoperability targets first.
2. Do not copy code until ASTER has a file-level licence/dependency audit.
3. Define ASTER's own neutral geometry, layer, path and machine-capability contracts.
4. Build adapters around reusable projects where technically and legally appropriate.
5. Keep geometry algorithms, printer-specific post-processors, material models and simulation separate.
6. Require regression tests and deterministic output comparisons for every adapter.

## Next audit tasks

- inspect SaladSlicer source and examples at file level;
- identify whether its slicing core can run independently of Rhino/Grasshopper;
- inspect its G-code and ABB/KUKA export assumptions;
- compare its planar and non-planar slicing behaviour with ASTER's planned wall/opening model;
- audit machine-specific post-processors and licences;
- add test fixtures from openly licensed examples.
