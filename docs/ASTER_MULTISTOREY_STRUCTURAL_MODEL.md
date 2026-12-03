# Multi-storey structural topology and preliminary gravity ledger

## Purpose

ASTER must not be bounded to two-storey houses. The multi-storey generator builds an explicit structural inventory from a reviewed architectural project and a separately reviewed structural specification. The default configured ceiling is 80 storeys; a project can set a lower ceiling, and the CLI permits an explicit configured ceiling up to 120. A generated topology does not mean that a high-rise has been analysed or designed.

## Command

Install the package and optional PDF-report dependency:

    python -m pip install -e ".[reports]"

Generate the structural inventory, floor-by-floor gravity ledger and calculation-book PDF:

    aster-build-multistorey-structure \
      --project examples/multi_storey_40_storey_structural_demo_project.json \
      --spec examples/multi_storey_40_storey_structural_demo_spec.json \
      --output build/tower-structure.json \
      --pdf build/tower-preliminary-calculations.pdf

Use --max-storeys 40 to enforce a 40-storey project limit. The default is 80; the configured maximum accepted by the current generator is 120. The generated-member limit is also explicit and prevents an enormous grid from exhausting local memory.

## Inputs and generated elements

The architectural project provides confirmed storeys, each storey's bottom elevation and height, and strictly increasing X/Y structural grid axes. The structural specification provides, for every storey:

- a default column section plus optional grid-point overrides; supported preliminary section shapes are square, rectangular and circular;
- beam sections when the floor system is beam-and-slab;
- slab thickness, concrete density, explicit permanent allowances and imposed floor action;
- explicit source references and a property status of verified, assumed or illustrative.

For each grid point on each storey, ASTER creates a column segment with a stable member ID. For beam-and-slab, it creates beam spans in both grid directions. It creates a slab panel for each grid bay unless that panel is explicitly excluded with a reason. Column section changes by storey and local column override are retained in the model.

The 40-storey example is a software fixture, not an engineered tower. Its section sizes and actions are illustrative and must never be copied into a real project.

## Transparent characteristic gravity ledger

The first vertical load ledger separates permanent action Gk and imposed action Qk. It calculates slab self-weight from entered thickness and concrete density, adds the explicit permanent floor allowances, computes panel totals, and records column and beam self-weight. For this preliminary method, each slab panel's total action is apportioned equally to its four corner grid columns. Each beam's self-weight is transferred half to each end column. Cumulative column Gk and Qk are accumulated from the roof down and reported at the bottom of every column segment.

A global equilibrium audit compares the sum of the base-column Gk/Qk with all generated slab actions, member self-weights and explicit column actions. The calculation book records the equations, source references, storey totals, column-by-column cumulative actions and ledger residuals. The optional PDF is a printable copy of this preliminary ledger.

## Engineering boundaries — important

This release does **not** perform coupled 3D finite-element analysis. The four-corner slab allocation and half-span beam self-weight reaction are bookkeeping assumptions, not a slab or frame solution. It does not calculate slab reinforcement, beam reinforcement, column longitudinal bars, links/stirrups, anchorage, laps, confinement, punching shear, shear resistance, deflection, crack widths, torsion, axial-flexural interaction, P-Delta, buckling, diaphragm action, wind, seismic action, robustness or foundation design. It does not generate BS, Eurocode, ACI, AISC or other code load combinations or member resistance checks.

The next engine stage must replace this preliminary load ledger with a coupled 3D frame/shell solver, support vertical and lateral systems, and pass benchmarked solver outputs into edition- and National-Annex-specific design modules. The local model may orchestrate these tools and explain their results; it must not invent loads, code clauses or reinforcement.

The PDF is explicitly labelled preliminary. Its balanced ledger confirms internal quantity allocation only. It is not evidence that the building is safe or code-compliant.
