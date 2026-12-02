# ASTER engineering-agent panel and local-model curriculum

**Status:** implementation foundation; no model has been trained and no live LLM agents are invoked by this module.

## 1. Correct division of responsibility

ASTER should contain a small local model that understands engineering work, selects and sequences native tools, asks for missing inputs, coordinates review roles and explains traceable results. The model must not be the numerical authority for structural or geotechnical design.

The intended boundary is:

1. **Evidence and project model:** imported drawings, IFC/BIM, survey and ground-investigation data, specifications, source references and units.
2. **Deterministic engineering tools:** versioned calculations, geometry, material/quantity take-off, dependency scheduling, process simulation and validation. Each result records inputs, units, basis, engine version and evidence.
3. **Local model/operator:** interprets the task, constructs a tool plan, invokes the approved tools, handles exceptions and explains the output. It must abstain when required inputs or supported checks are absent.
4. **Independent review panel:** separately tasked discipline reviewers inspect one immutable project revision, challenge assumptions and compare claims.
5. **Human release authority:** a qualified human reviews the evidence pack and makes the actual engineering/release decision.

Fine-tuning improves tool selection, schema use, discipline coordination, evidence handling and refusal behaviour. It does not turn model-generated prose into a verified calculation and it does not replace a structural or geotechnical solver.

## 2. Review panel now implemented

The module src/aster_core/agent_review.py provides a structured review contract and fail-closed panel aggregator.

The default panel requires six roles:

- Structural reviewer.
- Geotechnical reviewer.
- Quantity auditor.
- Construction planner.
- Standards and evidence reviewer.
- Independent checker.

Every packet must contain a distinct agent ID and run ID, a model identifier, a SHA-256 digest of the reviewed engineering artifact, the exact evidence references inspected, a disposition and structured findings. The coordinator checks role coverage, reviewer/run identity uniqueness, same-revision integrity, contradictions in shared claims, unresolved concerns and not-assessable findings.

The panel can return **ready_for_human_review**, but it can never return construction approval. Missing reviewers, a changed artifact, an unresolved concern, conflicting claims or insufficient investigation data keep the package on hold. The evidence references are identifiers supplied by the calling application; this module does not independently prove that a reference is authentic or that a reviewer truly opened it.

### Independence is more than six prompts

Distinct role IDs and runs provide traceable separation, not mathematical proof of independent judgement. Two agents backed by the same model weights can share blind spots. The production design should therefore add:

- Separate role prompts, narrow input scopes and separate context windows.
- A deterministic checker for arithmetic, units, geometry, dependencies and quantity reconciliation.
- A second model family or independently implemented reference calculation for high-consequence checks where practical.
- A blind review pass before reviewers see each other's conclusions.
- Explicit claim comparison and a disagreement-resolution queue.
- Human review for every proposed engineering release.

The current aggregator implements the packet/provenance and decision policy. It does not start model instances, provide a second model, or perform structural/geotechnical checks.

## 3. Master conventional-building curriculum

The active master specification is `data/curriculum/aster_master_conventional_building_curriculum.json`, documented in `docs/ASTER_MASTER_CONVENTIONAL_BUILDING_CURRICULUM.md`.

It currently defines **5 learning schools, 29 modules, 58 lessons and 145 structured worked-example blueprints**:

1. Document and building intelligence.
2. Engineering, structural analysis and code intelligence.
3. Structural BIM, detailing, materials and quantities.
4. Conventional construction methodology and project planning.
5. 4D construction intelligence.

The active phase-one scope is conventional building, with emphasis on the superstructure from ground floor through roof. Detailed substructure/geotechnical design is a later phase. 3D concrete printing and additive/hybrid construction have been moved to deferred research scope rather than being a phase-one curriculum requirement.

The manifest explicitly covers multi-page PDF, DOCX and image intake; page classification and cross-sheet reasoning; code family, jurisdiction, edition and National Annex selection; structural mechanics and boundary conditions; slab/beam/column design; stairs, lintels and roof systems; structural BIM and reinforcement; block dimensions and placement; concrete mix qualification; unpriced BOQ; workforce/productivity; calendars and critical path; and operation-level 4D. It also specifies a separate existing-structural-drawing assessment workflow and the evidence required before discussing service life.

The 145 example blueprints are scenario outlines with required inputs, expected evidence, expected outputs, failure traps and review methods. They are **not generated training data or independently verified labels**. The earlier `engineering_operator_curriculum.json` remains as the original v1 operator-curriculum record; the master v2 file is the active specification.

The revised `aster-audit-curriculum` command now checks school/module/lesson coverage, structured examples, task counts, code-selection safeguards, block dimensions, mix-change safeguards, workforce-impact rules, drawing/lifespan limitations and prerequisite integrity. A passing audit validates specification structure only. It does not certify training readiness, model performance or engineering capability.

## 4. Training plan and data integrity

The training path should be staged:

1. **Freeze the tool contracts.** Version the schemas and native tool behaviour that the model is allowed to call. Mark unavailable tools as unavailable; do not train fake successful calls.
2. **Build reference tasks.** Assemble worked structural, geotechnical, quantity, scheduling and simulation cases with independently checked expected outputs and cited project inputs.
3. **Create tool-use demonstrations.** Record task interpretation, missing-input questions, tool selection, actual tool execution, returned values, error handling and final evidence-linked response.
4. **Add counterexamples.** Include wrong units, conflicting sheets, missing boreholes, wrong code editions, unsupported member types, unqualified concrete mixes, double-counted quantities, impossible schedules and misleading source documents.
5. **Split by complete project.** Keep all related drawings, revisions, models and derived examples from one project in one split. Randomly splitting near-duplicate records would leak answers into the test set.
6. **Run expert and deterministic audit.** Structural/geotechnical answers require qualified review; arithmetic and units also need independent calculation checks. Synthetic examples must be labelled and cannot be presented as field measurements.
7. **Fine-tune and benchmark.** Start with supervised tool-use fine-tuning on a small local base model selected against ASTER's offline desktop hardware targets. Compare with the untuned baseline. Only investigate preference optimisation after reliable reference labels and a trustworthy evaluator exist.
8. **Package and regress offline.** Test the selected checkpoint on held-out complete projects, native ASTER execution, adversarial refusal cases, startup/memory limits and Windows/Linux/macOS offline packaging.

A very large count of generated examples is not a quality guarantee. Coverage by discipline, independent correctness, project-level holdouts, rare failure cases and actual native-tool execution matter more than a headline example count. The master specification contains 145 example blueprints, but no generated training-record count or verified dataset count is claimed.

## 5. Engineering verification, BOQ, programme and 4D relationship

This work complements the existing quantity/BOQ and schedule foundations; it does not complete them. Current quantities still depend on supplied dimensions, material assumptions, geometry or design-issued reinforcement. The standards registry is reference metadata; full EC2/EC7 calculation coverage is not implemented. The 4DBIM work remains schedule interchange, not the complete realistic animated desktop simulator.

The future review packet should consume a versioned package containing at least:

- Design basis and all nationally determined parameters.
- Load cases/combinations and structural calculation traces.
- Geotechnical investigation, derived parameters and foundation checks.
- Reinforcement model, bar marks and bending schedules.
- Unpriced BOQ, material conversion assumptions and activity allocations.
- Method statements, logic-linked programme and resource constraints.
- 4D operation states, geometry references and simulation limitations.

Whenever a change affects the artifact digest, all previous review packets become stale and must be regenerated. No changed model may inherit approval from an earlier revision.

## 6. Current limits

- No local base model has been selected, fine-tuned, quantized or bundled.
- No training corpus has been generated or independently audited.
- The review coordinator does not invoke LLMs or verify the truth of submitted evidence references.
- No complete structural design or EC7 geotechnical design engine is integrated.
- No full high-fidelity 4D animation, worker/equipment choreography or accelerated local video export is implemented here.
- Human approval is mandatory; ASTER does not issue professional certification.

The intended acceleration comes from making the workflow reproducible and parallel, while refusing to skip evidence and validation gates.


## Answer-bearing example bank (supplements the blueprints)

The 145 module blueprints specify example families; they must not be confused with worked training records. The separate `data/training/aster_foundational_worked_examples_v1.json` bank now contains 51 synthetic answer-bearing cases: 17 source-gated code-learning cases, 19 transparent numeric examples, 6 drawing/document cases, 8 planning/4D cases and 2 existing-structure/service-life cases. Every case carries inputs, worked reasoning, expected output, independent checks, negative variants and limitations.

Run `aster-audit-examples` to validate the case-bank structure. A passing audit does not make these cases fine-tuning-ready: numeric oracles require independent validation, code records require lawful edition-specific sources and exact National Annex/parameter references, drawing cases require annotated source assets, and high-consequence labels require qualified review. The bank remains synthetic and pending review. Do not report its 51 cases as generated or approved training records.
