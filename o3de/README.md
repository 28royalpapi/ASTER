# ASTER Construction Cinematics O3DE Gem

This folder contains ASTER's first native O3DE playback/runtime bridge.

## Implemented runtime surface

- `ConstructionPlaybackSystemComponent` loads an `aster.cinematic.scene.v1` JSON manifest.
- One O3DE TickBus clock evaluates the ASTER event schedule and broadcasts active event, beat, camera, worker, machine and shared-equipment requests.
- Manifest element geometry and reinforcement crosswalks (stable element IDs, storeys, source references, verified asset state and metric bounds) are published once through `OnSceneElementsLoaded`; lightweight per-time element progress/visibility is then included in playback snapshots.
- `ConstructionSpawnableSceneBindingComponent` resolves only explicitly verified O3DE `.spawnable` assets, requires a verified project-space transform and verified root-entity index, creates an `EntitySpawnTicket`, applies the transform to that root before insertion, and keeps the element's Atom meshes hidden until its linked 4D activity makes the element visible. Asset loading is demand-driven on first 4D visibility; spawn completion entity IDs are handed back to the O3DE tick thread before visibility is changed. The binder cancels queued work on project reset and refuses to expose a prefab if its configured root transform was not applied.
- A plain `.glb` or IFC geometry URI is not treated as a compiled O3DE Spawnable. The asset must be converted/imported into an O3DE prefab/Spawnable and referenced explicitly by the manifest.
- Worker requests preserve role clothing, vest colour, PPE, rig requirements and headcount. An actor request becomes active only while a current beat assigns its role, and the snapshot carries the active animation-intent ID(s).
- Machine snapshots preserve requested quantity, moving-part tags and the safe-operating-zone note. These are scene-binding instructions, not a kinematic simulation by themselves.
- External scene-binding components can subscribe to `PlaybackNotificationBus` and use event/element IDs to drive visible entities, EMotionFX actors, props, machine animation and camera rails.
- `PlaybackRequestBus` exposes manifest load, play/pause, exact time scrub, exact frame-index scrub and playback speed.
- The deterministic frame-sequence controller sets exact simulation time, publishes scene state, gives the renderer a tick, captures a screenshot and waits for Atom readback completion before advancing.
- Final capture is blocked unless the ASTER scene manifest's asset/geometry validation status is `ready_for_scene_assembly`.

## Add to an O3DE project

Register this Gem as an external Gem for the O3DE project, enable `ASTERConstructionCinematics` and ensure the project also enables Atom (which provides `Atom_Feature_Common`). The Gem's CMake target has a dependency on `Gem::Atom_Feature_Common`.

The supplied archive is an O3DE source tree, not a prebuilt ASTER application. Build the Gem against the same O3DE source/build configuration selected for the ASTER desktop target. This repository does not yet contain a complete O3DE project configuration or a compiled Gem binary.

## Runtime request API

The component is registered as a required system component by the Gem module. The application/UI should send requests through `PlaybackRequestBus`:

- `LoadManifest(path)`
- `SetPlaying(true/false)`
- `SetTimeSeconds(seconds)`
- `SetFrameIndex(frame)`
- `SetPlaybackSpeed(multiplier)`
- `BeginFrameSequence(outputDirectory, startFrame, endFrame, filenamePrefix)`
- `CancelFrameSequence()`

Subscribe to `PlaybackNotificationBus` before loading the manifest. `OnSceneElementsLoaded` supplies the stable element/geometry crosswalk once; `OnPlaybackStateChanged` supplies active events, per-element construction progress/visibility, active animation-beat workers, machines, props and camera shots. A worker request contains its event/role IDs, requested headcount, clothing, vest colour, PPE, rig requirements and active animation intent(s). Scene-binding code should spawn only a verified asset; a request marked `asset_required` or `reference_unverified` is not permission to create a final-render actor.

## Render and export

The frame-sequence API writes files named `<prefix>_000000.ppm`, etc. It uses Atom's default-window `CaptureScreenshot` request from the supplied O3DE FrameCaptureBus. It pauses the simulation clock during readback and waits for completion before continuing. This is a deterministic, frame-by-frame capture contract, not yet the separate high-resolution camera pipeline shown in O3DE's editor Track View helper.

After all frames are captured, use the local muxer:

```bash
aster-mux-cinematic \
  --input-dir /path/to/aster-frames \
  --prefix aster_frame \
  --start-frame 0 \
  --end-frame 239 \
  --fps 24 \
  --output /path/to/aster-construction.mp4
```

The muxer verifies contiguous PPM files and identical dimensions before invoking FFmpeg without a shell. It uses H.264/libx264 with yuv420p and fast-start MP4 layout. FFmpeg is a local tool, not a paid ASTER service. No cloud upload or subscription is required.

## Not complete yet

This Gem now has a native element Spawnable binding path: verified building-element prefabs can be instantiated at their explicit project transform and revealed/hidden from the shared 4D clock. It still does **not** create MakeHuman-derived workers, clothing/PPE meshes, hand IK/tool grips, trade animation, moving scaffold/head pans/concrete mixers/cranes/pumps, machine kinematics, collision-aware safety zones, camera rails, cinematic lighting/material authoring or an end-to-end rendered construction video. Actor and machinery prefab placement/motion remain method/asset inputs, not invented defaults. The Gem has not yet been compiled against the uploaded O3DE source archive, and no verified `.spawnable` element prefabs have been supplied in the repository fixture.
