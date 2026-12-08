# ASTER linear 3D space-frame analysis — first engineering increment

**Solver:** src/aster_core/space_frame_analysis.py  
**CLI:** aster-space-frame  
**Illustrative benchmark:** examples/space_frame_cantilever_benchmark_illustrative.json

## 1. Why this solver is the next layer

The building-level analysis in the preceding increment can calculate gravity load take-down to each identified column, but it still required Mx, My, Vx and Vy as input records from a separate frame-analysis model.

This increment adds a deterministic **linear first-order 3D beam/column space-frame solver**. It assembles the stiffness of individual members, solves each explicit load combination and returns joint displacements, support reactions and local member-end actions. Its outputs are intended to become the traceable source of the member actions used by the building-level column and beam design engines.

This is an analysis engine, not an LLM prediction. The language model may explain the inputs, assumptions, structural behaviour and result; the numerical solver performs the matrix calculation.

## 2. Element and coordinate model

Each node has six degrees of freedom:
- translations ux, uy, uz, in mm;
- rotations rx, ry, rz, in radians.

Each member is a 3D Euler–Bernoulli frame element with:
- axial area A;
- second moments of area Iy, Iz;
- torsion constant J;
- elastic modulus E;
- shear modulus G;
- explicit i-node and j-node;
- a local axis orientation determined from the member direction and a deterministic reference vector.

The member stiffness includes axial, torsional and bending stiffness about both local principal axes. It is transformed from local to global coordinates and assembled into the global structural stiffness matrix.

The current implementation uses a dense stiffness matrix and partial-pivot Gaussian elimination. It is deliberately limited to at most 600 free degrees of freedom in this first version. Larger models need a sparse solver and performance tests.

## 3. Loads and combinations

The solver accepts:
- nodal forces and moments;
- uniformly distributed member loads defined in global X/Y/Z directions;
- optional member self-weight from section area and explicitly supplied unit weight;
- load cases classified as permanent, variable, wind, seismic, temperature or other;
- explicit load-combination factors for every load case.

All source references and model verification states are retained. A reviewed structural model requires reviewer role and registration identity on nodes, members, loads and load combinations. Illustrative fixtures must be explicitly labelled 'illustrative_fixture_not_for_design'.

The selected global vertical axis is +Z. Member self-weight is therefore applied in global -Z. Project geometry, section axes, loads and support conditions must follow that convention or be transformed before they are supplied.

Load combinations are solved independently. ASTER does not combine a maximum Mx from one combination with a maximum My from another; it retains each combination's simultaneous action result for downstream design.

## 4. Outputs

For every combination the solver reports:
- six nodal translations/rotations;
- support force and moment reactions;
- each member's local axes in global coordinates;
- local i-end and j-end axial force, two shears, torsion and two bending moments;
- model and element identities for traceability.

The local end actions are deliberately reported in the member's local axes. The downstream design engine must map those actions to the code/design axes using verified section orientation and sign conventions. It must not guess which local moment corresponds to a column's major/minor axis or to the building X/Y axis.

## 4.1 Mapping frame results to column design axes

The adapter `src/aster_core/frame_action_mapping.py` converts the i- and j-end member actions into column-segment action records. The user/project model must provide:
- the frame element ID and matching building column segment ID;
- the global direction of the column's design X and Y axes;
- an explicit axial compression sign (+1 or -1);
- explicit end-moment sign conventions about each design axis;
- source reference and review status for the axis/sign mapping.

The adapter checks that the supplied design axes are orthogonal and perpendicular to the member's longitudinal axis. It does not infer those axes from the column mark or section dimensions.

For the current braced-slender column route, the adapter retains the signed smaller absolute end moment as M1 and the larger absolute end moment as positive M2, separately about both design axes. It also returns the maximum compression action and shear envelopes. The building-level column orchestrator now accepts a mapped frame axial compression action directly and does not multiply it by load factors again. Its independently calculated gravity load take-down remains in the report for reconciliation.

Run the mapping command:

```bash
aster-map-frame-actions --frame-result /path/to/space-frame-result.json --bindings /path/to/column-axis-bindings.json --output /path/to/frame-actions.json
```

The generated `frame_actions` array can be inserted into the reviewed building structural model consumed by `aster-building-analysis`. For a real reviewed model, the axis/sign binding itself requires a verified review record. The illustrative fixture status must not be used for a live project. A mapped action does not automatically prove the frame model, load combinations or support conditions are correct.


## 5. Hand-checkable mechanics benchmarks

The cantilever fixture is 3,000 mm long, with a 10 kN tip load, E = 200,000 MPa and the appropriate second moment of area of 8.0×10⁶ mm⁴. The theoretical deflection is:

delta = P L³ / (3 E I)
      = 10,000 × 3,000³ / (3 × 200,000 × 8,000,000)
      = 5.625 mm

The fixed support reaction is 10 kN and its fixed-end moment magnitude is 30 kN·m. The benchmark tests the solver output against these values and checks that a 1.6 variable-load factor scales the response by 1.6 when that is the only applied load.

A separate vertical-column benchmark checks axial shortening:

delta = N L / (E A)
      = 100,000 × 3,000 / (200,000 × 1,000)
      = 1.5 mm

It also checks the 100 kN vertical support reaction. These are elementary mechanics regression fixtures, not real project design examples or code compliance checks.

## 6. Running the example

```bash
python -m pip install -e ".[dev]"
aster-space-frame --input examples/space_frame_cantilever_benchmark_illustrative.json --output /tmp/aster-space-frame-result.json
```

The example is explicitly illustrative and not for design. It contains no approved material certificates, design basis or real-project support/load records.

## 7. Current limitations

This solver must not be described as a complete global building solver yet. It currently supports:
- beam and column line elements;
- first-order linear elastic response;
- Euler–Bernoulli member kinematics;
- rigid member ends only;
- explicit nodes, restraints, section/material properties, loads and combinations;
- nodal actions, uniform global member loads and member self-weight.

Not implemented:
1. Plate/shell slab elements, wall/core/brace/foundation elements or soil-structure interaction.
2. Slab panel analysis, load distribution to beams, beam reaction derivation or automatic floor diaphragm constraints.
3. Member end releases, semi-rigid joints, springs, rigid offsets or connection flexibility.
4. Geometric nonlinearity, P-Delta, p-delta, initial imperfections, sway stability or second-order design actions.
5. Shear deformation (Timoshenko beam), warping torsion, local buckling, material nonlinearity, cracking or stiffness reduction.
6. Automated recognition of members, nodes, grids and supports from architectural/structural PDFs or raw DXF.
7. Automated native IFC/BIM or structural drawing generation.
8. Structural code member design. This solver outputs analysis actions; separate code-specific column, beam and slab design modules must perform the resistance/detailing checks.

A singular stiffness matrix is rejected as an unstable or under-restrained model. Passing the matrix solve is not proof that the physical structure, load path, boundary conditions, diaphragm assumptions, stability system or member releases were modelled correctly.

## 8. Next integration steps

1. Independently verify the frame element matrices, local/global transformations, signs, load vector and support reactions against at least two independent trusted solvers and additional frame benchmarks.
2. Add release/spring/offset support behaviour and test the local axes for arbitrary 3D member orientations.
3. Map frame member end actions into the reviewed building model, retaining combination IDs and section-axis transformations; then feed each column segment's N, Mx, My, Vx and Vy to the appropriate code-specific member design engine.
4. Add beam design with flexure, shear, torsion, serviceability and reinforcement detailing for one selected concrete design standard at a time.
5. Add slab plate/shell analysis and its load transfer to beams/columns; do not treat tributary shares as a substitute for slab analysis in the final system.
6. Implement other design-code routes independently with exact editions, clause provenance, licensed reference access, separate equations/parameters, independent numerical oracles and qualified engineering review.

Every result remains preliminary, requires professional review and is never marked for issue-for-construction by this solver.
