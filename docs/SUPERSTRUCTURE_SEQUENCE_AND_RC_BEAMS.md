# ASTER superstructure sequence and next course

**Date:** 7 December 2026  
**Implementation branch:** `work/rc-beams-next-superstructure-course-20261207`  
**Scope:** Conventional reinforced-concrete buildings first; masonry systems and roof systems are explicit follow-on paths.

## 1. What the repository audit actually showed

The structural expansion file contains 187 topic specifications and 193 referenced lessons, but its own status is `expanded_curriculum_and_example_specification_authored_training_not_started`. Its topic records are marked `specification_only_examples_not_generated`. Those records must not be represented as completed teaching or model training.

The column sequence is the only clearly identified, member-specific reinforced-concrete teaching sequence in the existing topic map: `CL-01` through `CL-11` cover column geometry/actions, bracing and slenderness, eccentricity, code formulae, interaction, longitudinal bars, links, joints/walls and floor scheduling. Beam and slab topics appear in the wider specification, but their presence as linked topic IDs does not prove those topics were actually taught or their examples generated.

This implementation therefore treats columns as the completed predecessor and authors the next actual course: reinforced-concrete beams.

## 2. Structural sequence: design the frame, then the infill

A reinforced-concrete moment/frame building and a load-bearing masonry building are different structural systems. ASTER must identify which one the architectural and structural evidence describes before it selects a design route.

### A. Reinforced-concrete frame

The primary gravity-resisting skeleton is ordinarily:

1. **Columns and other vertical supports** — establish the vertical load path and lateral-frame role.
2. **Beams** — collect loads from slabs, supported walls, secondary beams and other specified actions, then transfer them to columns or structural walls.
3. **Slabs** — span to beams, walls or columns according to the selected floor system; slab and beam action must be analysed together where they interact.
4. **Stairs, structural walls/cores and lateral system** — complete the vertical-circulation and stability system and coordinate it with the frame.
5. **Masonry infill, partitions and envelope walls** — normally treated as non-frame elements unless the design explicitly assigns them a structural role.
6. **Lintels and local supports at wall openings** — support the masonry or other specified loads over doors and windows and transfer those loads to their bearings.
7. **Roof system and finishes** — design roof slab, truss, rafters or other roof structure separately from ceiling finishes.

For construction planning, columns are commonly followed by beam/slab formwork, reinforcement, inspection and concrete placement; many RC beam-and-slab floors are cast in a coordinated or monolithic pour, subject to the design and construction-joint plan. Masonry infill is then sequenced in accordance with frame stability, movement, restraint, access and the approved method statement. A project may use a different staged sequence, but ASTER must not silently turn that site sequence into the structural design model.

### B. Load-bearing masonry building

Where masonry walls themselves carry floor or roof actions, the model is different:

- walls are structural elements, not merely infill between RC columns;
- wall material, unit strength, mortar, thickness, slenderness, eccentricity, restraint, lateral support and openings become design inputs;
- lintels, bond/ring beams, floor/roof bearings and wall-to-floor ties form part of the structural load path;
- the foundation must be designed for the wall reactions and the governing ground conditions.

ASTER must not apply the RC-frame sequence to this system. It must establish the structural system first.

The canonical machine-readable path is `data/curriculum/aster_superstructure_learning_path_v1.json`. It records the RC-frame and load-bearing-masonry branches separately, the column → beam → slab design-learning order, high-level construction-stage templates, abstention cases and status semantics. Automated tests protect these distinctions.

## 3. Corrections to the construction terminology

- **Column:** a vertical structural member. Starter bars or projecting reinforcement from a foundation/previous lift are developed into the next column lift according to the detail. The cage, links, formwork, concrete placement, curing and release checks must all be represented.
- **Beam:** a primary or secondary horizontal/ inclined structural member transferring actions to supports. The floor beam is not the same thing as a small lintel above a door or window.
- **Lintel:** a member over a wall opening. It supports the masonry and any other actions assigned to it above the opening and delivers them to its bearings. The material may be reinforced concrete, steel, precast or a proprietary system; the design route follows the actual material and supporting masonry.
- **Block wall:** ASTER must classify the wall as load-bearing masonry, RC-frame infill, partition, retaining wall or envelope. A nominal 225 mm thickness (or any other nominal thickness) does not, by itself, establish block strength, density or structural capacity.
- **Column concealment:** an architectural display option may hide or visually integrate a column, but may not delete it, notch it, reduce its section, move reinforcement, compromise cover or change its load path. Any physical integration into a wall must be checked as an engineered detail.
- **Bungalow roof and ceiling:** a ceiling is not the roof. A bungalow still needs a designed roof structure and weatherproof roof covering (or an explicitly designed flat roof slab and its drainage/waterproofing system). The ceiling is a separate internal finish, normally installed after the roof is weather-tight.

## 4. Next course delivered in this branch: reinforced-concrete beams

The machine-readable course is:

- `data/curriculum/aster_rc_beam_course_v1.json`

It contains 12 sequenced lessons:

1. Beam function, classification and load path.
2. Beam geometry, spans, supports and tributary dimensions.
3. Beam actions, masonry wall loads and load combinations.
4. Simply supported, continuous and cantilever beam analysis.
5. Preliminary sizing and flexural resistance.
6. Shear, links and support regions.
7. Torsion and combined actions.
8. Deflection, cracking and vibration.
9. Reinforcement detailing, anchorage, laps and curtailment.
10. Beam-column joints, ductility and seismic detailing.
11. Transfer beams, deep beams and special load-transfer cases.
12. Drawings, coordination, construction and independent checking.

The course is deliberately not just a sequence of formulas. Each lesson needs evidence intake, input units, physical behaviour, calculation/model steps, a worked case, an independent check, missing-input/negative cases and a mastery assessment.

## 5. Code routes and jurisdiction control

The screenshots of Prota's standards selector illustrate the right architectural requirement: ASTER needs distinct, named code routes, not one generic calculation engine with a dropdown label.

For this beam course, the route must be selected per project. Candidate families include Eurocode 2, ACI 318, legacy BS 8110, IS 456, AS 3600, CSA A23.3, TS 500, NZS 3101 and SANS 10100. The exact edition, amendments, companion loading standard, National Annex/national parameters and governing jurisdiction must be recorded before numerical design values are used.

Important restrictions:

- A project must not receive a default code merely because ASTER knows the user's country.
- Do not mix factors, resistance equations, load combinations or detailing limits between code families.
- BS 8110 is a legacy route; ASTER must not silently apply it to a new project.
- The standards menu is not proof that a code implementation is complete. Every route needs source-backed parameters, verified numerical oracles, tests and independent review.
- The 34 candidate standards visible in the Prota screenshots have been transcribed to `data/standards/aster_design_code_registry_v1.json`; two additional masonry design routes (Eurocode 6 and legacy BS 5628) bring the catalogue to 36 routes across six disciplines. Every route is catalogue-only; ambiguous screenshot labels such as DPT 1302-61, NBC 2015, TS 648, TURKISH CYTHYE/TSC2016 and MS 1553 remain unresolved rather than guessed.
- The registry also records missing discipline families: masonry, timber, geotechnical/foundations, fire/robustness, execution/temporary works, and precast/prestressed concrete.
- Do not reproduce copyrighted standard text or tables in training examples without the necessary licence.

### Masonry and lintel follow-on code family

The masonry course will use the applicable jurisdiction's masonry design standard. For a Eurocode route this includes the relevant parts of **Eurocode 6 (EN 1996)** for masonry design, material selection, detailing and execution, with EN 1990/EN 1991 actions and EN 1998 where seismic design is required. Product specifications such as the relevant EN 771 masonry-unit part and EN 998-2 mortar specification must be recorded where applicable. A reinforced-concrete lintel follows the selected concrete design route (for example, Eurocode 2); a steel lintel follows the selected steel route (for example, Eurocode 3); masonry bearing and support conditions still need their masonry checks.

The second-generation Eurocode 6 family includes EN 1996-1-1:2022 (general rules), EN 1996-1-2:2024 (structural fire), EN 1996-2:2024 (materials, durability, detailing and execution) and EN 1996-3:2023 (simplified calculations for unreinforced masonry). BSI lists these parts as current publications; its UK transition notes state that first-generation Eurocodes remain the applicable standards for UK construction until 30 March 2028 unless the authority/project specification provides otherwise. This UK transition must not be transferred to Nigeria: ASTER must resolve the Nigerian approving authority, contract and adopted edition for each project. `BS EN 998-2:2016` is a separate mortar product specification; BSI's current listing incorporates corrigenda from July 2019 and November 2025. Product standards do not replace structural masonry design. ASTER must resolve the applicable local authority and contract before treating any edition as governing.

## 6. The 10,000-example programme

The new beam course defines a **10,000-record target** across the 12 lessons. The quota is stored in the JSON file and sums to exactly 10,000. Current beam-course generated records: **0**. Current accepted beam-course records: **0**.

The quota is not a claim that 10,000 examples already exist. Generation must begin only after the corresponding analysis/design oracle and test envelope exist. Cases must vary in span arrangement, supports, load pattern, section, materials, code family and construction constraints. They must include complete cases, input variation, sensitivity, missing information, revision conflicts, units errors, scope failures and independently checked reference solutions. Paraphrases of one calculation do not count as distinct examples.

A numerical record cannot become a gold label merely because an LLM produced a plausible explanation. It must be reproducible from immutable structured inputs and checked against an independent solver/calculation or qualified engineer reference. Real drawing examples also need rights, page/region ground truth and provenance. Generated calculation cases must remain clearly labelled as generated exercises, not actual buildings.

## 7. Follow-on course order

After the beam course, continue:

1. Reinforced-concrete slabs and beam-slab interaction.
2. Stairs, structural walls/cores and lateral stability.
3. Masonry: block/unit types, mortar, wall roles, strength, slenderness, restraint, openings, lintels, movement joints, durability, workmanship and quality checks.
4. Roof structures: timber/steel trusses, rafters, purlins, roof slabs, bracing, uplift, connections and drainage.
5. Complete multi-storey and bungalow projects, tying architectural plans, structural plans, calculations, reinforcement details and construction stages together.

The masonry course is not being skipped. It is placed after the primary RC frame members so ASTER does not confuse infill and lintels with the frame's main beams and slabs. A load-bearing masonry project will take the masonry design route earlier, because its walls are part of the primary structure.

## 8. Construction-stage curriculum now added

The detailed construction work packages are in `data/curriculum/aster_superstructure_construction_curriculum_v1.json`; the standards and local-control register is in `data/standards/aster_construction_execution_registry_v1.json`; the researched stage explanation is in `docs/SUPERSTRUCTURE_CONSTRUCTION_METHODS_AND_STANDARDS.md`.

This expands the superstructure path to 11 multi-storey stages and 8 bungalow stages. Each stage has a 5,000-record learning target (95,000 total planned records). None of those construction-stage examples have been generated or accepted yet. The course includes the physical reason for the operation, structural/load-path checks, code/product/execution routes, inspection hold points and abstention cases.

The staircase reference dimensions are taken from Section 7.17 of the 2006 Nigerian National Building Code and are limited to the stated interior-exit-stair context and exceptions. They are not universal structural stair dimensions. The bungalow setting-out module also prevents ASTER from assuming that an oversite/floor slab can carry wall line loads without design evidence.

## 9. Status and release discipline

| Item | Status in this branch |
|---|---|
| Repository audit of column/beam/slab/masonry topic records | Completed |
| 12-lesson beam course authored in JSON | Completed |
| Beam example quota sums to 10,000 | Verified by automated test |
| Beam worked examples generated | Not yet |
| Beam numerical oracle/solver implemented | Not yet |
| Beam examples independently reviewed | Not yet |
| Model fine-tuned on this course | Not yet |
| Masonry and lintel course | Queued next |
| Main branch changed | No |

This branch adds curriculum content and validation only. It does not claim to deliver a finished structural design engine, construction approval, or trained ASTER model.
