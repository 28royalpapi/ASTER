# ASTER: code governance and boundary-condition control

**Status:** implementation contract; not a declaration that ASTER is code-compliant or ready for construction design.

## Non-negotiable engineering rule

A structural design decision must be traceable to the exact project-adopted code basis, verified licensed source, relevant clause/table/annex, source-derived input values, deterministic solver version, independent reference check and qualified engineer review. A language model, generic textbook formula, remembered coefficient, public search snippet or standards catalogue entry is not an authority for a code design check.

If any required source, edition, national parameter, clause mapping, drawing evidence, connection detail or critical input is missing or contradictory, ASTER must return a blocked / not-assessable result. It must not substitute a default, silently mix code generations or label a synthetic exercise as compliant.

## Project code basis required

Every project design basis must identify:
- project, jurisdiction, approving authority and contractual/design specification;
- exact code family, part, edition, amendments and corrigenda for each relevant check;
- coherent suite generation and applicable National Annex/NDP or a written authority-confirmed disposition where a national annex is not applicable;
- the licensed standard asset, licence basis, SHA-256 fingerprint, verification status, reviewer and verification date;
- an exact clause/table/annex reference for every code-dependent check, linked to the same source fingerprint;
- independently validated implementation and a qualified reviewer disposition.

A standard appearing in ASTER's public reference registry is **reference metadata only**. It does not prove that the licensed document is present, that the project has adopted it, that a clause has been correctly interpreted, or that a calculation has been implemented.

No single code suite is automatically imposed on every project. In particular, BSI publication status or a UK National Annex does not establish the adopted design basis for a Nigerian project. The responsible authority, client brief, contract and current local requirements must be checked.

## Eurocode transition control (checked 4 December 2026)

The European Commission Joint Research Centre states that second-generation Eurocode parts were made available to national standardisation bodies by 30 March 2026, with a latest national publication/implementation date of 30 September 2027 and withdrawal of conflicting first-generation national standards by 30 March 2028. These are transition milestones, not a universal instruction to choose one generation for every project. Actual national adoption and National Annex status must be verified for the project's jurisdiction and date.

For the UK specifically, the Institution of Structural Engineers' October 2026 guidance states that first-generation Eurocodes remain applicable during the transition until 30 March 2028 unless otherwise specified; it also publishes current National Annex schedules. These UK positions must not be transplanted to Nigeria or another country.

References:
- European Commission JRC, Second Generation Eurocodes: https://eurocodes.jrc.ec.europa.eu/second-generation-eurocodes
- European Commission JRC, Eurocodes FAQs: https://eurocodes.jrc.ec.europa.eu/faq
- Institution of Structural Engineers, UK Eurocodes publication schedule (19 October 2026): https://www.istructe.org/resources/eurocodes/publication-schedule-of-uk-national-annexes-and-fu/
- Institution of Structural Engineers, Second-Generation Eurocodes overview: https://www.istructe.org/resources/eurocodes/

## Boundary conditions are structural model inputs, not visual guesses

For the current ASTER 2D elastic frame engine, a node has three global degrees of freedom: horizontal translation \`ux\`, vertical translation \`uy\` and rotation \`rz\`. The engine accepts explicit Boolean restraints for these DOFs.

| Idealisation | ux | uy | rz | Interpretation |
|---|---|---|---|---|
| Fixed | restrained | restrained | restrained | zero translations and zero rotation |
| Pinned | restrained | restrained | free | zero translations; rotation permitted |
| Roller free-x | free | restrained | free | global x translation permitted |
| Roller free-y | restrained | free | free | global y translation permitted |
| Free | free | free | free | no support restraint |

The roller labels identify the free **global translation DOF**. They are not a general solution for arbitrary inclined rollers. Translational/rotational springs, semi-rigid joints, inclined constraints and member-end releases are outside the current solver scope and must be rejected rather than approximated.

A fixed beam end in the model has \`rz = restrained\`; the solver must return zero rotation at that node. Two fixed ends therefore mean zero rotation at both ends in the idealised model. This is a modelling statement, not proof that a real connection is fixed. The physical connection detail, stiffness, continuity, reinforcement/anchorage or steel connection design and construction evidence must justify the idealisation.

For a project model, each support mapping requires a qualified-verified source: drawing ID, revision, sheet, page and region; an approved analysis-model ID/revision/approval; or a referenced engineer instruction. A teaching assumption may be used only when explicitly stated in the exercise and marked not-for-project-use.

Member-end releases are separate from support restraints. ASTER's current 2D frame solver assumes rigid continuity at connected member ends. The project frame builder requires an explicit, engineer-verified rigid-continuity idealisation tied to an approved analysis model. It rejects missing evidence and pinned/hinged/released/semi-rigid member ends rather than treating them as rigid. A verified analysis idealisation is not proof of the real connection's capacity, stiffness, reinforcement or steel detailing; those require separate code-based design checks.

## Frame-builder scope gate

The architectural-grid frame builder does not accept bare base-restraint booleans as project evidence. The multi-frame building coordinator passes the same verified support and member-end evidence into every selected elevation frame; it does not invent separate support conditions for each grid line. Project-specific differences between foundations or joints must be modelled explicitly in a future, more detailed 3D or per-support connection implementation. It requires a fixed/pinned/roller idealisation tied to a verified drawing detail, approved analysis model or engineer instruction. It separately requires explicit rigid-continuity member-end assumptions backed by an approved analysis-model reference. The present 2D solver rejects releases, springs, semi-rigid joints and inclined rollers. This builder still produces a preliminary elastic analysis model only; load combinations, member resistance, reinforcement, anchorage, durability and fire checks are not thereby code-verified.

## Code gate output meaning

\`ready_for_source_bound_calculation_review\` means only that the required source and clause metadata are complete. It does **not** mean:
- the code has been correctly interpreted;
- the member design equations or solver are implemented;
- independent calculation verification has passed;
- the design is safe, approved or released for construction.

A synthetic mechanics exercise may teach a fixed-end idealisation and verify a solver against an independent mechanics solution. It is not a code resistance/detailing check. Beam flexure, shear, torsion, punching, reinforcement spacing, anchorage, cover, fire and durability checks remain blocked until their exact project code source and clause map have passed the gate and the deterministic implementation has been independently verified.

## Immediate superstructure work sequence

1. Support conditions, member connectivity, end releases, restraint evidence and solver limitations.
2. Beam statics, reactions, N/V/M diagrams, deflection and continuity.
3. Frame analysis, joint assumptions, diaphragms, sway and second-order behaviour.
4. RC beam flexure, shear, torsion, serviceability and detailing against the adopted code.
5. Slab systems, flexure, one-way/punching shear, openings and detailing.
6. Columns, walls, joints, stairs, transfer members, roof systems and global robustness.
7. Steel/composite/masonry/timber members and connections where included in project scope.
8. Independent numerical oracles, held-out project tests, qualified review and code-bound release gates.

The order is a curriculum implementation sequence, not a rule that one structural system is suitable for every building.
