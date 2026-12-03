# ASTER Structural Solver and Local Intelligence Research (2 December 2026)

## Decision

Do not select one package as ASTER's complete structural design engine. ASTER needs separate, versioned engines for global structural analysis, reinforced-concrete/steel/material design checks, geotechnical calculations, drawing/model interpretation and independent verification. A finite-element solver does not automatically implement a building code, produce constructible reinforcement details or assess remaining service life.

## Candidate register

| Candidate | Evidence-backed scope | Licence / deployment note | ASTER decision |
|---|---|---|---|
| [PyNite](https://github.com/Frame3D/PyNite) | Python 3D linear-elastic structural analysis; P-Delta for frame structures; member loads, load combinations, rectangular plate elements, reactions, shear/moment/deflection output and reports. | MIT in the inspected repository. | First candidate for a controlled 3D-frame/plate benchmark. Not a complete code-design or geotechnical engine. |
| [anaStruct](https://github.com/anastruct/anaStruct) | 2D frames/trusses, member actions, displacement, load cases/combinations, geometric nonlinearity and section database features described by its README. | LGPL-3.0. | Useful for teaching and independent 2D benchmark cases; not a 3D building engine. |
| [fib StructuralCodes](https://github.com/fib-international/structuralcodes) | Code-oriented structural calculation components; project documentation and API need per-topic audit before relying on any particular code part. | Apache-2.0 in inspected repository. | Candidate for selected material/member checks after exact scope, edition and oracle validation. |
| [OpenSeesPy](https://openseespydoc.readthedocs.io/en/latest/) | Advanced structural analysis framework with broad element/material/analysis capabilities. | Current documentation notes Windows, Linux and macOS availability and a commercial redistribution licence requirement for applications redistributing OpenSeesPy. | Strong research/evaluation candidate, but do not embed or redistribute until licence path is clarified. |

## Required validation before integration

1. Pin immutable release/commit and record dependency tree, licence and platform support.
2. Build a benchmark set for beams, frames, multi-storey frames, plates/slabs, second-order response and stability.
3. Compare against analytical solutions and a genuinely independent solver/reference.
4. Test units, local/global axes, supports, releases, eccentricity, load combinations, mesh convergence and numerical singularities.
5. Record unsupported behaviours and solver limitations in each run.
6. Keep code-specific resistance/detailing checks separate from global analysis unless the package explicitly implements the exact adopted code edition and national parameters.
7. Cross-validate reinforcement results with an independent implementation and qualified engineer-reviewed cases.
8. Reject any candidate that cannot run reproducibly offline on Windows, Linux and macOS.

## Local model: who is the student?

The student, if ASTER uses fine-tuning, is the selected local language/reasoning model—not the entire engineering platform. The complete ASTER learner/runtime is a hybrid system:

- local LLM: natural-language interaction, clarification, explanations and tool orchestration;
- drawing perception: page/view classification, dimensions, symbols and evidence extraction;
- local knowledge retrieval: licensed/approved source documents, code metadata, project specifications and manuals;
- deterministic engineering engines: numerical calculation and design checks;
- independent oracles: reference solutions and regression tests;
- workflow/state engine: project identity, revisions, dependencies, approvals and stale-result invalidation.

A no-LLM baseline can execute explicit workflows, forms, rule engines and calculations, but will be less flexible at interpreting varied user language and coordinating ambiguous drawing packages. A local LLM is therefore recommended for the intended conversational workflow, but it must never be the numerical authority.

Qwen3-0.6B is a candidate baseline only. It should be compared with a larger locally runnable model and a no-LLM baseline on ASTER-specific held-out tests. Do not assume a 0.6B/0.8B model can learn all structural engineering, interpret full drawing packages and reliably operate tools merely by increasing the number of training examples.

## Dataset target

The 350,000-record target is a programme target, not data currently generated. Records must be distinct, source-provenanced and checked. Parametric synthetic examples are appropriate only where the parameter range and solver/reference are defensible. Code-dependent examples require lawful authoritative edition sources and clause maps. Whole building projects—not random members or pages—must be held out for evaluation.
