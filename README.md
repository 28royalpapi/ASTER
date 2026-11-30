# ASTER — 4D Construction Intelligence

ASTER is an engineering-first platform for designing, preparing, simulating and evaluating additive construction workflows. Its defining view is **3D geometry across time**: the user should be able to inspect not only the finished building, but also the layer-by-layer deposition process, machine movement, material use, constraints and construction sequence.

ASTER is not intended to be a chat window attached to a CAD viewer. Its intelligence must be grounded in executable engineering code, typed domain models, traceable evidence, machine-specific capabilities and repeatable validation.

## Product direction

- **Design input:** create native geometry or import conventional building designs and floor plans.
- **Engineering model:** represent building elements, materials, structural systems, openings, reinforcement assumptions and construction constraints.
- **Printer intelligence:** select a specific printer model/configuration and use sourced capability data rather than generic brand assumptions.
- **Process planning:** transform printable geometry into layers, deposition paths and a time-based construction plan.
- **4D simulation:** replay the planned process, layer by layer, with machine position, material deposition and process state.
- **Engineering intelligence:** explain constraints and propose alternatives through validated application tools—not unsupported free-form claims.

## Current implementation status

This repository was empty when work began on 30 November 2026. The initial commit establishes a small, dependency-free Python engineering core:

- typed printer capability and evidence models;
- an initial source-backed printer profile catalogue;
- a bounded layer/path planning kernel;
- explicit blockers and warnings for unknown or exceeded capabilities;
- a command-line demonstration that emits a timestamped layer sequence;
- automated tests and CI.

This is a foundation, **not** a complete CAD/BIM application, structural design package, machine controller or construction approval system.

## Important engineering boundary

A successful software simulation does not establish that a concrete mixture is printable, that interlayer bond strength is adequate, or that a building is structurally safe. ASTER must keep geometric/process feasibility separate from material qualification, structural verification, code compliance and approval by qualified professionals.

The first planner produces normalized motion candidates for simulation. It does not emit executable machine-specific G-code or robot commands.

## Quick start

Requires Python 3.11 or newer.

```bash
python -m pip install -e ".[dev]"
pytest
python -m aster_core.cli --job examples/demo_wall.json --profile cobod-bod2-standard
```

## Repository map

- `src/aster_core/` — deterministic engineering and process-planning kernel.
- `data/printers/` — machine-specific profiles with source evidence and unknowns.
- `docs/` — product architecture, engineering evidence policy and open-source audit.
- `tests/` — regression tests for constraints and planning behaviour.

## Near-term roadmap

1. Import a conventional floor plan and preserve its geometry/units.
2. Build wall/opening/structural-element representations.
3. Add robust slicing and path generation, evaluating open-source research implementations.
4. Add a 4D viewer that replays normalized moves and material deposition.
5. Add validated material/process models and Nigeria-relevant environmental conditions.
6. Add specific machine post-processors only after protocol and safety constraints are verified.
7. Establish physical-print validation datasets and engineering review gates.

See [Engineering Intelligence](docs/ENGINEERING_INTELLIGENCE.md), [Evidence Policy](docs/ENGINEERING_EVIDENCE_POLICY.md) and [Open-Source Audit](docs/OPEN_SOURCE_AUDIT.md).
