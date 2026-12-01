# ASTER quantity take-off, material BOQ and standards basis

## What is implemented

ASTER now has a deterministic, unpriced take-off engine. A building workflow may include a `quantity_takeoff` object; the resulting workflow JSON contains a structured BOQ and aggregated material requirements. Prices, rates, currency, taxes, labour costs and equipment costs are deliberately absent.

Available item types:

- Concrete member volumes with an explicit volumetric mix specification.
- Reinforcement grid layouts using the existing bar-spacing schedule.
- Detailed reinforcement bar groups for column main bars, beam bars, links/stirrups and other bar-bending-schedule entries.
- Blockwork area, unit count, joint-mortar volume and optional mortar constituent quantities.
- Rectangular-prism excavation quantities and explicitly stated overbreak allowances.
- Placed/compacted fill volume.
- Formwork contact area.
- 3D-print deposition volume and qualified additive-material constituents per cubic metre.

The source IDs and measurement basis are retained in the report. The report keeps work-item quantities separate from procurement quantities. For example, net measured concrete volume is shown separately from cement, sand, coarse aggregate and water requirements.

## Concrete constituent calculation

The current conventional concrete calculator supports a **volume-proportion** ratio. For a supplied wet concrete volume (V), mix parts (C:S:G), dry-volume factor (F_d), cement bulk density (ho_c), and bag mass (M_b):

[
V_d = V(1+w)F_d
]

[
V_c = V_drac{C}{C+S+G},quad
m_c = V_cho_c,quad
N_{bags} = leftlceil rac{m_c}{M_b}ightceil
]

[
V_s = V_drac{S}{C+S+G},quad
V_g = V_drac{G}{C+S+G}
]

When a water/cement mass ratio is explicitly supplied, ASTER estimates water as (m_w = m_c(w/c)), using an approximate 1 kg/L conversion. The engine requires the dry-volume factor, loose cement bulk density and cement bag mass to be supplied; it does not quietly insert a universal mix conversion. Cement bags are rounded up after aggregating compatible cement requirements across the BOQ.

These calculations are quantity estimates from stated inputs. They do **not** select a structural concrete grade, prove strength/workability/durability, qualify a mix, or satisfy BS EN 206 / BS 8500 automatically. Aggregate moisture, bulking, water absorption, batching tolerances and project-specific trial results are not inferred. A nominal 1:2:4 ratio is an input example only—not a universal specification or a printable concrete recipe.

## Reinforcement quantity basis

ASTER supports two modes:

1. **Layout mode:** bar count is calculated from the specified distribution width and spacing, with effective bar length and nominal theoretical mass (d^2/162) kg/m.
2. **Detailed bar-group mode:** uses explicit bar count and cut length for a member and bar mark/function. This can represent main bars and links/stirrups when their cut lengths come from a structural detailing or bar-bending schedule.

Neither mode generates a safe reinforcement design. The schedule must be produced by the structural design/detailing engine or supplied as a reviewed input. Unless already included in the submitted cut length, laps, hooks, anchorage, development, bends, couplers, chairs, spacers, cutting optimisation and congestion allowances are not inferred. The output remains a geometric/material quantity schedule, not a code check.

## Blockwork, excavation and fill

Blockwork counts use the net wall area after stated openings and the declared block/joint module. Mortar is a geometric joint-volume estimate from net wall volume less the external block envelope. Hollow cores are not assumed to be filled. Reinforced or grouted cores, lintels, ties, movement joints and special details require separate measured/design items.

Excavation volume currently uses a rectangular prism. Batter slopes, working space, support systems, dewatering, overbreak, swell and truck-haul conversion require explicit inputs. Placed fill is reported as a compacted/placed volume; loose-delivery conversion and compaction acceptance need project-specific material and test records.

Formwork is reported as contact area. It is not counted as a purchase quantity for reusable panels, timber or proprietary systems.

## Additive / 3D-print material take-off

For printed work, ASTER can use the deposition volume from its current print-plan estimate or an explicitly supplied volume. Constituent material quantities are only computed when the user supplies an identified printer profile, a qualification/trial reference and a composition per cubic metre (for example, kg of binder, kg of graded aggregate, litres of water and kg of admixture).

No printable mix recipe is invented. The print-plan volume currently uses a simplified geometric bead approximation; it excludes items such as travel moves, priming, purge, pumping losses, machine setup and cleaning. A qualified batch recipe and machine/process validation remain required.

## Link BOQ entries to the Gantt chart

Each BOQ input may include explicit `activity_ids` containing ASTER construction event IDs. The building workflow resolves those identifiers against its 4D schedule and emits `activity_material_links`. If there is no explicit activity mapping, it may use an exact match between a schedule element ID and the BOQ line's source element IDs.

The resulting link carries the event ID, phase, scheduled times/status, BOQ item IDs, and corresponding material requirement IDs. This allows the desktop Gantt/activity inspector to show the quantities and materials relevant to a selected construction event.

For controlled stage quantities, a BOQ input may additionally provide `activity_allocations`, an array of `{activity_id, fraction}` objects. Fractions must be positive, unique per activity and sum to no more than 1.0 for each BOQ item. The activity material link then scales the BOQ quantity and that source item's material contribution by the explicit fraction. For example, a 1.0 m³ concrete item allocated 0.75 to a placing activity and 0.25 to a finishing activity will report 0.75 m³ and 0.25 m³ respectively; concrete constituents are split using the same fractions. This is a user-/method-statement-supplied allocation, not an ASTER guess.

**Important boundary:** where no allocation fractions are supplied, links remain project-total references. ASTER must not show the entire quantity as consumed by every linked activity. Rework, spillage, waste, curing holds, partial pours and other real operational quantities require explicit activity-level measurement or an approved method statement.

## Export

After `aster-build` writes a workflow result containing a BOQ, use:

```bash
aster-export-boq --workflow /path/to/aster-workflow.json --output /path/to/aster-boq.json
```

or:

```bash
aster-export-boq --workflow /path/to/aster-workflow.json --output /path/to/aster-boq.csv
```

CSV contains both work items and aggregated material rows. It intentionally has no rate or amount columns. For an isolated take-off fixture such as `examples/material_takeoff_demo.json`, pass its `quantity_takeoff` object to `build_quantity_takeoff` in the local Python API; the fixture values are synthetic and not an approved building design.

## Standards register: recorded status and boundaries

ASTER now includes a versioned reference registry. It records editions, status metadata, scope notes and official/source links, and allows a project to select its structural, geotechnical, concrete specification, additive quality and quantity measurement basis. This is a **reference and design-basis selection layer**, not yet a structural or geotechnical code-calculation engine. Every record currently has `implementation_status=reference_only`.

Important registry notes as at 1 December 2026:

- **BS 8110-1:1997** is recorded as withdrawn in the UK. ASTER only permits its selection as an explicitly confirmed legacy reference; it is not the default for new work.
- **BS EN 1992-1-1:2004+A1:2014** and **BS EN 1997-1:2004+A1:2013** are first-generation Eurocode references. For UK work, the BSI coexistence/withdrawal timetable keeps the first-generation Eurocodes in use until 30 March 2028.
- **BS EN 1992-1-1:2023** and **BS EN 1997-1:2024** are second-generation editions. The matching UK National Annexes are recorded separately (EC2 NA published 31 March 2026; EC7 NA published 30 September 2026). Mixing first- and second-generation references triggers a review warning.
- **BS 8500-1:2023** is recorded as the UK complementary concrete specification reference. The Concrete Society notes the BS EN 206-1:2026 / BS EN 206-2:2026 publication and that a corresponding BS 8500 revision is in progress; check the current licensed editions and national provisions before design or specification.
- **ISO/ASTM 52939:2023** is recorded for additive-construction process qualification and quality assurance. It does not replace design approval or material-property characterisation/testing, and it does not cover all construction HSE requirements.
- **RICS NRM 2 (2021, reissued as practice information in 2022)** is recorded as a detailed measurement framework for building-work bills of quantities. It is a measurement rule, not a structural design code.

The status of a British Standard in the UK does not establish the legal or contractual design basis in Nigeria. ASTER therefore requires a project jurisdiction and emits a warning when BSI references are selected outside the UK. It does not assume a UK National Annex is appropriate for a Nigerian project. The project owner and qualified design team must establish the applicable Nigerian requirements, authority conditions, contract provisions and any agreed National Annex/design parameters.

## What remains to be built

- Automatic geometry extraction of concrete volumes, excavation surfaces, blocks and formwork from a complete IFC / coordinated multi-sheet PDF design set.
- A complete structural analysis and design engine that generates member sizes and reinforcement, then emits reviewed bar-bending schedules.
- Foundation option sizing and geotechnical verification derived from superstructure actions plus site investigation (borehole/CPT/SPT/lab, groundwater and settlement evidence).
- Measurement rules and descriptions expanded across the full building work breakdown, with an explicit project-selected method (NRM or another required local/contract standard).
- Production-grade additive mix qualification and machine-specific printable process data.
- A complete 4D link from each BOQ quantity to element geometry, material delivery, worker/equipment assignment and construction activity.

The current take-off engine is a tested foundation for this work, not a claim that ASTER already produces a complete construction-ready BOQ automatically from any architectural PDF.
