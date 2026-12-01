# Structural design code-engine candidate audit

**Review date:** 1 December 2026  
**Purpose:** identify reusable engineering-code implementations for ASTER without silently treating an open-source package as a certified design system.

## 1. First candidate: fib International StructuralCodes

- Repository: https://github.com/fib-international/structuralcodes
- Pinned review revision: `3a1c45868d6e7268a89fa24fcb1a3a93a7860cf6` (29 October 2026).
- Package: `structuralcodes` version 0.7.3 (PyPI release 29 October 2026).
- Licence: Apache License 2.0, confirmed from the repository's LICENSE file.
- Runtime: Python >= 3.11; its current pyproject declares NumPy, SciPy, Shapely >= 2 and MeshPy >= 2026.1; OS classifier is OS Independent.

### What is reusable

The repository separates code equations, material models/constitutive laws, geometry and section calculators. Its source tree contains distinct EC2 2004 and EC2 2023 packages, concrete and reinforcement material classes for those editions, plus tests and API documentation. Examples documented by the project include:
- `structuralcodes.codes.ec2_2004` code equations;
- `ConcreteEC2_2004` and corresponding reinforcement material models;
- EC2 2023 concrete/reinforcement material classes and a subset of second-generation equations;
- section/geometry calculation infrastructure.

This is the strongest candidate currently found for the **code-equation/material/section calculation layer**. It may reduce duplicated implementation effort and provide a common library API for ASTER's code adapters.

### What it does not establish

It is not a finished ASTER building-design engine. The inspected tree demonstrates EC2 equation/material/section capabilities, not a complete automated structural workflow for arbitrary buildings. It does not provide ASTER's architectural drawing interpretation, complete load take-down, member layout, all beam/column/slab design and detailing, geotechnical investigation, EC7 foundation option selection, Nigerian design parameters, 4D construction sequence or BOQ.

The tree shows EC2 2004 and EC2 2023 modules, but their presence does not prove complete coverage of every clause, National Annex, member type or transition requirement. Each required formula/function must be mapped to a licensed standard clause and tested against independent benchmark examples before ASTER exposes it as a design check.

### Integration decision

**Candidate for a controlled integration spike; not yet installed or called by ASTER.**

Required gates before adoption:
1. Pin exact package version and repository commit; vendor or bundle only with Apache 2.0 LICENSE/NOTICE attribution intact.
2. Build a thin ASTER adapter that receives typed inputs and returns typed results with code edition, National Annex parameters, clause reference, units, calculation trace, engine version and evidence status.
3. Verify each adopted check against independently worked benchmark cases and at least one trusted professional calculation source.
4. Check whether the library's dependencies (especially MeshPy, SciPy and Shapely) can be bundled offline on Windows, Linux and macOS with acceptable installer size.
5. Explicitly reject unavailable or unsupported code checks rather than silently substituting a different edition or formula.
6. Have a qualified structural engineer review the benchmark suite, implementation scope and project applicability before any construction-ready output.

Official project resources:
- Repository: https://github.com/fib-international/structuralcodes
- Exact review commit: https://github.com/fib-international/structuralcodes/commit/3a1c45868d6e7268a89fa24fcb1a3a93a7860cf6
- Documentation: https://fib-international.github.io/structuralcodes/
- PyPI: https://pypi.org/project/structuralcodes/

## 2. FoundationDesign

- Repository: https://github.com/kunle009/FoundationDesign
- License: GNU GPL-3.0, confirmed from the repository LICENSE and package metadata.
- The README describes pad and combined pad footing analysis/design, with bending, shear, sliding, crack-width and punching-shear checks, plus reinforcement provisions. The current package setup reports version 0.1.2; documentation and examples focus on those shallow-foundation types.

**Decision:** useful to study as a separate geotechnical/structural foundation benchmark candidate. Do not copy or link it into ASTER's distributable application without a deliberate GPL compatibility/legal decision. It is not a substitute for ASTER's ground-investigation model, soil-parameter derivation, settlement assessment, deep foundations, ground improvement, or complete substructure design.

## 3. Concrete-Design-EC2

- Repository: https://github.com/gwilldan/Concrete-Design-EC2
- License: Creative Commons Attribution-NonCommercial 4.0 (CC BY-NC 4.0), stated in its README and LICENSE.
- The repository is a Python/Jupyter worked-calculation guide for analysis, slabs, beams, columns and pad footings. Its stated basis is first-generation EN 1992-1-1:2004 with an older UK National Annex and it uses withdrawn BS 8110-1:1997 for several items where it says EC2 has no rule. Its README explicitly calls it a learning aid and requires competent-engineer checking.

**Decision:** do not incorporate its code, notebooks, sheets or adapted material into a commercial ASTER distribution under its current non-commercial licence. It may be considered as a private study/reference source subject to its licence, but its code basis is not a current ASTER design basis and requires edition/withdrawal review.

## 4. EurocodePy

- Repository: https://github.com/pcachim/eurocodepy
- The public README describes Eurocode calculation utilities and declares LGPL-3.0. Its disclaimer characterises it as educational/research software, not certified, and says final calculations must be verified against official standards and reviewed by a qualified structural engineer.

**Decision:** secondary candidate only. Audit supported standards, code paths, tests, package health and the LGPL obligations before any adoption.

## 5. ASTER decision

ASTER should not select a code library based only on the phrase "Eurocode support". The structural and geotechnical engines must be versioned by **standard + part + edition + National Annex + project jurisdiction**. A result must identify what was actually checked and what is missing.

Priority investigation:
1. StructuralCodes for EC2 material/section/check primitives.
2. A separate, independently audited EC7/geotechnical engine for ground investigation, bearing resistance, settlement, stability and foundation design.
3. ASTER-owned member orchestration, load transfer, reinforcement detailing/bar schedules, foundation alternative selection and CAD/BIM output.
4. Cross-engine regression cases that compare hand calculations, a trusted reference and ASTER results.

The current ASTER standards registry is a reference-selection layer only. These candidates have not been integrated into ASTER's calculation path and no code-compliant design claim is made by this audit.
