# ASTER evidence-aware 4D cinematic pipeline

## Purpose

ASTER's 4D view is intended to be a real-time, inspectable construction simulation that can also produce a deterministic cinematic render. It is not a generic movie assembled from a drawing. The architectural/structural model, reviewed construction method, dependency schedule and element identities drive every visible operation.

This branch adds the first schedule-to-scene interface for an O3DE runtime. It is a foundation for the renderer, not a claim that the engine is already integrated or that an MP4 is now rendered.

## Archive audit

### O3DE

The supplied source archive includes the Atom physically based renderer, EMotionFX actor/animation systems, Maestro/Track View cinematic sequencing, Camera and PhysX Gems. This is a suitable open-source engine base for an ASTER-specific construction visualisation layer.

The archive is source code, not a built editor or runtime. The inspected Track View Python API exposes sequence and playback operations, but ASTER still needs a fixed-clock event evaluator and runtime components to bind schedule beats to workers, machines and element visibility. The inspected frame-capture tool is editor-side; standalone frame capture, verification, resume and local video muxing remain to be implemented.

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

## Render target

Default target: O3DE Atom PBR, 3840×2160, 24 fps, physically based exposure, shot-specific depth of field and deterministic frame-sequence capture before local video muxing. This is an output target, not a real-time performance guarantee. Quality depends on the GPU, geometry, materials, rigged characters, animation, lighting, camera direction, and render configuration.

## Runtime work still required

1. Import and verify IFC/GLB and ASTER element crosswalks; resolve units, axis, origin, hierarchy, materials, licences and provenance.
2. Build O3DE Gems/components for ASTER event playback, stable element-to-entity binding and time scrubbing.
3. Convert each beat to validated character state transitions, locomotion, reach, tool grips/contact and retargeted animation.
4. Add explicit crane, pump, mixer, vibrator and excavator kinematics from reviewed method/lift plans; do not invent machine routes.
5. Add work-zone, collision, support, suspended-load and PPE checks; stop or flag an invalid scene rather than animate unsafe actions.
6. Add cinematic camera rails, lighting, materials, atmosphere, shadows, motion blur and colour management.
7. Implement deterministic frame capture with checksums, resumable render jobs and local video muxing.
8. Validate frame accuracy, deterministic replay and actual visual quality on supported desktop GPUs.

## Acceptance target

The first reviewable cinematic should show one complete reinforced-concrete cycle on a small three-storey house: accepted foundation preparation; reviewed column cage geometry with actual links/bars; carpenter-built shutters and props; beam/slab rebar; concrete pump, mixer, vibrator and finishing; curing and inspection hold points; and progression to the next storey. Actors must wear role-specific PPE and interact with the actual objects. Every clip must be selectable and traceable to source drawings, model elements and schedule events.

A real architectural drawing package must first pass ASTER's drawing intake, scale, level, orientation and geometry review. Architectural plans alone do not establish structural design or reinforcement. The supplied fixture is not a completed three-bedroom structural design.

