# ASTER Synthetic Teaching Drawing Corpus — Intake Report

Generated: 2026-12-06T15:30:47.359705+00:00

## Inventory

- Synthetic matched project packages: **120**
- Architectural DXF sheets: **120**
- Structural DXF sheets: **120**
- Synthetic matched pairs: **120**
- Architectural PNG previews: **120**
- Structural PNG previews: **120**
- Real-drawing target credit: **0** (synthetic material is never counted as real drawings).

## Building type coverage

| Building type | Paired projects | Architecture sheets | Structural sheets |
|---|---:|---:|---:|
| bungalow | 24 | 24 | 24 |
| single storey public building | 16 | 16 | 16 |
| two storey building | 24 | 24 | 24 |
| three storey building | 16 | 16 | 16 |
| industrial building | 20 | 20 | 20 |
| historical building | 20 | 20 | 20 |

## Pairing

Every architectural A-101 sheet and structural S-101 sheet shares the same synthetic project ID, project variant seed and type label. These are **synthetic matched pairs**, not verified real-world project pairs.

## What each sheet contains

- Architectural: ground/upper floor plans where applicable, room/space labels, door and window symbols, roof plan, elevation, section, grid references and illustrative dimensions.
- Structural: conceptual foundation/support layout, beam/slab/roof framing grid, structural section/load-path cues and typical junction/frame details.
- Project metadata: building type, storey count, matching project ID, synthetic provenance, source-file hashes and curriculum paths.

## Engineering limitations

All member sizing, loads, soil data, material strengths, reinforcement specifications and code checks are deliberately unspecified. These drawings teach document appearance, category recognition, view relationships and architecture/structure pairing only. They are not construction documents and cannot be used to select a safe structural system or size a member.

## Output layout

- `projects/SYN-BLDG-xxxx/` — one paired architecture and structural drawing package per project.
- `manifest.json` — complete package and checksum manifest.
- `curriculum_index.json` — separate synthetic curriculum index.
- `../curriculum/aster_synthetic_drawing_examples_v1.json` — canonical curriculum registry copy.
