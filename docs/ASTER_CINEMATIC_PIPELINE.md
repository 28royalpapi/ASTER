# ASTER evidence-aware 4D cinematic pipeline

## Purpose

ASTER's 4D view is intended to be a real-time, inspectable construction simulation that can also produce a deterministic cinematic render. It is not a generic movie assembled from a drawing. The architectural/structural model, reviewed construction method, dependency schedule and element identities drive every visible operation.

This branch adds the first schedule-to-scene interface for an O3DE runtime. It is a foundation for the renderer, not a claim that the engine is already integrated or that an MP4 is now rendered.

## Archive audit

### O3DE

The supplied source archive includes the Atom physically based renderer, EMotionFX actor/animation systems, Maestro/Track View cinematic sequencing, Camera and PhysX Gems. This is a suitable open-source engine base for an ASTER-specific construction visualisation layer.

The archive is source code, not a built editor or runtime. The inspected Track View Python API exposes sequence and playback operations, but ASTER still needs a fixed-clock event evaluator and runtime components to bind schedule beats to workers, machines and element visibility. The inspected frame-capture tool is editor-side; a local PPM-sequence validator and FFmpeg MP4 muxer now exist (`aster-mux-cinematic`). Standalone O3DE frame capture, render-job resume/checkpointing and end-to-end rendered-frame validation remain to be implemented.

### MakeHuman

The supplied MakeHuman archive is a character-authoring source, not a construction-worker asset pack. Its application source is AGPL-3.0, bundled graphical assets are marked CC0-1.0 in the archive, and separately downloaded assets have individual licences. ASTER should not vendor MakeHuman source as though it were a permissively licensed runtime.

MakeHuman can be a base-character pipeline. ASTER still needs separately modelled/imported workwear and PPE, shoes, gloves, goggles, helmets, tools, facial/body variation, animation clips and rig validation. Character, clothing and animation licences must be recorded individually.

## What was added

- `src/aster_core/cinematic.py`: constructs the versioned `aster.cinematic.scene.v1` renderer-neutral scene manifest from ASTER schedule events and an explicit element crosswalk.
- `src/aster_core/cinematic_cli.py`: adds the `aster-cinematic` command.
- `data/cinematic_library_v1.json`: trade roles/PPE, machine profiles and task-specific choreography/camera beats.
- `data/aster_cinematic_scene_v1.schema.json`: interchange schema.
- `tests/test_cinematic.py`: validation and CLI tests.
- `examples/three_storey_cinematic_*.json`: a small synthetic 3-storey residential structural-construction fixture.

The manifest retains drawing references, element IDs, schedule event IDs, dependencies, resource IDs, time ranges, actor briefs, PPE, machinery movement parts, safe operating zones, camera shots, lens/framing/movement cues and a render profile. Bounds are converted from mm to metres, but coordinate-axis transformation is explicit and still required from the project/runtime.

### Engineering and safety gates

A geometry URI is not proof that an asset exists. Each element needs a reviewed geometry status and an explicit asset-import verification flag before its geometry is marked ready. Reinforcement choreography only attaches a reviewed, imported reinforcement-geometry reference. It must not invent bar counts, diameters, links, spacing, cover, laps or anchorage.

Unknown event times remain unknown. Missing event elements are flagged, invalid dependency graphs are rejected, and machine profiles appear only when explicitly bound to event IDs; resource names are not guessed to be particular machines. Lifting, temporary works, concrete, access and excavation playbooks state evidence/safety constraints but do not approve a method statement or safety plan. No engineering approval is produced.

## Three-storey synthetic demonstration

Install ASTER and its development dependencies, then run:

```bash
pip install -e ".[dev]"
aster-cinematic \
  --workflow examples/three_storey_cinematic_schedule.json \
  --elements examples/three_storey_cinematic_elements.json \
  --assets examples/three_storey_cinematic_assets.json \
  --output /tmp/aster-three-storey-cinematic-scene.json
```

The example demonstrates excavation, column steel fixing, column formwork, column casting, three slab reinforcement/placement cycles, actor role assignment, PPE briefs, machinery and camera-shot planning. Its geometry and asset URIs are placeholders. The verification flags intentionally remain false, so the command writes the manifest but returns review-required status (exit code 2). The durations are illustrative fixture values, not a construction programme or engineering recommendation.


## Native O3DE building-element scene binding

The native Gem now contains `ConstructionSpawnableSceneBindingComponent`, which consumes the one-time `OnSceneElementsLoaded` crosswalk and the per-tick `ElementPlaybackState` from the authoritative 4D clock.

The runtime accepts only an explicit O3DE `.spawnable` asset URI, a verified asset build/import flag, a verified root-entity index and a verified project-space world transform (translation in metres, normalised quaternion, positive scale and coordinate-basis declaration). It creates an `EntitySpawnTicket`, applies the transform to the configured prefab root before the entities enter the world, then changes Atom mesh visibility from the element's 4D visibility state. It lazy-loads an element the first time a linked construction operation makes it visible, rather than loading every future floor at project open. Spawn completion is marshalled back to the O3DE tick thread before mesh visibility updates. A root-index/transform failure prevents the prefab from being exposed. Reset/unload cancels queued instances and releases tickets.

This deliberately does not treat a GLB or IFC path as if it were an O3DE runtime prefab. The ASTER pipeline must still import/convert reviewed source geometry into real Spawnable prefab assets, validate the element-to-prefab crosswalk and supply accurate transforms for each member. The current three-storey fixture has no actual compiled Spawnable assets, so the Gem will leave those elements in a review state rather than invent meshes.

### Native runtime implementation status

Implemented in source: schedule clock, beat-aware worker requests, per-element visibility/progress, one-time element registry, explicit Spawnable prefab instantiation/visibility, camera-shot state, Atom frame capture calls and local PPM-to-MP4 muxing.

Not yet implemented or verified: MakeHuman worker actor spawning, PPE/clothing mesh assembly, IK/contact/tool grips, procedural or motion-captured trade animation, machine prefab motion tracks, collision/clearance/safety simulation, camera rail control and final material/light/look-dev. The O3DE Gem source has not yet been compiled or run against the uploaded O3DE 26.10 source/build tree. Python CI does not compile the C++ Gem. No actual cinematic rendered frame from this Gem is claimed.

## Render target

Default target: O3DE Atom PBR, 3840×2160, 24 fps, physically based exposure, shot-specific depth of field and deterministic frame-sequence capture before local video muxing. This is an output target, not a real-time performance guarantee. Quality depends on the GPU, geometry, materials, rigged characters, animation, lighting, camera direction, and render configuration.

## Runtime work still required

1. Import and verify IFC/GLB and ASTER element crosswalks; resolve units, axis, origin, hierarchy, materials, licences and provenance.
2. Build O3DE Gems/components for ASTER event playback, stable element-to-entity binding and time scrubbing.
3. Convert each beat to validated character state transitions, locomotion, reach, tool grips/contact and retargeted animation.
4. Add explicit crane, pump, mixer, vibrator and excavator kinematics from reviewed method/lift plans; do not invent machine routes.
5. Add worker Actor/Spawnable binding with beat-specific placement anchors and verified rigs; then add work-zone, collision, support, suspended-load and PPE checks. Stop or flag an invalid scene rather than animate unsafe actions.
6. Add cinematic camera rails, lighting, materials, atmosphere, shadows, motion blur and colour management.
7. Implement standalone deterministic O3DE frame capture with checksums and resumable render jobs; connect the existing `aster-mux-cinematic` PPM validator/FFmpeg muxer to that capture output.
8. Validate frame accuracy, deterministic replay and actual visual quality on supported desktop GPUs.

## Acceptance target

The first reviewable cinematic should show one complete reinforced-concrete cycle on a small three-storey house: accepted foundation preparation; reviewed column cage geometry with actual links/bars; carpenter-built shutters and props; beam/slab rebar; concrete pump, mixer, vibrator and finishing; curing and inspection hold points; and progression to the next storey. Actors must wear role-specific PPE and interact with the actual objects. Every clip must be selectable and traceable to source drawings, model elements and schedule events.

A real architectural drawing package must first pass ASTER's drawing intake, scale, level, orientation and geometry review. Architectural plans alone do not establish structural design or reinforcement. The supplied fixture is not a completed three-bedroom structural design.


## Workforce, equipment and programme intelligence

The resource planner is separate from the visual choreography. It prepares a reviewable resource plan first; the same selected plan is then passed to the cinematic manifest builder so the Gantt chart and visible scene cannot quietly use different assumptions.

- `src/aster_core/resource_planning.py` recalculates event durations and dates from quantities, crew sizes, selected methods, equipment capacity and productivity evidence. It also checks resource contention and preserves unresolved durations instead of inventing them.
- `data/resource_presets_v1.json` stores editable trade crew profiles, role-specific vest colours, equipment, access systems, material movement methods and the scope of any productivity evidence.
- `tests/test_resource_planning.py` checks that increasing mason headcount changes the programme, selecting a crane-and-skip option changes equipment and duration, shared mixers serialize competing pours, and a one-storey Lagos benchmark cannot be silently applied to a three-storey project.

### Workforce and productivity are not hard-coded defaults

Do not use the old starter crew counts as a recommendation. A fixed number of masons cannot be chosen from the label "three-storey house" alone. ASTER must derive work quantities and separate work fronts from reviewed structural/architectural BIM and the BOQ, including wall area by floor, member volumes, reinforcement schedules/weights, formwork area, excavation quantity, access height and construction dependencies. Only then can workforce intelligence estimate suitable gang size from scope-matched Nigerian/site productivity evidence and the available shifts, access and plant.

The current resource planner is an explicit-input prototype and its old example crew profiles are parked research fixtures, not ASTER's final staffing intelligence. It does not establish a minimum crew or a national average. Where no defensible production rate exists, the output should remain unknown/provisional and explain what site observations or project data are needed.

Vest colours remain configurable visual conventions: site engineer red, surveyor green, mason blue, carpenter orange, steel fixer yellow, foreman white, labourer slate-grey, inspector purple, mixer operator teal and other plant roles separately identified. These colours are not regulatory PPE classifications. All actors retain task-appropriate PPE.

### Equipment and method representation

The 4D library can represent scaffold access, site mixers, head pans, wheelbarrows, dumpers, material hoists, crane/skip, pumps, vibrators, manual tools and mechanised plant. This is not a prescribed default setup. Each method must be selected from the reviewed construction package and supported by quantities, site access, ground conditions, lift/temporary-works checks, safety controls and evidence.

Excavation can be manual with hoes and shovels or mechanised with suitable plant; ASTER must not assume an excavator in every scene. Scaffold is an access/working-platform system, not a hoist. Head-pan transport, a material hoist, crane/skip and concrete pump are distinct methods with different actors, machinery and choreography. A high building alone does not prove a crane is required. Construction printing is not part of the conventional residential default; show it only when explicitly selected and properly modelled.

### Schedule and economy boundaries

The native 4D clock consumes an accepted schedule; it does not decide labour productivity or prove a cheapest method. The resource-planning prototype can recalculate from explicit quantity/rate/crew/equipment inputs, but its capped crew-response relationship is a placeholder heuristic pending validated project data. Historic Lagos concrete-placement study rates in the catalogue are limited to the study's bungalow/single-storey sample and are not automatically applied to multi-storey buildings. No universal Nigerian labour average or method-cost conclusion is claimed here.

The immediate 4D objective is faithful playback of the accepted method and schedule. Workforce sizing and cost optimisation remain future intelligence work after the expanded curriculum, worked examples and Nigerian evidence collection have been completed.

## Deterministic 4D playback state

`src/aster_core/playback.py` evaluates a scene manifest at an exact simulation time. It now:
- activates workers only during the animation beats assigned to their trade, rather than showing the entire crew idle throughout the event;
- exposes the active camera shot for camera switching;
- calculates per-element construction progress from linked event intervals and marks visibility/state for the runtime;
- keeps unknown event times unresolved and produces the same state for the same manifest/time.

This is still a renderer-neutral playback evaluator. A native O3DE runtime must consume its state, bind it to verified prefabs and skeletons, and implement the actual actor/prop animation and interactive controls.

### One-command rebuild

After the architectural/structural workflow, event quantities and project productivity inputs are available, the same user-selected resource plan can rebuild the Gantt and the cinematic scene together:

```bash
aster-rebuild-4d \
  --workflow workflow.json \
  --plan resource-plan.json \
  --elements element-crosswalk.json \
  --assets verified-asset-bindings.json \
  --output rebuilt-4d-project.json \
  --at-hours 0
``

The combined output contains the recalculated `schedule` (Gantt source), `resource_plan` (editable crew/method/equipment decisions), `cinematic_scene` (same allocations translated to actors, machinery, props and shots), and initial `playback_state`. A scene with missing or unverified assets is still exported for inspection but returns a non-zero review status; it is not treated as render-ready.
