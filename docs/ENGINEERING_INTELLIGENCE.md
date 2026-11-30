# ASTER Engineering Intelligence

## Product rule

ASTER's intelligence is part of the construction application and its engineering workflow. It is not a generic chatbot placed beside a CAD viewer. The system must understand the domain well enough to operate the application through code, inspect models, call deterministic engineering tools, explain results and expose the evidence behind decisions.

## What the model must understand

1. **Software and geometry code:** project structure, APIs, data structures, geometric kernels, coordinate systems, units, transformations, topology, meshes, CAD/BIM exchange formats and toolpath representations.
2. **Additive construction:** extrusion/deposition, bead geometry, slicing, layer sequencing, path continuity, printhead orientation, machine kinematics, travel moves, pump/material delivery and collision constraints.
3. **Materials and process engineering:** rheology, workability, pumpability, extrudability, buildability, open time, setting behaviour, shrinkage, curing, interlayer bond, aggregate grading and environmental sensitivity.
4. **Structural engineering:** load paths, stability, reinforcement, wall systems, connections, foundations, anisotropy, serviceability and failure modes.
5. **4D simulation:** geometry plus time, process state, deposition events, machine pose, material state and event-by-event replay.
6. **Machine capability:** the exact printer model, hardware configuration, working envelope, nozzle, material delivery, environmental limits, control interface and supported output dialect.

## Architecture: model + code + evidence

The intended intelligence loop is:

1. Interpret the user's design intent and current application state.
2. Build a typed, inspectable engineering plan.
3. Select application tools by their declared contracts.
4. Execute geometry/process operations in deterministic code.
5. Run geometric, machine and engineering validators.
6. Compare results to source-backed capability records and validated datasets.
7. Explain what passed, failed, remains unknown and why.
8. Ask for expert review when the result crosses a material, structural, safety or regulatory boundary.

The language model must not be the authority for dimensions, machine limits, structural safety or mix approval. It orchestrates and explains; deterministic code and validated engineering models calculate; evidence records support claims.

## Model development

The eventual ASTER model should be code-capable and engineering-specialised. Training/evaluation data should include:

- real source code and API documentation for selected geometry, slicing and simulation engines;
- carefully licensed CAD/BIM and 3D concrete printing repositories;
- worked engineering problems with units, assumptions, calculation traces and independently checked answers;
- machine manuals and model-specific capability records;
- material test datasets, including rheology, buildability and interlayer bond under documented test conditions;
- simulation traces paired with expected process states;
- failure cases, counterexamples and explicit "insufficient evidence" examples.

Do not train only on unverified generated answers. Every technical record should carry provenance, version, units, assumptions, applicable machine/material and validation status. Synthetic examples may expand coverage, but must be labelled and checked.

## Evaluation gates

- **Code competence:** can the model inspect and modify ASTER code without breaking tests?
- **Geometry competence:** unit correctness, valid topology, opening preservation and deterministic round-trip tests.
- **Process competence:** slice reproducibility, path continuity, collision and reach checks.
- **Machine competence:** does a plan obey the exact printer profile and its configuration?
- **Engineering competence:** are material/process predictions calibrated against measured data?
- **Uncertainty competence:** does it abstain when evidence is missing or outside its validation domain?
- **Reproducibility:** same input, profile and engine version produce the same plan and trace.

A conversational answer is not proof of understanding. The evidence is a correct, reproducible operation with tests and traceable outputs.

## Current boundary

The first codebase implements only source-aware printer profiles and a basic, machine-neutral layer/path planning kernel. No fine-tuned model, CAD import, concrete constitutive model, structural solver, 4D renderer, or machine controller is implemented yet.
