# ASTER cinematic source archive audit and runtime spike

## O3DE archive: exact reusable API evidence

The uploaded O3DE archive contains the following runtime/editor source code:

### Atom frame capture

`Gems/Atom/Feature/Common/Code/Include/Atom/Feature/Utils/FrameCaptureBus.h` defines:

- `FrameCaptureRequestBus::CanCapture()`
- `CaptureScreenshotForWindow(...)`
- `CaptureScreenshot(...)`
- `CaptureScreenshotWithPreview(...)`
- `CapturePassAttachment(...)`
- `CapturePassAttachmentWithCallback(...)`
- `FrameCaptureNotificationBus::OnFrameCaptureFinished(...)`

The source comments state that screenshot output formats currently include PPM and DDS. Capture is asynchronous: the request returns a capture ID and the notification bus reports when it has completed.

ASTER's first Gem uses the default-window `CaptureScreenshot` path, listens for completion, and only increments the frame index after the GPU readback callback has completed. This is intended to prevent frames from being silently skipped during slow capture. The local `aster-mux-cinematic` command validates the numbered PPM sequence and invokes FFmpeg to create an MP4.

### O3DE's editor high-resolution capture helper

The uploaded archive also contains:

- `Code/Editor/TrackView/AtomOutputFrameCapture.h`
- `Code/Editor/TrackView/AtomOutputFrameCapture.cpp`

This helper creates a render-to-texture pipeline named by the caller, uses the `MainCamera` view tag and a `MainPipelineRenderToTexture` root pass, resizes the output, updates a camera view/projection, and reads the `CopyToSwapChain/Output` attachment through `CapturePassAttachmentWithCallback`.

This is a useful starting point for ASTER's future independent high-resolution camera pipeline. It lives inside the O3DE editor's Track View code, so it is not directly the standalone runtime Gem. ASTER has not copied or compiled this helper yet.

### Track View is editor-facing

The supplied `Assets/Editor/Scripts/TrackView/example.py` and `AutomatedTesting/Gem/PythonTests/EditorPythonBindings/tests/Editor_TrackViewCommands_Works.py` call `EditorLayerTrackViewRequestBus` to create/delete sequences, inspect and set sequence time ranges, set the current sequence, play, add nodes and remove nodes.

This confirms editor Track View authoring/playback operations. It does not establish that those editor Python APIs are available in a packaged ASTER runtime. ASTER therefore uses its own runtime clock and event manifest, rather than depending on the editor-only Track View API for the actual construction playback.

## MakeHuman archive: exact licence and clothing evidence

The uploaded MakeHuman `LICENSE.md` explicitly separates source code from graphical assets:

- Source code (including Python, scripts and shaders) is released under AGPL.
- Bundled graphical assets (base meshes, proxies, textures, MHCLO clothing, poses and expressions) are released under CC0 1.0.
- The MakeHuman licence text says generated output is the user's data, subject to third-party asset rights.
- Third-party downloaded assets must be checked under their own licences.

The archive contains `makehuman/plugins/3_libraries_clothes_chooser.py`, which implements selecting clothing proxy assets, but the uploaded `makehuman/data/clothes/` folder contains **zero files**. The supplied archive is not a usable construction-worker clothing library. It does not provide the expected worker helmets, reflective jackets, gloves, safety boots, goggles, harnesses or trade-specific tools.

ASTER can use MakeHuman as a character-authoring source, but it must create or obtain actual clothing/props and validate each asset's licence, rig, unit scale, materials and export. The MakeHuman application/plugin source is not being embedded into the ASTER runtime Gem.

## Native ASTER Gem now present

`o3de/Gems/ASTERConstructionCinematics` adds:

- O3DE Gem metadata and CMake target.
- `ConstructionPlaybackSystemComponent`: reads the evidence-aware scene manifest, maintains the single 4D clock, evaluates event/beat/camera/actor/machine/prop state and broadcasts snapshots.
- `PlaybackRequestBus`: manifest load, play/pause, time scrub, exact frame index, speed control, single screenshot and frame-sequence capture.
- `PlaybackNotificationBus`: scene snapshots, screenshot result, sequence progress and completion.
- Deterministic capture sequence: set frame time -> publish the active scene state -> allow a render tick -> request Atom screenshot -> wait for readback completion -> move to the next exact frame.

The simulation clock is now the authority for the 3D scene and the Gantt playback. UI/Gantt controls must call this same request bus. The C++ bridge exposes event IDs and worker/machine/prop requests; the next scene-binding components must turn verified requests into actual O3DE entities and EMotionFX actors.

## Render and export contract

- The first Gem uses O3DE's default-window capture path. Output resolution is determined by the active render window/pipeline; it is not yet an independent 4K render.
- Atom FrameCaptureBus in the uploaded source documents PPM and DDS screenshot output. The local muxer currently accepts numbered binary PPM frames.
- A final frame sequence is gated on the ASTER manifest's `ready_for_scene_assembly` status. Geometry, rigged people/PPE, machine prefabs and shared props must be verified first.
- MP4 creation is local through FFmpeg. The exporter verifies missing frames and consistent dimensions before encoding.
- This is not yet a compiled or executed cinematic application. The O3DE Gem has not been built against the uploaded source tree, and no worker/machine prefab assets were supplied in either archive.

## Immediate next native milestones

1. Compile the Gem against the chosen O3DE source version and run a headless/editor smoke test that loads a synthetic ASTER manifest and scrubs to exact frames.
2. Add an element-binding component that maps ASTER element IDs to O3DE entities and hides/shows or animates them from event state.
3. Add verified prefab/actor binding and EMotionFX retargeted role-specific animation with IK hand/tool contacts.
4. Add machine kinematics and task-specific worker interactions for site mixer, head pans, scaffold access, material hoists, dumper, crane/skip and pump.
5. Add the editor Track View-style offscreen Atom pipeline as a **runtime** Gem feature for camera-selected high-resolution capture.
6. Add safe-work-zone and collision constraints, camera rails, physically based materials, lighting, atmosphere and cinematic post-processing.
7. Validate fixed-clock deterministic replay, complete frame count, PPM checksums and MP4 audio/video metadata on supported Windows/Linux/macOS hardware.
