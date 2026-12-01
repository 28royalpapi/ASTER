# ASTER product requirements — construction intelligence and 4D

This document is the product-level source of truth for ASTER. It records the user's requirements so future implementation sessions continue the same product rather than reducing ASTER to a generic BIM viewer or an additive-printing-only tool.

## 1. Product definition

ASTER is an **offline-first desktop engineering and construction intelligence workstation**. The user normally arrives with a building design already created elsewhere. ASTER imports and understands the design, investigates the engineering information and gaps, builds a traceable project model, plans how the building can be constructed, and presents that process as a realistic, controllable 4D simulation.

ASTER is not intended to replace AutoCAD, Revit or other authoring tools as the place where users initially draft a building. It is not a generic chatbot, a decorative 3D viewer, or merely a finished-building renderer.

ASTER must support three construction families through one shared project/engineering foundation:

1. Conventional construction.
2. 3D concrete printing / additive construction.
3. Hybrid construction, where different elements or stages use different methods.

## 2. Desktop and offline boundary

Supported product targets are **Windows, Linux and macOS only**. No Android or phone application is in scope.

One project format, engineering core and consistent desktop workspace should be shared across all three operating systems. Platform-specific packaging, native file dialogs, local file access and application data paths may differ where required.

The core project workflow must be usable offline:
- Local project database and local drawing/model storage.
- Local engineering calculations, process planning, schedule and 4D simulation.
- Bundled/imported viewer assets and IFC processing binaries.
- No mandatory login, cloud database, hosted AI model or paid API for core operation.
- Remote data sources must be optional, clearly disclosed and never silently substituted for local evidence.
- Imported files and project data remain on the user's machine unless the user explicitly exports or shares them.

## 3. Input: an existing design set, not one assumed file

ASTER must accept available design sources, including:
- Multi-page architectural PDF drawing sets.
- DXF and DWG through supported/licensed import paths.
- IFC/BIM models.
- Supported 3D geometry such as OBJ and STL.
- Scanned drawings or raster images, with confidence and manual confirmation where required.

A PDF architectural package must be treated as a **coordinated multi-sheet set**, not as one picture. It may contain title sheets, site plans, general arrangements, individual floor plans, elevations, sections, schedules and details. ASTER should:
- preserve the original page order and page identity;
- extract page titles, numbers and drawing metadata where present;
- classify likely sheet types;
- identify which sheets correspond to ground floor, first floor, upper floors, roof, elevations and sections;
- correlate repeated grids, dimensions, levels and annotations across pages;
- extract geometry and relationships with source-page traceability and confidence;
- flag conflicts or unreadable/missing details for resolution.

A floor plan alone does not establish every building height, structural size, load, foundation or reinforcement detail. ASTER must not pretend otherwise.

## 4. Building understanding and engineering model

ASTER should reconstruct or import a structured building model with:
- building/site extents and orientation;
- storeys, levels and elevations;
- grids and dimensions;
- walls, openings, columns, beams, slabs, stairs, roofs and relevant components;
- material and structural attributes where supplied;
- relationships between elements and their supporting/connected elements;
- original drawing/model references, source units and confidence.

Every reconstructed element needs a stable ASTER identity. IFC GlobalIds should be preserved when present; non-IFC source elements need explicit ASTER IDs and a traceable source crosswalk. Never assume an ASTER ID is an IFC GlobalId.

## 5. Geotechnical investigation and foundation intelligence

Foundation selection must be based on the building's geometry and structural actions together with site investigation evidence. Soil labels such as loam, clay or sand are not enough to establish foundation suitability.

ASTER must support a rigorous geotechnical investigation record:
- site plan, plot boundaries, coordinates and existing levels;
- borehole/test-pit locations, depths and logs;
- soil/rock strata, layer boundaries and thickness;
- groundwater observations and dates;
- SPT/CPT and other in-situ test results where available;
- laboratory index, strength, compressibility and other relevant test results;
- sample identity, test method, units, laboratory/source and quality status;
- groundwater variation, fill/deep made ground and relevant site hazards;
- structural loads/reactions and foundation geometry inputs.

Foundation scenario evaluation should compare appropriate alternatives such as pad, strip, combined, raft, piles, piled raft and ground improvement where justified. Checks include bearing pressure, gross/net basis, settlement, founding depth/stratum, groundwater and constructability. Missing investigation evidence must result in **not assessable / concept only**, not a guessed safe foundation.

The 4D process should show selected foundation construction in sequence: site clearance, setting out, excavation and measured excavation levels, spoil removal, dewatering where specified, soil treatment or engineered fill, layer-by-layer filling and compaction, inspection, blinding, reinforcement, formwork, concrete placement, curing/acceptance, starters and backfill. Quantities and elevations should be visible as the work advances.

## 6. Structural engineering and drawing generation

For conventional reinforced concrete and other supported structural systems, ASTER should connect a reviewable structural model to design calculations, detailing and construction sequencing.

Required areas include:
- load cases and combinations, supports and boundary conditions;
- material properties and code/edition selection;
- beams, columns, slabs, stairs, walls and foundations;
- flexure, shear, punching shear, deflection, crack/serviceability and durability checks as applicable;
- reinforcement area and arrangement;
- bar diameter, number, spacing, cover, anchorage/development and lap lengths;
- column longitudinal bars and ties/stirrups;
- beam top/bottom bars, links/stirrups, support and span detailing;
- slab top/bottom reinforcement, directions, openings, trimming and support details;
- bar marks, schedules, quantities and bending shapes where supported.

ASTER should produce structural drawings from a validated engineering model, with plans, sections, elevations, reinforcement callouts, bar marks and schedules. Drawings must remain linked to the 3D model and construction operations so the user can see steel being installed at the appropriate locations.

An architectural drawing by itself cannot establish safe reinforcement. No final reinforcement or structural approval may be silently inferred from building shape or typical practice. Results must show inputs, calculations, selected code edition, assumptions, limitations and review status. Construction-ready design requires review and approval by appropriately qualified professionals.

## 7. Standards and evidence

The standards framework must be configurable and versioned. Applicable Nigerian requirements, relevant BS / BS EN Eurocodes and National Annexes, ASTM and relevant ISO/ASTM additive-construction standards should be represented only where the exact edition and use are established. Legacy code projects may need explicit support, with status and edition clearly shown.

Do not reproduce copyrighted standards wholesale. Store clause references and permitted summaries or use properly licensed source material.

Every important property and result must be classified as one of:
- measured / investigated;
- verified official source;
- independently tested;
- research reported;
- calculated from stated inputs;
- estimated from stated assumptions;
- unknown / not assessable.

Unknown must never be silently converted to zero or a model-generated guess. A 3D visualization is not a structural check; a process animation is not a method statement approval; a 4D sequence is not authority to execute construction.

## 8. Construction process model

Construction must be modelled as real operations, not as arbitrary geometry appearing over time. Each event/work package should carry:
- stable activity ID, element IDs and geometry references;
- construction phase, activity and method;
- prerequisites/dependencies and inspection/acceptance hold points;
- start, duration and finish only where supported;
- workers/crew roles, machine/equipment and material resources;
- quantities and units;
- productivity basis, work calendar, site constraints and source/evidence;
- method-specific state changes and visual instructions.

Parallel work should be possible where dependencies and resources permit. Exclusive equipment or work zones should not be double-booked. An unknown duration must keep downstream absolute times unknown until resolved; do not invent curing, strength-gain or acceptance times.

## 9. Conventional construction agents

The simulation should show people actually performing the operations. It should eventually represent trade-specific workers such as surveyors, excavator operators, truck drivers, compactors/operators, steel fixers, carpenters/formwork workers, masons, concrete workers, pump operators, scaffolders, plumbers, electricians, roofers and finishers.

Worker representation should include role-specific PPE/clothing and clear differentiation (for example, different high-visibility vest colours for different trades). Human assets need reusable rigged characters, animation states, tools and interaction points.

Operations should be recognisable and physically coherent. For blockwork, for example: bring blocks to the work zone, prepare mortar, pick and carry a block, lay mortar, position the block, check line/level/plumb, fill joints and repeat. Reinforcement operations should show bars being carried, laid, spaced, tied and inspected according to the modeled design. Formwork and concrete operations should show their real work sequence, not only a finished element appearing.

Crew size is not an arbitrary scene setting. Estimate the crew from work quantity, role mix, qualified productivity assumptions, working hours, access, height, material handling, equipment, work zones and constraints. Show the underlying basis and ranges; distinguish estimate from measured site production. Do not duplicate workers or let them teleport through obstacles.

## 10. Equipment, materials and site logistics

Equipment should be selected based on operation, rated capability, site access, reach, capacity, working radius, ground bearing and safety constraints. Relevant assets may include excavators, dump trucks, compactors, mixers, concrete pumps, cranes, forklifts, scaffolding and specialist equipment.

Show machinery with meaningful articulated motion and task cycles. Show materials delivered, stored, moved, consumed and remaining. Material quantities must tie back to geometry and activity calculations—cement, aggregate, water, reinforcement steel, blocks, mortar, concrete, fill and other selected project materials.

The interface should reveal the activity's length, width, depth/elevation, quantity, material and resource requirements. The selected event should connect the simulation visual to the quantity ledger and the originating drawing/model element.

## 11. 3D concrete printing and hybrid construction

Printing needs an independent method/process library on the shared ASTER model:
- exact printer model and configuration;
- verified workspace/envelope and motion limits;
- nozzle, layer height/width and extrusion path;
- material qualification, aggregate grading, pumpability/rheology, open time and interlayer properties;
- curing/environment limits and project test evidence;
- layer-by-layer deposition and machine kinematics;
- buildability, interlayer timing and inspection/acceptance gates.

Do not treat an ordinary nominal concrete mix as a qualified printable mix. A printer manufacturer's name does not establish every machine capability. Only use documented or tested parameters for the selected configuration.

Hybrid sequences should combine printing, conventional reinforcement, casting, precast/assembly and curing where the chosen structural system requires it. ASTER must show exactly which elements use which process.

## 11.1 Quantity take-off, bill of quantities and material procurement schedule

ASTER must produce an unpriced BOQ and material take-off from the structured building model and approved design/detailing outputs. The user supplies or selects the pricing/rates externally; ASTER does not insert an amount or invent market prices.

The BOQ should cover substructure, superstructure, finishes and the selected construction method, with work sections and source traceability. At minimum it should report:

- Concrete volumes by element/member and grade/specification where approved: foundations, pile caps, ground beams, columns, beams, slabs, stairs, walls and other concrete components.
- Cement, fine aggregate/sand, coarse aggregate, mixing water and other constituents calculated from the explicitly selected conventional mix specification and the geometric concrete volume.
- Reinforcement by member, bar mark, diameter, type, shape, cut length, number, total length and nominal/theoretical or approved mass basis; separately list longitudinal bars, top/bottom bars, links/stirrups and other designed reinforcement.
- Masonry units by type/size and area, plus mortar volume and mortar constituents when a project-approved mortar mix is specified.
- Excavation by area/volume/depth and soil/stratum where supported; haul/disposal, working space, batter, groundwater control and support systems must be separate explicit items.
- Engineered fill by placed/compacted volume and material class, with source/test basis; loose delivery quantity must not be inferred without project-specific bulking/shrinkage/compaction data.
- Formwork contact areas and temporary works quantities where measurable.
- For additive construction, printed element deposition volume and qualified constituent materials such as binder, graded aggregate, water and admixtures from a project-qualified recipe tied to the exact printer profile and trial/qualification record.
- Materials, quantities, units, procurement rounding and wastage allowances should remain visible, with the calculation basis and source element IDs.

Concrete constituent calculation must use a transparent, versioned mix specification. For a volumetric ratio, ASTER must identify the dry-volume factor, loose bulk density assumptions, cement bag mass, water/cement ratio if supplied, moisture/bulking correction basis and wastage. A 1:2:4 ratio is only a user-selected example, not a universal structural grade or an approved mix design. ASTER must not select a ratio or claim strength from the ratio alone.

Reinforcement quantities must come from a validated structural design/bar-bending schedule or explicitly identified bar geometry. The system must not generate a generic column or slab and then invent its steel. Laps, hooks, bends, anchorage, development, couplers, chairs, spacers, congestion and cutting optimisation must be accounted for by the detailed bar shape/schedule or shown as unresolved; they must never be silently omitted from a construction-ready procurement list.

The BOQ must remain linked to the 4D work packages. Each measured/design item may reference exact activity IDs and, where the approved method statement provides it, explicit activity-allocation fractions. The fractions for one BOQ item must not exceed 100 percent. ASTER should then show the allocated BOQ and material quantities inside the corresponding Gantt activity inspector. If no stage allocation exists, show a project-total reference only; never display the entire project quantity as consumed at every linked operation. The system should track what materials are required, where they are placed, when they are delivered and what remains, while separating measured/design quantities from estimates and procurement allowances.

Prices, rates, taxes and currency are deliberately excluded from ASTER's core quantity BOQ; the user can apply them in their own procurement or estimating workflow.

## 11.2 Local 4D video export

The user must be able to render the complete construction programme as a video using the local desktop application, without uploading project geometry or frames to a cloud render service. The video should be downloadable/savable to a user-selected local path and include a controllable programme range, camera path, resolution, frame rate and visual overlays. A normal long programme should be compressible into a presentation video of up to ten minutes while preserving event order and configured hold points. The video must not change the underlying construction durations or hide blocked/unknown activities; those states should be visible in the schedule/legend or export metadata. Rendering must report the output file, frame count, render configuration and any unsupported/omitted agents or operations.

## 12. High-quality 4D simulation — a core product capability

The simulation is one of ASTER's defining product features. It should be a high-quality, real-time 3D environment tied to actual construction operations and project data, not just a Gantt chart or building reveal.

The target experience:
- realistic building geometry, materials, lighting, shadows and site context;
- detailed human characters with role-specific clothing/PPE and task-specific animation;
- workers interacting with blocks, reinforcement, formwork, tools and materials;
- articulated machines performing the corresponding operations;
- physically credible material movement and construction state changes;
- accurate locations, elevations and quantities;
- close-up inspection and multiple camera viewpoints;
- a persistent resizable timeline and event/task inspector;
- play, pause, step, scrub, replay, accelerate and slow down;
- play an entire programme in real time or compress a long project into a short presentation (for example, ten minutes) without changing the underlying sequence;
- inspect any time point and see which elements are complete, active, pending, delayed or blocked;
- select either a building element or a schedule activity and navigate to the matching geometry, design data, quantities and linked work package.

Performance must scale to large buildings and many agents using level-of-detail, instancing, efficient animation updates and sensible scene culling. Visual quality and technical credibility both matter. A crowded scene of random people is not a high-quality construction simulation.

## 13. Desktop interface

Use a professional engineering-software workspace, not a web-style home feed. The application has two primary surfaces:

### Start Center
A compact desktop start surface for:
- new project;
- open recent ASTER project;
- import existing drawing/model set;
- local project library;
- local data / standards settings.

No oversized phone cards or mobile drawer navigation.

### Project workspace
The 3D model viewport should dominate. Retain a resizable technical panel composition inspired by the uploaded 4DBIM ViewerShell:
- left: project, model, sheet, floor/level and element hierarchy;
- optional left-side tabs: drawing set, discipline/model filters and schedule;
- centre: large 3D/4D viewport;
- right: selected element properties, engineering checks, source evidence and quantities;
- bottom: resizable construction timeline / Gantt and playback controls;
- contextual inspectors: current operation, crew, machine, materials, dimensions, levels and hold points.

The engineering/geotechnical panels should be added to this framework rather than crowding the viewport. Users should be able to resize, hide, pin, tab or pop out panels. The experience should remain consistent across Windows, Linux and macOS.

## 14. Milestone acceptance workflow

A first credible end-to-end benchmark is a modest multi-storey reinforced-concrete building with a real drawing set and a defined test site. ASTER should:
1. import the complete multi-page architectural package and preserve sheet provenance;
2. extract/storey geometry and flag missing structural/site information;
3. import or construct a reviewable structural model with explicit design evidence;
4. ingest geotechnical investigation data and compare justified foundation systems;
5. generate the appropriate foundation, reinforcement, column, beam, slab, wall and finish work packages;
6. calculate/display measured or estimated quantities and resource demand with clear evidence labels;
7. drive a human-and-machine 4D simulation through the real dependency graph;
8. permit the viewer to pause, inspect, scrub, accelerate and replay;
9. run a separate 3D-print or hybrid workflow on suitable elements with its own machine/material validation;
10. reopen the project offline on Windows, Linux and macOS with its drawings, model, evidence, schedule and simulation state.

A milestone is not complete because a screen renders or a project compiles. It requires tested workflow behaviour and traceable evidence for the capabilities it claims.

## 15. Explicit exclusions and guardrails

- No Android / phone product.
- No requirement to create the user's original architectural design in ASTER.
- No generic chatbot presented as engineering intelligence.
- No random workforce counts, arbitrary productivity, fake equipment behaviour or decorative reinforcement.
- No foundation choice from soil label/address alone.
- No automatic safe reinforcement design from architecture geometry alone.
- No fabricated durations, code compliance, machine limits, material recipes or performance claims.
- No claim that the uploaded 4DBIM viewer already has native desktop installers or realistic human construction animation.
- No network or cloud service required for the core offline workflow.
