# ASTER worked-example bank — conventional buildings

## Why this bank exists

The master curriculum's 145 example blueprints specify *what kinds of examples should be created*. They are not worked training records. This bank adds substantive synthetic teaching cases with declared inputs, a worked solution or evidence-reasoning path, expected answers, independent checks, negative variants and explicit limitations.

Run the audit:

```bash
aster-audit-examples
```

The audit checks the structure and coverage of the examples. A passing result does **not** mean that engineering answers have been professionally approved or that a model is ready for fine-tuning.

## Current bank inventory

- **51 answer-bearing synthetic cases**
- **17 code-application/source-retrieval cases**
- **19 numeric worked examples**
- **6 drawing/document intelligence cases**
- **8 construction-planning and 4D cases**
- **2 existing-structure and service-life assessment cases**
- All five ASTER learning schools are represented.

The JSON file is `data/training/aster_foundational_worked_examples_v1.json`.

## What the examples teach

### Document and building intelligence

The cases teach floor-count reconstruction from multiple sheets, classification of plans/elevations/sections/roof plans, revision precedence, cross-sheet stair coordination, written-dimension conflicts, raster/vector ingestion failures and page-level reporting. They deliberately teach ASTER not to infer structural columns from architectural wall lines.

The next expansion must attach actual annotated PDF/DOCX/image packages with sheet-level ground-truth labels, page coordinates, dimensions, grids, openings, levels and revision lineage. The current cases are semantic/evidence exercises; they are not a replacement for a labelled drawing corpus or an OCR benchmark.

### Code intelligence

The bank includes source-gated learning cases for BS EN 1990 through BS EN 1999, legacy BS 8110/5950/5628/5268, and supporting material/execution standards.

These are not invented code summaries. Each case teaches the model to:
1. Resolve jurisdiction, exact part, edition, amendments and applicable National Annex/NDPs.
2. Retrieve the lawful authoritative source.
3. Extract scope, applicability, variables, equations, limits, detailing and cross-references with exact references.
4. Build edition-specific worked examples.
5. Compare results with a versioned deterministic calculation engine and independent oracle.
6. retain wrong-edition, wrong-NA, missing-input and superseded-amendment failure cases.

No exact clause numbers, partial factors or copyrighted standards text are fabricated or embedded. Source acquisition and edition verification remain prerequisites.

### Structural mechanics and design reasoning

The numeric examples cover ideal support restraints, simply-supported beams under UDL and point load, cantilevers, tributary area-to-line load conversion, unfactored column action accumulation, slab-boundary-condition uncertainty, stair risers and gable roof geometry.

These exercises teach transparent mechanics and input sufficiency. They do not replace code-based member resistance, deflection, cracking, punching, stability, reinforcement detailing, fire or durability checks.

### Materials and quantities

Worked examples cover block module dimensions and openings, rejection of incomplete block dimensions, an explicitly illustrative 1:2:4 constituent estimate, non-overlapping slab/beam volume, bar mass, beam formwork area, roof slope area, plaster area and gutter length.

Every quantity is tied to declared geometry and assumptions. The nominal mix exercise is not an approved mix design; block count examples do not assume unspecified corner bond, cuts or manufacturer properties.

### Construction planning and 4D

Cases cover workfront-limited productivity, critical path calculation, working calendars, workforce edits, concrete release hold points, model-to-activity mapping, operation-level concrete states and shared plant constraints.

A workforce edit updates affected resource and schedule outputs. It must not silently change structural calculations or geometric BOQ quantities. More crews do not automatically create more workface capacity.

### Existing structure and lifespan assessment

The cases teach ASTER to distinguish a drawing-evidence review from an as-built assessment and to distinguish design working life from actual/remaining service life. Drawings and age alone cannot produce a defensible remaining-years estimate.

## Case record contract

Each case contains:
- Unique ID, learning school, topic, proficiency and scenario.
- Declared inputs, units and evidence status.
- A task and at least three worked reasoning steps.
- Structured expected answer.
- At least three independent checks.
- At least two negative variants with expected system behaviour.
- Limitations and source/provenance metadata.
- A mandatory synthetic-data label and qualified-review requirement.

## Data status and next gates

All 51 cases are **synthetic educational examples pending qualified review**. They are not labelled as measured field data and are not yet fine-tuning-ready records.

Before promotion to a training dataset:
- Verify every numeric oracle independently, preferably through a second implementation or engineer-reviewed benchmark.
- Attach licensed source IDs, exact code editions, clause references and applicable National Annex/NDP data to code cases.
- Attach annotated drawing packages and page/entity evidence to document cases.
- Add detailed EC2/EC3/EC6/EC5 design cases only when the relevant provisions and deterministic solvers are available.
- Add adversarial, missing-data, wrong-unit, conflicting-revision and out-of-scope cases.
- Have qualified reviewers sign off high-consequence reference answers.
- Partition whole projects and revision lineages to prevent train/test leakage.
- Keep model fine-tuning readiness false until all required source, tool-execution and review gates pass.

**Important:** a successful bank audit means the examples are sufficiently structured for review. It does not certify code coverage, model competence, structural safety or construction fitness.


## Clause-grounded code and member-design matrix

The separate `data/curriculum/aster_code_topic_assessment_matrix.json` defines **31 concrete engineering assessment topics** for the next source-backed dataset tranche. It breaks broad code-family coverage into actual checks such as slab flexure and SLS, beam flexure/shear/deflection, column axial-plus-moment and stability, punching shear, anchorage/laps, cover/durability/fire, stair slabs, steel buckling/connections, masonry walls/lintels and timber roof members. It also defines load-path, structural BIM reconciliation, structural drawing generation and independent QA cases.

Each topic states a training scenario, required inputs, expected outputs and negative cases. The record contract requires exact lawfully accessible code clause/edition/NA references, a validated deterministic solver and version, an independent oracle, held-out project evidence and qualified reviewer sign-off. Source clauses, solvers and worked examples are not falsely marked as already acquired or implemented. The matrix is a specification for the next verified-data tranche, not proof of code-design capability.
