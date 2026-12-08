# Building-level structural analysis — first connected increment

**Module:** `src/aster_core/building_analysis.py`  
**CLI:** `aster-building-analysis`  
**Example:** `examples/building_analysis_six_columns_two_storeys_illustrative.json`  
**Schema:** `aster_building_structural_analysis_v1`

## 1. Why this layer exists

A structural-design system cannot design a column in isolation and then copy the same reinforcement to every column on a floor. Each physical column has a mark, grid position, section, storey segment, supported floor/roof/member loads, restraints and a governing set of design actions.

This module introduces a building-level data contract and calculation orchestration layer. It identifies each column stack and each storey-specific segment in a reviewed structural model, accumulates the vertical loads delivered to that stack, adds column self-weight, applies explicitly supplied project load combinations, and invokes the existing column solver for each segment and combination.

The output keeps the column mark, storey, geometry, source drawing reference, analysis combination and solver result together. This is the necessary bridge from an individual member calculator to a building-level design workflow.

## 2. What the current increment actually calculates

### 2.1 Column inventory and storey segments

The input identifies:
- a unique column stack ID (for example C1);
- a physical column mark;
- a storey index and segment elevations;
- grid coordinates;
- section width and depth for that storey;
- concrete unit weight for self-weight;
- source sheet and source drawing entity references;
- code-specific member design parameters.

A two-storey column stack can have separate segments such as C1-GF and C1-FF. They may have different sections and can produce different design results. The module requires the stack to be vertically continuous and rejects a horizontal shift; transfer/offset columns need another analysis route.

### 2.2 Floor-panel load totals

For each reviewed floor panel, ASTER calculates polygon area from its millimetre coordinates and converts it to square metres. It then calculates the characteristic permanent and variable totals:

```
Gk,panel = panel area × permanent load intensity
Qk,panel = panel area × variable load intensity
```

The load intensities are supplied inputs. They must include the project-defined components allocated to that panel (for example slab self-weight, finishes, ceiling/services and imposed action as appropriate). ASTER does not infer a concrete slab thickness, density, imposed-use category or floor finish from a drawing in this increment.

### 2.3 Panel and line-load transfer to columns

Every panel and line load carries explicit support-reaction shares for the identified column stacks. Permanent and variable shares are validated independently and each must sum to 1.0.

The shares are **not guessed by ASTER**. They must come from a reviewed reaction/tributary model and retain their source reference. A panel load that is partly carried by a structural wall/core or another support system cannot be forced into a column-only share set; that requires the support model to be extended to include those elements.

Beam/wall line-load inputs calculate a total from line length and supplied permanent/variable line-load intensities, then allocate that total using explicit reaction shares. The module does not calculate beam reactions or slab-to-beam transfer.

### 2.4 Cumulative column self-weight

For a segment at storey index i, the module adds the calculated concrete self-weight of that segment and all higher segments in the same continuous stack:

```
Gk,column = Σ(section width × section depth × segment height × concrete unit weight)
```

Dimensions are converted from millimetres to metres. Steel weight is not separately added in this first increment. A transfer or offset between storeys is rejected rather than treated as a continuous prismatic column stack.

### 2.5 Project-supplied load combinations

The building module independently calculates a gravity load-take-down estimate:

```
NEd,takedown = γG × (Gk from supported elements + column self-weight)
             + γQ × Qk from supported elements
```

When a mapped frame action supplies `axial_compression_kN`, the column member design uses that already-combined frame action directly; it does **not** apply the combination factors a second time. The separately calculated gravity take-down remains in the output as a reconciliation value, including the difference between the frame action and the simplified load take-down. If no frame axial action is supplied, the module uses the explicit panel/line-load take-down result.

The factors are inputs with a source reference. No load-combination factor is hard-coded as a universal Nigerian, BS, Eurocode or ACI rule. The combination's code family and edition must match the project's selected design basis. An illustrative fixture is separately labelled not-for-design.

### 2.6 Moments and shears

For every column segment and load combination, the building model consumes a frame-action record with:
- axial compression action where available from the frame member;
- Mx and My mapped onto the column's design axes;
- Vx and Vy mapped onto the column's design axes;
- signed M1/M2 end-moment pairs for the supported braced-slender column route;
- analysis model ID, source reference and reviewer identity/status.

The 3D space-frame solver now produces local member-end actions. The adapter `src/aster_core/frame_action_mapping.py` maps both column ends into explicit global column design axes and preserves signed M1/M2. It requires an explicit compression sign and explicit end-moment sign conventions; it never guesses them. Run `aster-map-frame-actions` and use its `frame_actions` array in the building model.

Even a zero moment must be an explicit record. An absent moment is not treated as zero. The frame model's local axes and the column's design axes must be reviewed and documented before use.

## 3. Correct column action terminology

The implementation uses the conventional classification:
- **Axial action:** no applied frame moment is recorded about either principal axis (the selected design code may still require minimum eccentricity).
- **Uniaxial bending:** moment acts about one principal axis.
- **Biaxial bending:** moments act about both principal axes.

An axial load plus one moment is uniaxial bending. An axial load plus moments about both principal axes is biaxial bending. The two axes cannot be checked as unrelated independent uniaxial problems and declared safe.

The current column engine supports its bounded axial and uniaxial routes. It deliberately returns an unsupported status for biaxial interaction. The building-level module preserves that classification and does not turn the unsupported case into a passing result.

## 4. Per-column and per-storey calculation

The module loops over every column segment and every explicit load combination. It creates a `ColumnDesignRequest` using that segment's dimensions/design inputs and the corresponding frame action record. When signed end moments are supplied, they are passed through to the braced-slender column moment-envelope calculation.

The solver is called only when the selected project concrete-design route is exactly **BS 8110-1:1997**, the only connected member-design implementation in this increment. If the project selects EN 1992, ACI 318, IS 456 or another route, the module refuses to run the BS 8110 solver under that other code label.

The same column stack may therefore produce different results by storey. Different columns on the same floor may also produce different results because their load shares, line loads, section dimensions or analysis actions differ. The output retains all combinations; it only reports a governing supported result when every combination for that segment has a supported result. It does not select a governing result while silently ignoring an unsupported combination.

Column shear actions are retained in the report, but the connected column solver does not yet design column shear. The output labels this explicitly.

## 5. Six-column, two-storey illustrative fixture

The committed example contains:
- 6 column stacks (C1–C6);
- 12 column segments (ground and first-floor segments);
- 4 floor load panels;
- 1 explicitly labelled illustrative load combination;
- 12 explicit per-segment frame-action records;
- a beam-line load shared by its two reviewed column supports.

The fixture demonstrates that the central columns receive different load contributions from the edge columns, that column self-weight accumulates for lower-storey segments, and that a single column stack can select different reinforcement at different storeys in the illustrative input. It also contains one uniaxial and one biaxial action case to test classification and safe abstention.

**This is a software test fixture, not a real building, a code-approved load model, a verified frame analysis or a construction design.** The example's factors, material inputs, load intensities and action records are illustrative. The values must not be reused for a real project.

## 6. Running it

Install ASTER and the development tests:

```bash
python -m pip install -e ".[dev]"
```

Run the example:

```bash
aster-building-analysis \
  --input examples/building_analysis_six_columns_two_storeys_illustrative.json \
  --output /tmp/aster-building-analysis.json
```

The JSON report contains column segment count, unique stack count, floor-panel count, per-segment loads, actions by combination, individual design results, parametric BIM element records and explicit limitations.

## 7. Current boundaries and next engineering work

This increment is connected building-level gravity load take-down and column orchestration. It is not yet the complete system the product is intended to become.

Not implemented:
1. Automatic semantic recognition of columns/grids/sections from raw architectural PDF/DXF sheets. The PDF reader is still a page indexer; the DXF reader still handles only a limited entity subset. A human-reviewed normalized structural model is required.
2. Automatic slab-panel structural analysis, one-way/two-way action, design moments, shear, reinforcement, deflection and reactions.
3. Beam analysis/design, including load transfer, flexure, shear, torsion, deflection, reinforcement and detailing.
4. Global 2D/3D frame stiffness analysis to derive column/beam end actions and moments from geometry, supports, stiffness and loads.
5. Biaxial column interaction, column shear, sway/P-Delta, seismic confinement, beam-column joint checks, anchorage/laps and automated fabrication-ready column details.
6. Independent IFC generation and coordinated drawing sheets.
7. A service-life model. Building life cannot be derived from the drawing or member sizes alone; it needs exposure, material conformity, workmanship, cover, curing, defects, maintenance and condition evidence.

### Required next implementation sequence

1. Build a versioned global frame-analysis engine that derives member end actions for defined 2D/3D structural models, with stability and second-order scope gates.
2. Connect the frame solver to the building model so Mx/My/Vx/Vy are calculated rather than entered.
3. Complete column design: biaxial interaction, shear, confinement, laps/anchorage, starter bars and joint checks under the selected code route.
4. Implement beam analysis and design, then slab analysis/design, so load paths and reactions are generated inside ASTER instead of supplied as reviewed shares.
5. Connect drawing recognition and element IDs to the normalized structural model; only then generate native BIM/IFC and coordinated structural drawings.
6. Add further independently implemented code routes one at a time, with separate equation profiles, material compatibility checks, published reference examples, independent numerical oracles and qualified review.

The learning model must explain the reasoning, but the deterministic engineering engines produce the numerical results. A language model cannot be its own calculation oracle.
