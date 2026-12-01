# ASTER × 4DBIM integration and desktop platform audit

**Audit basis:** user-supplied `4DBIM-master.zip`, inspected during the 2026-12-01 implementation session.  
**Archive SHA-256:** `d8a7f8f37fe62358528fca01a394caef27326a38774d199a72d136cb106b97be`  
**Archive root commit identifier:** `f1698b8fbdc6c5c5fb5a4f7a7f2d59c0d0af3693`  
**Source package:** `bim-4d-viewer` `0.1.0`; MIT licence.

## What the archive contains

The ZIP is a Next.js 15 / React 19 / TypeScript application. Its BIM stack is Three.js, That Open Components, That Open Fragments and `web-ifc`. It includes IFC-to-Fragments conversion, federated model loading, model tree and properties, selection/highlighting/filtering, Gantt scheduling, schedule import (JSON/CSV/Microsoft Project XML), task-to-IFC-GlobalId linking, date-driven element visibility, IndexedDB project persistence, PNG/frame-sequence export and sample Fragments models.

Reusable core paths:

- `src/lib/bim/engine.ts` and `src/components/bim/BimViewer.tsx`: IFC/Fragments viewer lifecycle and interaction.
- `src/lib/bim/four-d-controller.ts` and `src/hooks/use-four-d-simulation.ts`: schedule-driven element visibility.
- `src/lib/schedule/` and `src/components/viewer/gantt/`: schedule parsing, mapping and timeline.
- `src/lib/project/persist.ts`: browser-local IndexedDB project persistence.
- `public/wasm/`: web-ifc WASM binaries used by the importer.

## Platform finding

The archive does **not** contain an Android application, Electron/Tauri shell, native installers, native desktop file-dialog integration, or Windows/macOS/Linux packaging workflows. Its documented mode is a browser-hosted Next.js server (Node 20+) with optional Docker, Vercel or plain-Node deployment. The supplied CI workflow runs on Ubuntu; Windows is mentioned in build comments, not demonstrated as a tested release target.

Linux/macOS/Windows can host the Node app or open it in a supported desktop browser, but that is not a packaged ASTER desktop application. There is no Android target in the archive; ASTER must not inherit one. Desktop packaging, native open/save dialogs, file-path handling, local data locations, offline startup and signed installers remain ASTER work.

## Offline audit of 4DBIM

The archive has useful local foundations, but its default demo path is not fully offline:

- IFC conversion uses local `web-ifc` WASM copied into `public/wasm/` at install/build time.
- Fragments and schedules can be cached in browser IndexedDB; projects persist in IndexedDB.
- The shipped demo architecture/structure Fragments may be fetched from remote sample URLs unless local sample files / local configuration are used.
- Geographic map tiles are requested from the OpenStreetMap tile service through a Next.js API route; that route still performs an internet request.
- Uploaded map and remark image binaries are stored by Node file-system API routes. In a desktop package, these paths must be redirected to ASTER's app-data/project directory, not a deployment working directory.
- Node API routes and the local Next.js server are part of the existing app; a static export alone is not a sufficient packaging strategy.

For ASTER, bundle the required IFC WASM and viewer assets, keep model/schedule imports on local files, redirect all persisted binary files to the OS-specific ASTER data directory, make sample content local, and provide an offline site-plan/terrain option. Network-dependent map tiles must be disabled or replaced with a user-imported/licensed local map dataset when offline mode is active. There must be no silent remote fallback.

## Keep, adapt and exclude

### Keep and integrate

1. IFC/Fragments loading, federated models, spatial hierarchy, element properties and selection.
2. That Open / Three.js rendering, clipping, measuring, filtering and highlighting.
3. Gantt scheduling and task-to-element visibility linking as the first graphical 4D surface.
4. Project save/load and local caching concepts, subject to a desktop storage audit.
5. MIT licence notice and attribution for any 4DBIM-derived code copied into ASTER.

### Adapt for ASTER

1. Replace generic viewer identity with an engineering workspace: large model viewport, project/level tree, element properties, engineering evidence, quantities, construction activity inspector and persistent 4D timeline.
2. ASTER's deterministic construction event graph remains authoritative for phases, dependencies, durations, resources and unknown-time gates.
3. Use an explicit ASTER-element-to-IFC identity crosswalk. Never assume an ASTER element ID is an IFC GlobalId.
4. Replace server-side file endpoints with offline desktop storage or a deliberate local service. Do not require Vercel, cloud APIs, telemetry or network login.
5. Make the workspace desktop-first with resizable technical panels and keyboard shortcuts; do not use the mobile drawer as primary navigation.

### Not already solved by the archive

It does not provide structural analysis, code-compliant reinforcement design, bar bending schedules, geotechnical investigation, foundation design, PDF multi-sheet drawing understanding, full 2D reconstruction, realistic human workers, trade-specific animation, machine operating logic, collision/safety simulation, labour productivity, material flow or real machine control. These are ASTER capabilities to design and validate separately.

## First working integration

`src/aster_core/fourdbim_export.py` exports ASTER's scheduled events to the JSON shape accepted by 4DBIM. Timed events become viewer tasks; dependencies are retained; optional IFC links are emitted only when an explicit element-to-GlobalId mapping is supplied and the value has valid IFC compressed-GUID syntax.

4DBIM's current schedule importer normalises task dates to `YYYY-MM-DD`. It is therefore a calendar-day viewer, not an hour-accurate construction simulator. The adapter preserves exact ASTER hour offsets, durations, resource IDs, prerequisites, event states and untimed events in string-encoded metadata. Events with unknown end times are not assigned guessed viewer dates.

This is an interchange bridge, not yet a live shared runtime or a complete 4D integration. The next viewer milestone must add finer-grained playback and consume ASTER event metadata directly.

## Desktop workspace structure derived from the source

The uploaded `ViewerShell` already has a useful desktop composition using resizable panels:

- Left dock: federated model tree / storeys and element hierarchy.
- Optional adjacent dock: discipline and model filters plus schedule/task linking.
- Centre: large 3D BIM viewport.
- Right dock: selected-element properties.
- Bottom dock: resizable Gantt / playback timeline.
- Top: persistent viewer toolbar with file open, model tools, panel controls and playback actions.

ASTER should retain that **desktop panel architecture**, not the entire mobile-responsive product shell. The archive also contains a mobile drawer branch and small-screen-specific UI; those are not part of ASTER's target experience and should not become its primary navigation.

ASTER-specific workspace additions belong in engineering docks and inspectors, not a mobile-style home feed:

- Engineering browser: structural system, element design state, standards and calculation evidence.
- Geotechnical browser: investigation locations, boreholes, strata, groundwater and test results.
- Construction operations: current activity, prerequisites, worker roles, equipment, work zone, materials and inspection hold points.
- Quantity take-off: live quantities and material ledgers tied to selected elements and scheduled operations.
- Detail inspector: reinforcement bars, stirrups, spacings, cover and bar marks when produced by an approved design model.

The viewport must remain dominant. The bottom timeline should be resizable and switch between project-level programme, task-level operation and a future high-resolution simulation clock. Selection must be bidirectional: choosing a task focuses/highlights its geometry; choosing a model element reveals its engineering properties, source drawing references, quantities and associated construction activities.

## Desktop architecture gate

ASTER targets **Windows, Linux and macOS only**. The Python engineering core remains local and authoritative. The 4D BIM interface is a desktop workspace; no phone layout or Android deliverable is part of this product.

Before selecting Electron or Tauri, make a packaging spike proving all three OS targets can:

- start offline from a cold launch without an existing browser session;
- load bundled IFC WASM and local project assets without remote URLs;
- open drawings/models through native file dialogs;
- store projects, caches and attachments in platform-appropriate local data folders;
- invoke the Python core locally and receive structured schedules;
- save/reopen a project after restart;
- build distributable packages in CI for Windows, Linux and macOS.

Tauri with a packaged local service is a smaller-size candidate; Electron with a bundled local service may reuse more of the existing Next.js server. Choose only after a proof, because 4DBIM has Node API routes and file operations that a static WebView export alone would not cover.

## Drawing and engineering gates

ASTER must accept a multi-page architectural PDF as one coordinated drawing set, preserve page order and titles, classify floor plans/elevations/sections/details, associate sheets with levels and expose uncertain extraction for confirmation. A PDF page is not automatically a complete 3D model. Current ASTER DXF support is an ASCII LINE/LWPOLYLINE subset; 4DBIM is IFC-focused. Neither solves full PDF/DWG drawing understanding.

Every reconstructed object must retain source page/entity references and confidence. Missing heights, structural sizes, loads, reinforcement or site investigation remain explicit design inputs or gates.

Structural drawing generation is a downstream engineering deliverable, not a cosmetic conversion. Reinforcement positions, bar marks, diameters, spacing, cover, anchorage, lap/development, stirrups and detailing must come from a validated design model and applicable standards, with qualified engineering review. Architectural geometry alone cannot establish final reinforcement.

## Immediate milestones

1. Complete the desktop packaging spike across all three OS targets.
2. Import IFC and multi-page PDF drawing sets into one ASTER project model.
3. Add drawing/level reconstruction with source traceability and confidence.
4. Extend schedule interchange from calendar-day playback to hour/minute event playback.
5. Add construction agents: worker roles, PPE/clothing profiles, task-specific animation, tool/object interaction, equipment kinematics, material movement and work zones.
6. Calculate labour/equipment demand from explicit quantities, crew/productivity evidence, calendars and constraints; do not populate scenes arbitrarily.
7. Join structural/geotechnical calculation engines to reinforcement/foundation geometry and 4D work packages.
8. Validate conventional, additive and hybrid workflows separately. A simulation is not an engineering approval.


## Run the schedule bridge

After installing ASTER locally, run the existing workflow first:

```bash
aster-build --config examples/lagos_two_storey_workflow.json --output /tmp/aster-lagos-4d.json
```

Then export its schedule for the 4DBIM viewer:

```bash
aster-export-4dbim \
  --workflow /tmp/aster-lagos-4d.json \
  --project-start 2026-12-01 \
  --output /tmp/aster-lagos-4dbim.json
```

Optionally supply an explicit JSON mapping from ASTER element IDs to IFC GlobalIds using `--element-global-ids mapping.json`. The exporter intentionally emits no IFC element link when a matching valid GlobalId has not been supplied.
