# ASTER drawing intelligence: architectural and structural packages

## Curriculum expansion

The drawing course now has 22 ordered lessons. Ten added competencies cover architectural plan geometry; dimensions, scale and units; openings, circulation and roofs; plan/elevation/section coordination; revisions and ambiguity; structural general-arrangement interpretation; schedules and details; reinforcement drawings; architecture-to-structure reasoning; and structural-to-architectural reconstruction.

The master curriculum now contains 197 topics, each with a 10,000-record allocation: 1,970,000 planned records overall. This is a target, not a claim that all examples have been generated or accepted.

## Drawing example pipeline

`aster-generate-drawing-intelligence` generates controlled synthetic drawing packages. Each record contains vector SVG sheets, typed geometric entities, discipline/view/revision metadata, a structured interpretation target, worked explanation, negative variants, and a source manifest with hashes.

The first drawing wave targets 100,000 records: 10,000 per added topic. It is split 80/10/10 by synthetic project family and distributes eight case families per topic.

Run locally:

```bash
pip install -e ".[dev]"
aster-generate-drawing-intelligence \
  --output artifacts/aster-drawing-intelligence-100000.jsonl \
  --per-topic 10000 \
  --seed 20261204 \
  --audit-output artifacts/aster-drawing-intelligence-100000.audit.json
```

These are ASTER-generated teaching geometries, not authentic issued project drawings. The audit verifies record counts, vector-SVG validity, project-family split consistency, coverage and selected geometry/role invariants. It does not replace independent drawing-domain annotation review or real project drawing benchmarks.

## Non-negotiable structural interpretation rules

- An architectural column symbol does not prove that it is a structural column or part of the primary gravity frame.
- A facade feature outside the primary building gravity frame is not a zero-load object: it still has self-weight and may carry cladding/facade actions requiring a separate support path.
- A structural-role classification requires the corresponding structural GA, schedule, section/detail and connection/load-path evidence. If these disagree or are absent, the role remains unknown.
- Interior columns may be proposed as part of a gravity system only as a candidate scheme. Spans, loading, analysis, stability, drift, foundations, connections and exact project code checks must be completed before selection.
- A structural drawing can support a partial structural-to-architectural overlay; it cannot uniquely reveal room uses, doors, windows, finishes or facade composition.
- Code-dependent capacity, durability and detailing conclusions remain blocked until the exact adopted code edition, amendments, National Annex/NDP and licensed clause sources are verified. Drawing interpretation alone cannot determine structural capacity or actual service life.

## Current limitations

The synthetic generator is not an automatic PDF/CAD vision model. It creates vector teaching examples with known annotations. Real scanned/vector drawing packages, CAD/BIM exports and multi-discipline project sets must form a separate held-out benchmark with human-confirmed page/region labels. The current PDF intake indexes/renders pages and extracts vector paths; it does not yet perform robust arbitrary drawing recognition. Do not claim complete drawing-understanding capability from the synthetic wave.
