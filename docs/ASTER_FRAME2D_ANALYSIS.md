# ASTER Frame2D: Linear-Elastic Plane-Frame Analysis

## Implemented numerical scope

`src/aster_core/frame2d.py` implements a deterministic, dense-stiffness direct-analysis solver for 2D Euler-Bernoulli plane-frame members. The current scope is:

- Three DOFs per node: global horizontal translation, global vertical translation and in-plane rotation.
- Explicit nodal restraints for ux, uy and rz.
- Two-node frame members with explicit E, A and I.
- Member-local constant axial and transverse distributed loads.
- Global nodal forces and moments.
- Named load cases and user-supplied linear combinations.
- Local/global transformation, assembled global stiffness, displacement solution, support reactions and local member end actions.
- Global force and moment equilibrium residual checks.
- Input checksum, solver version, unit register and per-member stiffness/equivalent-load calculation trace.

## Units

| Quantity | Required unit |
|---|---|
| Coordinates and member length | mm |
| Force | N |
| Moment | N·mm |
| Elastic modulus E | N/mm² (MPa) |
| Area A | mm² |
| Second moment of area I | mm⁴ |
| Uniform member load | N/mm |

ASTER rejects unit metadata that does not match this convention. It does not silently convert a mixed unit model.

## Equations exposed by the solver

For member length L, elastic modulus E, cross-sectional area A and second moment of area I, the local axial stiffness uses:

\[k_a=\frac{EA}{L}\]

The Euler-Bernoulli bending stiffness terms use:

\[\frac{12EI}{L^3},\quad \frac{6EI}{L^2},\quad \frac{4EI}{L},\quad \frac{2EI}{L}\]

The local member stiffness is transformed to global axes and assembled into the structural system. Constant member-local uniform loads are transformed into consistent nodal load vectors. The solver then solves the free DOFs and recovers restrained reactions and local member end forces.

## Verified analytical fixtures

The test suite compares the numerical solution with closed-form values for:

1. A cantilever beam under a constant transverse load: support shear/reaction, fixed-end moment, free-end deflection and rotation.
2. A simply supported beam under a constant transverse load, split into two frame elements: support reactions and midspan deflection.
3. An axially loaded bar represented by a frame member: axial displacement and support reaction.
4. Linear superposition of named load cases and user-supplied factors.
5. Singular/mechanism detection and wrong-unit rejection.

These are solver verification fixtures, not qualified construction design examples or training corpus records.

## Run

```bash
python -m pip install -e ".[dev]"
aster-analyse-frame2d --input examples/frame2d_cantilever.json --output build/frame2d-results.json
```

The output contains `load_cases`, `load_combinations`, `displacements`, `support_reactions`, `member_end_actions`, `global_equilibrium`, per-member `calculation_trace`, `input_sha256` and `solver_id`.

## Explicit limitations

- 2D plane-frame only; no out-of-plane response or torsion.
- Small-displacement, linear-elastic analysis only; no P-Delta, nonlinear materials, cracking, creep, shrinkage, staged construction or dynamics.
- Euler-Bernoulli members; no shear-deformation/Timoshenko effect.
- Only constant member-local axial/transverse distributed loads and nodal actions are implemented.
- No member releases/hinges, offsets, springs, diaphragm or shell/plate elements.
- No buckling/stability, section resistance, EC2/EC3/BS member checks, reinforcement design, detailing, serviceability limit-state verification or foundation design.
- Load combinations are explicit user inputs; this module does not generate or validate code combinations.
- Dense solver free-DOF limit is enforced; this is not a large-scale finite-element package.
- Independent external-solver comparison and qualified engineering review are still required before engineering release.

A successful `analysis_complete` status only means the stated linear-elastic model solved and passed its global equilibrium residual check. It does not mean the structure complies with a code or is safe for construction.
