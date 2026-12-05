# ASTER first superstructure learning wave

## Verified curriculum counts

The current machine-readable ASTER master curriculum contains 187 topic records across 16 domains. The student path now contains 16 ordered courses and 198 lessons. The earlier 15-course/193-lesson snapshot was superseded by the new five-lesson superstructure course.

The curriculum's previous 500,000 target is retained as a minimum floor. The user's current allocation of 10,000 examples for each of 187 topics implies 1,870,000 planned example records overall. This is a target, not a generated or validated corpus.

## First course: superstructure commencement and RC columns

The new course is `C14_superstructure_start` and sits after the existing column-design course. It contains five ordered learning units:

1. `SUP-01-superstructure-handover-and-masonry-column-interface` — confirm substructure release, grid/levels, column starter bars, wall layout, openings, lintels, wall restraints and the approved construction method. Distinguish RC frame with infill, confined masonry, load-bearing masonry and unknown structural systems. There is no universal blockwork-first or frame-first sequence.
2. `SUP-02-rc-column-types-geometry-and-load-path` — column shape, location, section orientation, section properties, storey segments, restraint and load path.
3. `SUP-03-column-actions-and-floor-by-floor-load-take-down` — tributary areas where valid, beam reactions, wall/permanent actions, variable actions, self-weight, discontinuities, offsets and biaxial actions. Keep Gk and Qk separate.
4. `SUP-04-column-short-slender-stability-and-resistance` — braced/sway system, effective length, both-axis slenderness, eccentricity, axial-flexural interaction, imperfections and second-order analysis. Legacy BS 8110 equations are historical training only.
5. `SUP-05-column-longitudinal-bars-links-and-cage-detailing` — bar product/grade evidence, longitudinal reinforcement, links/ties, clear spacing, cover, laps, anchorage, joint congestion, bar schedules and cage constructability.

Each lesson has a competency, prerequisites, teaching content, outcomes, failure modes, assessment gate and a code-source gate. Safety-critical design claims remain blocked pending qualified review and the exact licensed project standards.

## Standards policy for the first wave

- Legacy BS 8110-1:1997 is a separate historical training track. ICE notes that the Eurocodes became the UK's national standards and conflicting British structural standards, including BS 8110, were withdrawn in 2010.
- For UK work, the first-generation BS EN 1992-1-1:2004+A1:2014 and its UK National Annex remain applicable until the transition date of 30 March 2028 unless a project/authority specifies otherwise. The second-generation BS EN 1992-1-1:2023 is published; its UK National Annex was published 31 March 2026. Do not mix generations casually.
- For Nigerian projects, ASTER must verify the actual authority/client-adopted design basis. A UK National Annex must not be assumed to apply just because a document is a BS EN.
- Masonry (BS EN 1996), action/basis standards (BS EN 1990/1991), concrete specification (BS EN 206 series), mixing water (BS EN 1008), reinforcing steel (BS 4449/BS EN 10080) and bar scheduling (BS 8666) are separate supporting standards. The exact edition and status must be checked per project.
- The source register is `data/curriculum/aster_superstructure_bs_code_source_register_v1.json`. It records public source links and transition notes, not licensed standards text.

## Example target and generation

The expansion allocation now sets 10,000 records per master topic. The initial five lesson-linked topics are:

- `masonry-work-sequence-quality-control`
- `rc-column-axial-biaxial`
- `gravity-load-path`
- `rc-column-slenderness`
- `rc-column-longitudinal-bars`

Initial wave target: 50,000 records. Overall target: 1,870,000 records (187 × 10,000). Previous audited banks still contain 59 existing cases; that count is not increased by changing quotas.

Generate the first wave locally:

```bash
pip install -e ".[dev]"
aster-generate-superstructure-examples \
  --output artifacts/aster-superstructure-first-wave-50000.jsonl \
  --per-topic 10000 \
  --seed 20261204 \
  --audit-output artifacts/aster-superstructure-first-wave-50000.audit.json
```

GitHub Actions also generates and uploads the first-wave JSONL plus audit report as an artifact after relevant commits. The artifact is synthetic educational material, pending an independent numerical/oracle audit and qualified engineer review.

## What the example generator does and does not claim

It creates five distinct record families with varied case scenarios:
- approved-method dependency and hold-point evaluation for the masonry/column interface;
- section geometry and both-axis geometric slenderness;
- floor-by-floor Gk/Qk load take-down with explicit components;
- short/slender and second-order decision cases with code parameters intentionally blocked;
- bar count, reinforcement area, gross ratio and geometric spacing, while code detailing acceptance remains blocked.

The generator has independent arithmetic or dependency-graph oracles, negative variants, project-family grouping, train/validation/test assignment by whole synthetic project family, and duplicate-input detection.

It does **not** reproduce standards text, invent code factors/limits, certify column capacity, or approve reinforcement detailing. Passing its audit proves dataset schema/coverage and deterministic oracle consistency only. Fine-tuning readiness remains false until all required review gates are satisfied.

## Current training status

- 187 topic records: authored.
- 16 curriculum domains: authored.
- 16 courses / 198 lessons: authored, pending qualified review.
- 1,870,000 per-topic allocation: specified.
- First-wave 50,000 generator: implemented; GitHub Actions must finish and upload the artifact.
- 59 prior answer-bearing cases: existing banks.
- 50,000 new first-wave records: not to be counted until the generation artifact and audit report exist.
- Accepted fine-tuning corpus: not available yet.
- Student model fine-tuning: not started.
