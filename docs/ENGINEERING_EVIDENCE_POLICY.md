# Engineering Evidence and Safety Policy

ASTER must distinguish these states throughout its interface and APIs:

- **Verified official:** stated by the manufacturer for an identified product/configuration, with a source URL and retrieval date in the catalogue history.
- **Independently tested:** reproduced by an identified test protocol, equipment, specimen/configuration and report.
- **Research reported:** found in a paper or dataset but not independently reproduced by ASTER.
- **Estimated:** calculated from explicit assumptions; never display it as a measured or manufacturer-guaranteed value.
- **Unknown:** not established. Unknown is not zero and must never be silently filled by a model guess.

## Printer capability rules

- Store manufacturer, model and configuration separately.
- Do not transfer a capability from one model generation to another (for example, an ICON Vulcan profile is not an ICON Titan profile).
- Do not convert print height into a maximum number of storeys.
- Story-count claims must cite a source that explicitly states the supported story count and must remain a manufacturer claim unless independently validated.
- A gantry's rectangular working envelope and a robotic arm's reachable workspace are different geometric constraints.
- If a configuration is unknown, ASTER must warn or block the relevant operation rather than fabricate a limit.
- Machine-specific commands must not be emitted until the exact controller/protocol, coordinate frame, units, safety interlocks and tested post-processor are documented.

## Engineering rules

- Geometry/process feasibility is not structural verification.
- A nominal bead-volume estimate is not a concrete mix design.
- A visual bond depiction is not a measured interlayer bond strength.
- Weather compatibility cannot be inferred from temperature alone; humidity, wind, substrate condition, material temperature and time history may matter.
- A simulated print cannot prove pumpability, extrusion consistency, buildability or long-term durability.
- Structural claims require defined loads, boundary conditions, material properties, reinforcement details, connections and applicable design standards.
- Designs for real construction require review and approval by appropriately qualified professionals and relevant authorities.

## Nigeria-focused data requirements

For Nigerian use, ASTER should eventually maintain local evidence for aggregate grading and variability, cement and supplementary binder sources, water quality, admixture compatibility, hot-weather placement, humidity/wind exposure, curing practice, local standards and supply-chain constraints. Do not assume that a mixture qualified in another country is automatically suitable for a Nigerian site.

## Reporting

Every engineering result should show:
1. input geometry and units;
2. printer model/configuration and profile version;
3. material/process assumptions;
4. checks run and engine version;
5. measured, sourced, estimated and unknown fields;
6. issues and reasons;
7. what the result does **not** establish.
