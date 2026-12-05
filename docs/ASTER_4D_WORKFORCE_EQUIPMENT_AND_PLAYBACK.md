# ASTER 4D workforce, equipment and playback contract

## Product behaviour

ASTER's construction simulation must be derived from reviewed building geometry, explicit construction methods, quantities, resource choices and a dependency graph. A change in workers or machinery must recalculate both the Gantt programme and the 3D scene. It is not enough to change a caption on a video.

This layer is intentionally ready for the later ASTER intelligence system without implementing an AI optimiser here. The current resource planner accepts explicit candidate choices, computes their effects deterministically and exposes evidence/assumption status. The future intelligence layer can propose or compare candidates through this interface.

## Workforce intelligence is deliberately deferred

ASTER must not prescribe a fixed mason/carpenter/steel-fixer headcount from storey count alone, nor publish the current resource preset as a Nigerian workforce average. A small building with a very large floor plate and a compact multi-storey building can require materially different gangs, access and production arrangements.

The future workforce-intelligence path must first derive accepted quantities and work fronts from the reviewed architectural/structural model and BOQ: wall area/volume by level, structural concrete volumes, reinforcement weights and bar operations, formwork areas, excavation quantities, member geometry, access constraints and sequence dependencies. It must then bind a productivity basis whose Nigerian/site/project scope is actually applicable. Without measured or defensible productivity evidence, ASTER should report a provisional range or unknown, not fabricate a minimum crew.

The resource-planning code in this branch is a deterministic prototype for consuming explicit project inputs. Its historic starter numbers and one-storey research rates are not authoritative recommendations and are not the intelligence model. Workforce sizing, cost optimisation and Nigerian average productivity inference are parked until the curriculum and reviewed training examples support those capabilities.

Excavation is similarly method-dependent. Hoe/shovel/manual excavation can be suitable for smaller or constrained work, while an excavator may suit a larger accessible excavation; neither is universally correct. ASTER must infer candidate methods from quantity, depth, ground conditions, access, services, spoil handling, groundwater, safety and project evidence.

The method alternatives currently catalogued—site mixer/head pans, wheelbarrows, dumper, material hoist/skip, crane/skip and concrete pump—are vocabulary for scene representation, not a predetermined site setup. The selected, reviewed method must determine the actors, machines and sequence shown in 4D. Construction printing is not a default conventional building method.

**Scaffold is not a hoist.** It is an access/working platform. If head pans are carried, the scene must show labourers carrying them along an approved scaffold access route; if a material hoist, crane/skip, dumper or pump is selected, its own equipment and safe operation must be shown.

## Role appearance and deployment

The default project visual vest palette is:

| Trade / role | Reflective vest colour |
|---|---|
| Site engineer | Red |
| Surveyor | Green |
| Mason | Blue |
| Formwork carpenter | Orange |
| Steel fixer | Yellow |
| General labourer / head-pan carrier | Slate grey |
| Foreman | White |
| Quality inspector | Purple |
| Concrete mixer operator | Teal |
| Concrete finisher | Cyan |
| Concrete vibrator operator | Violet |
| Pump operator | Orange-red |
| Crane operator | Charcoal with lime trim |
| Rigger / banksman | Lime green |

These are ASTER's editable visual role conventions, not a claim that vest colours are mandated by Nigerian safety regulations. The role still requires the PPE list, clothing and task hazards defined in the worker library. Site-specific PPE rules and applicable safety requirements take precedence.

Actors are not spawned merely because a role exists in a library. The scene consumes the crew that the reviewed work package actually assigns; until workforce intelligence is validated, ASTER must not infer a headcount. A worker role with no explicit assignment is not silently filled with a fake actor. Each actor instance needs a verified rigged asset, role vest material, PPE layers and tool sockets.

A surveyor appears only for scheduled setting-out, survey-control or level-transfer activities. If the construction sequence contains no such activity, the surveyor is not placed on site for decoration. The same principle applies to engineers, inspectors, riggers and operators: the work package must call for them.

## Equipment alternatives and Gantt recalculation

The resource catalogue separates access equipment from work-method options. Concrete vertical transport can be selected per activity:

- Site mixer + head pans.
- Site mixer + wheelbarrows.
- Site mixer + dumper.
- Site mixer + crane and skip.
- Ready-mix / concrete pump.
- Site mixer + material hoist / skip.

The selected method contributes its crew profile, machine requirements, shared props, machine-profile IDs and visual choreography. The resource scheduler checks crew and equipment capacity. One site mixer, hoist, pump or crane cannot be used by simultaneous tasks beyond the selected available count. Changing a method or available worker count recalculates activity duration, start and finish offsets, makespan, event actor counts and machine assignments.

A Lagos State field study observed 167 concrete pours at 25 selected sites. It reported mean overall placement outputs of 3.21 m³/h for head pans, 6.69 m³/h for wheelbarrows, 8.53 m³/h for dumpers and 11.24 m³/h for cranes. Crucially, the authors limited the sampled projects to bungalows and single-storey residential, commercial and office sites. ASTER records these as field-study context only and refuses to auto-apply those rates to a three-storey project. Multi-storey activities must use a project-specific output rate or a benchmark whose scope is applicable.

A 2025 Benin City masonry study surveyed 150 masons and identified skill, experience, tool quality, motivation, training and weather as productivity influences. It does not establish one universal masonry crew size or output rate. ASTER therefore asks for a project/site production input for masonry rather than fabricating a measured Nigerian average.

## Economy and speed

"Fastest" is not automatically "most economical." A crane may reduce labour and placement time while increasing hire, mobilisation, fuel, lift-planning, operator and site-logistics costs. Head-pan carrying may avoid machine hire but consume more labour time and carry different ergonomic and safety constraints.

ASTER currently reports only a **partial direct-resource cost** when user-supplied labour and exclusive-equipment rates are complete. It excludes materials, waste, transport/deliveries, scaffold/access hire and erection, fuel/power unless included in the equipment rate, mobilisation, maintenance, temporary works, site overhead, weather and delay risk. The result is labelled `partial_direct_cost_comparison_only`, never a full project estimate or proof that a method is "cheapest." Where rates are incomplete, the status is `cost_not_comparable_missing_project_rates`. The later intelligence layer can present cost/time/quality/safety trade-offs and show a Pareto shortlist instead of hiding the assumptions in a single score.

## New implementation

- `src/aster_core/resource_planning.py`: deterministic resource-aware rescheduling with task-level quantities, production inputs, crew allocations, equipment capacities, resource contention and cost-evidence status.
- `src/aster_core/resource_planning_cli.py`: `aster-replan-4d`.
- `src/aster_core/playback.py`: deterministic time-scrub evaluator for active events, beats, cameras, workers, machines, props and element activity states.
- `src/aster_core/playback_cli.py`: `aster-playback-state` for exact-time inspection.
- `data/resource_presets_v1.json`: starter crew counts, vest colours, equipment options, method-specific machine requirements and source scope.
- `data/aster_resource_plan_v1.schema.json`: input contract.
- `examples/three_storey_resource_plan.json`: synthetic, editable three-storey example inputs.
- `cinematic.py`: worker actor requests now carry assigned headcount and vest colour; concrete-placement choreography changes according to head-pan, wheelbarrow, dumper, crane/skip, pump or material-hoist method.
- Scene manifests expose site-wide scaffold/shared-kit requests and event-specific machines/props, all requiring real asset import and verification.

## Commands

First build the existing workflow from a source-verified architectural/structural project. Then replan its schedule from a user-editable resource plan:

```bash
aster-replan-4d \
  --workflow /path/to/aster-workflow.json \
  --plan examples/three_storey_resource_plan.json \
  --output /tmp/aster-workflow-resourced.json
```

Then create the 3D scene manifest using the revised schedule and element crosswalk:

```bash
aster-cinematic \
  --workflow /tmp/aster-workflow-resourced.json \
  --elements /path/to/reviewed-element-crosswalk.json \
  --assets /path/to/verified-asset-bindings.json \
  --output /tmp/aster-scene.json
```

The three-storey example quantities and output rates are illustrative project inputs, not measured productivity. Replace them with quantities from accepted BIM/BOQ and project-specific production data. The output will remain review-required until geometry, worker rigs, equipment prefabs and shared props have passed import/scale/rig/licence checks.


To inspect exactly what the viewport should show at a specific simulation timestamp:

```bash
aster-playback-state \
  --manifest /tmp/aster-scene.json \
  --time-seconds 120
```

Playback intervals are half-open `[start,end)`. At the same manifest and timestamp, ASTER returns the same active event, beat, actor, machine, prop and camera state. The O3DE runtime must drive the evaluator from a fixed simulation clock; it must not run a second independent Gantt clock.

## Intended 4D interface

The 3D viewport stays central, with an element/storey tree and evidence inspector. Playback controls include play/pause, restart, previous/next activity, speed, time scrubber, camera bookmarks and deterministic replay. The bottom panel contains a dependency-aware Gantt chart using the same event IDs/time offsets as the scene. Selecting a Gantt bar focuses its exact building element and construction operation; selecting an element filters/highlights its activities.

The resource panel is grouped into:
1. **Work crews:** recommended role counts, +/- controls, task crew overrides, cost per shift and a vest-colour legend.
2. **Construction methods:** access system, batching, vertical transport, placement, compaction and lifting method.
3. **Machinery and tools:** count, availability, hire/operating cost, operator role and safe work zone.
4. **Programme and comparison:** revised Gantt, makespan, resource conflicts, labour demand, equipment utilisation, cost completeness and before/after delta.

Changing any relevant crew or method input must trigger one deterministic reschedule and one updated scene manifest. The Gantt and 3D playback must never use separate, drifting schedules. The future intelligence service will submit candidate resource plans to this same interface; it must not bypass the evidence and validation gates.

## Engine and asset reality

The supplied O3DE archive contains the Track View editor Python example, Atom frame-capture interfaces and EMotionFX integration sources. The Track View example uses `EditorLayerTrackViewRequestBus`, so it demonstrates editor-side sequencing APIs, not a finished standalone ASTER simulation runtime. The supplied Atom FrameCaptureBus supports screenshot capture to formats including PPM and DDS; ASTER still needs a fixed simulation clock, standalone capture loop, verified frame sequence and local video muxing.

The MakeHuman archive includes the clothes-chooser plugin but its `makehuman/data/clothes` directory contains no clothing asset files. It is therefore a character-authoring starting point, not a ready construction-worker wardrobe. ASTER still needs licensed workwear, role-specific coloured reflective vests, hard hats, gloves, boots, eye/hearing protection, safety harnesses where required, hand tools, head pans and rigged animation clips. All character/garment/prop assets need exact provenance and licence tracking.

## Acceptance gates

1. Same accepted drawing/BIM model, same resource plan and same simulation clock must reproduce identical element visibility and event timing.
2. Adding a mason must alter only activities where that role is used; no arbitrary workers appear in unrelated trades.
3. Choosing head pans must show the ground mixer, head pans, allocated carriers and scaffold access route—not a pump or crane.
4. Choosing crane/skip must add the crane, operator, rigger/banksman and skip choreography, enforce lift constraints and recalculate the Gantt.
5. Scaffold remains an access system unless an explicitly chosen access alternative changes it; do not treat scaffold as a hoist.
6. A surveyor appears only for an actual set-out or level/survey activity.
7. All event actors and machine movements map back to element IDs and schedule events.
8. Missing productivity/cost/site/asset evidence remains visibly unknown/review-required.
9. Frame capture and MP4 export are not accepted until the O3DE runtime is built, replay determinism is checked and frame/image quality is reviewed on supported desktop hardware.
