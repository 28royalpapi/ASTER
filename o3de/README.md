# ASTER Construction Cinematics O3DE Gem

This folder contains ASTER's first native O3DE playback/runtime bridge.

## What is implemented

- `ConstructionPlaybackSystemComponent` loads an `aster.cinematic.scene.v1` JSON manifest.
- One O3DE TickBus clock evaluates the ASTER event schedule and broadcasts active event, element, beat, camera, worker, machine and shared-equipment requests.
- External scene-binding components can subscribe to `PlaybackNotificationBus` and use event/element IDs to drive visible entities, EMotionFX actors, props, machine animation and camera rails.
- `PlaybackRequestBus` exposes manifest load, play/pause, exact time scrub, exact frame-index scrub and playback speed.
- A deterministic frame-sequence capture controller sets the exact simulation time, waits one render tick, requests an Atom screenshot and waits for `FrameCaptureNotificationBus` completion before advancing to the next frame.
- Final capture is blocked unless the ASTER scene manifest's asset/geometry validation status is `ready_for_scene_assembly`.

## Add to an O3DE project

Register this Gem as an external Gem for the O3DE project, enable `ASTERConstructionCinematics` and ensure the project also enables Atom (which provides `Atom_Feature_Common`). The Gem's CMake target has a dependency on `Gem::Atom_Feature_Common`.

The supplied archive is an O3DE source tree, not a prebuilt ASTER application. Build the Gem against the same O3DE source/build configuration selected for the ASTER desktop target. This repository does not yet contain a complete O3DE project configuration or a compiled Gem binary.

## Runtime API

The component is registered as a required system component by the Gem module. The application/UI should send requests through `PlaybackRequestBus`:

- `LoadManifest(path)`
- `SetPlaying(true/false)`
- `SetTimeSeconds(seconds)`
- `SetFrameIndex(frame)`
- `SetPlaybackSpeed(multiplier)`
- `BeginFrameSequence(outputDirectory, startFrame, endFrame, filenamePrefix)`
- `CancelFrameSequence()`

Subscribe to `PlaybackNotificationBus` to receive snapshots and frame-capture progress/completion. A worker request contains its event ID, role ID, headcount, asset URI and verification status. Scene-binding code should spawn only a verified asset; a request marked `asset_required` or `reference_unverified` is not permission to create a final-render actor.

The frame-sequence API writes files named `<prefix>_000000.ppm`, etc. It uses Atom's default-window `CaptureScreenshot` request from the supplied O3DE FrameCaptureBus. It pauses the simulation clock during readback and waits for completion before continuing. This is a frame-by-frame deterministic capture contract, not yet the separate high-resolution camera pipeline shown in O3DE's editor Track View helper.

## Export the numbered frames to MP4

Install a local FFmpeg build and run:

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

This Gem is the native time/state/capture bridge. It does **not** yet instantiate prefabs, generate worker meshes, retarget animations, bind hand IK/tool grips, animate scaffold/head pans/concrete mixers/cranes/pumps, implement collision-aware safety zones, move camera rails, or create materials and lighting. Those require the next O3DE scene-binding/asset-runtime implementation and verified assets. The Gem has not yet been compiled against the uploaded O3DE source archive.
