# ASTER reinforced-concrete column analysis and design — first implementation

**Implementation branch:** `work/rc-column-analysis-engine-20261207`  
**Course:** `data/curriculum/aster_rc_column_analysis_course_v1.json`  
**Code profile:** `data/standards/aster_rc_column_bs8110_profile_v1.json`  
**Solver:** `src/aster_core/column_design.py`  
**CLI:** `aster-column-design`

## 1. The engineering chain

ASTER must derive reinforcement from each column's actions, section, support conditions, materials and selected design standard. It must not copy a typical column detail.

The full target workflow is:

1. Identify the column mark, grid, storey, orientation and supported members from coordinated architectural/structural drawings.
2. Trace slab, beam, wall, roof and upper-storey loads to the column.
3. Run global frame analysis and obtain NEd, Mx, My, Vx and Vy envelopes for the governing combinations.
4. Establish bracing, end restraints, effective height and slenderness in both axes.
5. Select the correct axial, uniaxial, biaxial or slender-column design route.
6. Check section resistance and derive the required longitudinal reinforcement.
7. Select discrete bar diameters/counts and verify minimum/maximum steel, cover and clear spacing.
8. Design links/ties and restraint layout; separately check shear, seismic confinement and joint actions.
9. Check anchorage, laps/couplers, starter bars and continuity between storeys/foundation.
10. Generate column layout/elevation/sections/schedule and reconcile them with the calculations.
11. Independently verify and obtain professional review.

The first engine implements only a bounded portion of this workflow. It receives analysis actions from an upstream source; it does not yet perform building-wide load take-down or frame analysis from architectural drawings.

## 2. Selected initial code route

The first numerical implementation is an explicitly selected **BS 8110-1:1997** legacy profile. This is not a default for all Nigerian projects. It must only be selected when the actual approving authority, project contract/design basis and responsible engineer accept this code and edition.

The initial calculation profile identifies these clause families:
- 3.8.1.3 — short/slender classification;
- 3.8.1.5–3.8.1.6 — bracing and effective height;
- 3.8.2.4 — minimum eccentricity;
- 3.8.3.1–3.8.3.2 — slender-column deflection-induced moments and braced-column end-moment envelope;
- 3.8.4.3–3.8.4.4 — short-column axial equations 38 and 39;
- 3.8.4.1 and 3.4.4.1 — section resistance assumptions;
- 3.12.5–3.12.7 — reinforcement limits and compression-bar containment.

### Reinforcement product standard is a separate choice

BS 8110 is a reinforced-concrete member design route. It is not the material certificate for the steel product delivered to site.

The SON catalogue lists **NIS 117:2024 — Specification for Steel Bars for the Reinforcement of Concrete (Grade 420)**. ASTER must record the actual bar product, grade, manufacturer certificate and test evidence. The solver accepts an explicit fy value; it never guesses the yield strength from a bar label or diameter.

The regression example below uses fy=460 MPa to match the published BS 8110 worked example used as a secondary arithmetic reference. It is **not** represented as a NIS 117 Grade 420 worked example. A Grade 420 product combined with this legacy BS 8110 profile requires documented approval of the material/code pairing.

Structural steel design routes such as BS 5950, BS 449, EN 1993 and AISC 360 govern steel members and connections. They do not replace concrete column design or the reinforcing-bar product specification.

## 3. First numerical example: C1, 225 × 225 mm

**Scenario:** a short, braced rectangular column with an ultimate axial load of 590 kN and an approximately symmetrical beam arrangement.

| Input | Value |
|---|---:|
| Column section | 225 × 225 mm |
| Clear height | 3,000 mm |
| Effective length factor, both axes | 0.75 |
| Effective length, both axes | 2,250 mm |
| Bracing | Both axes braced |
| Ultimate axial force | 590 kN |
| Concrete cube strength, fcu | 25 MPa |
| Reinforcement yield strength, fy | 460 MPa |
| Beam span imbalance | 0% |
| Imposed loading on framing beams | Uniformly distributed |

### 3.1 Classification

Effective length in each direction is 0.75 × 3,000 = 2,250 mm. The slenderness ratios are both 2,250/225 = 10. Under the selected BS 8110 braced-column threshold of 15, the column is short in both directions.

### 3.2 Equation 39 scope

Equation 39 is not a generic axial-column formula. The engine requires:
- a short braced column;
- approximately symmetrical beam arrangement;
- beams designed for uniformly distributed imposed loading;
- beam spans differing by no more than 15% of the longer span;
- no significant applied moment for this simplified axial-load route.

The solver rejects the equation-39 route if the uniform-imposed-load condition is missing, if the arrangement is not declared symmetrical, if span imbalance exceeds 15%, or if a significant applied moment is supplied.

### 3.3 Longitudinal steel calculation

Gross area Ag = 225 × 225 = 50,625 mm².

For equation 39, The standard's coefficients are 0.35 for the concrete contribution and **0.67fy** for the reinforcement contribution in equation 39; equation 38 uses **0.75fy**. These are verified against BS 8110-1:1997 clauses 3.8.4.3 and 3.8.4.4.

For equation 39:

As,req = max[0.004Ag, (590,000 − 0.35 × 25 × Ag)/(0.67 × 460 − 0.35 × 25)] ≈ 491 mm².

- 4Y12 provides about 452.4 mm², which is below the calculated requirement; the solver rejects it.
- 4Y16 provides about 804.2 mm² and gives an equation-39 axial resistance of about 683.8 kN, above the 590 kN design action.
- The maximum vertically-cast longitudinal steel limit is also checked.

Therefore **4Y16 is selected for this specific example**. It is not a universal column detail.

### 3.4 Link calculation

For the 16 mm compression bars, the BS 8110 minimum link diameter is max(6 mm, 16/4) = 6 mm. From the available link products, Y8 is selected.

The clause 3.12.7.1 maximum pitch is 12 × the smallest compression bar = 192 mm. With this fixture's configured 25 mm spacing increment, the selected pitch is 175 mm c/c. The 175 mm is the chosen increment below the code maximum; it is not a universal spacing prescription.

Links restrain longitudinal compression bars against buckling, confine the concrete core and help maintain cage geometry during concreting. Link diameter and pitch are separate checks.

Clause 3.12.7.2 separately requires corner/alternate-bar restraint using links with an included angle no greater than 135°, with no compression-zone bar more than 150 mm from a restrained bar. The first engine reports the required restraint concept and flags crosstie/shop-drawing verification; it does not yet generate a fabrication-ready tie shape.

## 4. Second column: moment-controlled design

The second input fixture is `examples/column_c2_bs8110_uniaxial_moment_300x300.json`. It describes a 300 × 300 mm column with 400 kN axial force and a 25 kN·m uniaxial moment.

The engine uses strain compatibility for a rectangular section and searches discrete bar layouts. Each trial is recorded so ASTER can explain why a smaller bar layout fails and why the selected arrangement meets the section resistance at the supplied axial force. In this route the current increment reports the selected discrete layout and resistance; it does not claim a continuously interpolated As,req value.

## 5. Braced slender columns

For a braced slender column, the solver now requires signed end moments M1 and M2 and applies the BS 8110 braced-column design-moment envelope:

Mi = max(0.4M1 + 0.6M2, 0.4M2)

The governing design moment is the greatest of M2, Mi + Madd, M1 + Madd/2 and N emin. The additional deflection moment is calculated from Madd = N au, au = beta_a K h and beta_a = (le/b')²/2000. K is supplied or conservatively set to 1.0.

Unbraced/slender sway analysis and biaxial interaction remain blocked until their corresponding global analysis and design checks are implemented and independently verified.

## 6. Running the calculation

Install the project with the development extra:

```bash
python -m pip install -e ".[dev]"
aster-column-design --input examples/column_c1_bs8110_eq39_225x225.json
```

The CLI defaults to Y-bar notation (`4Y16`, `Y8`), which can be changed explicitly through the input prefix fields when the project's bar notation differs. The prefix is a drawing label only; the supplied product certificate and yield strength control the material properties.

The CLI returns a JSON calculation record containing the assumptions, classification, method, required/provided reinforcement where available, link selection, resistance/utilisation, trial-bar explanations, warnings and unsupported conditions.

A result labelled `preliminary_member_check_pass_engineering_review_required` means only that the checks implemented in this increment passed. `issue_for_construction` is always false.

## 7. Status

- Authored course: 15 lessons.
- Bounded column solver: implemented.
- Axial example fixture: 1.
- Uniaxial-moment example fixture: 1.
- Column design regression tests: 13.
- CLI tests: 2.
- Generated training examples: 0.
- Accepted training examples: 0.
- Model fine-tuning: not performed.

The 5,000-example course target is a target, not generated data. Regression tests against hand calculations are useful but do not replace a second independent solver and qualified engineering review before safety-critical use.

## 8. Next engineering increments

1. Complete column design: biaxial interaction, column shear, crosstie geometry, confinement, joint checks, anchorage/laps, starter bars, fire and robustness.
2. Implement global load take-down and frame analysis so column actions are derived from actual slabs, beams, walls, roofs and load combinations rather than typed manually.
3. Generate coordinated column plans, sections, elevations, schedules and calculation drawings.
4. Implement beam analysis/design, including flexure, shear, torsion, serviceability and reinforcement detailing.
5. Continue through slabs, stairs, masonry/lintels, foundations, retaining structures and roof members using the same analysis → design → detailing → drawing → verification workflow.

## References

- BS 8110-1:1997 (controlled edition and project acceptance required).
- SON Library, NIS 117:2024 Grade 420 reinforcement listing: https://www.son.gov.ng/library/?g=civil&s=2&t=groups-opac
- Structura.ng column worked example (23 August 2026): https://structura.ng/learn/column-design — secondary arithmetic regression reference, not the governing standard.
- ProtaStructure Design Guide — Column Design to BS 8110-1:1997, version 4.0 (16 June 2022): https://d2dpssj7o46s6b.cloudfront.net/documents/protastructure-design-guide-column-design-to-bs-8110-1-1997.pdf — used to audit the expected commercial analysis workflow. No Prota source code or proprietary drawings are copied.
