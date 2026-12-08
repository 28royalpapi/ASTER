"""First-order 3D Euler-Bernoulli space-frame analysis for ASTER.

This deterministic solver assembles beam/column frame members with axial,
torsional and biaxial flexural stiffness, solves explicit load combinations,
and reports nodal displacements, support reactions and local member end actions.

It is not a plate/shell solver, global building stability certification, P-Delta
solver, seismic design engine, or a substitute for independent verification.
All section/material properties, supports, connections and load paths are
explicit project inputs with provenance.
"""
from __future__ import annotations

from math import sqrt, isfinite
from typing import Any, Mapping

DOF_NAMES = ("ux", "uy", "uz", "rx", "ry", "rz")
SCHEMA_ID = "aster_space_frame_model_v1"


class SpaceFrameInputError(ValueError):
    """Invalid or unsupported 3D space-frame model."""


def _vec3(value: Any, label: str) -> tuple[float, float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise SpaceFrameInputError(f"{label} must contain exactly three values")
    result = tuple(float(v) for v in value)
    if not all(isfinite(v) for v in result):
        raise SpaceFrameInputError(f"{label} contains a non-finite value")
    return result  # type: ignore[return-value]


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _cross(a, b):
    return (
        a[1]*b[2]-a[2]*b[1],
        a[2]*b[0]-a[0]*b[2],
        a[0]*b[1]-a[1]*b[0],
    )


def _norm(a):
    return sqrt(_dot(a, a))


def _unit(a, label):
    length = _norm(a)
    if length <= 1e-12:
        raise SpaceFrameInputError(f"{label} has zero length")
    return tuple(v/length for v in a)


def _zeros(n, m):
    return [[0.0 for _ in range(m)] for _ in range(n)]


def _transpose(a):
    return [list(row) for row in zip(*a)]


def _matmul(a, b):
    rows, inner, cols = len(a), len(b), len(b[0])
    out = _zeros(rows, cols)
    for i in range(rows):
        for k in range(inner):
            aik = a[i][k]
            if aik:
                for j in range(cols):
                    out[i][j] += aik*b[k][j]
    return out


def _matvec(a, x):
    return [sum(aij*xj for aij, xj in zip(row, x)) for row in a]


def _vadd(a, b):
    return [x+y for x, y in zip(a, b)]


def _dot_vec(a, b):
    return sum(x*y for x, y in zip(a, b))


def _solve_dense(matrix, rhs, *, model_id: str) -> list[float]:
    """Partial-pivot Gaussian elimination; raises on a singular/mechanism model."""
    n = len(rhs)
    a = [list(row) for row in matrix]
    b = list(rhs)
    scale = max((abs(v) for row in a for v in row), default=0.0)
    if scale == 0.0:
        raise SpaceFrameInputError(f"{model_id}: global stiffness matrix is zero")
    threshold = scale*1e-12
    for col in range(n):
        pivot = max(range(col, n), key=lambda row: abs(a[row][col]))
        if abs(a[pivot][col]) <= threshold:
            raise SpaceFrameInputError(
                f"{model_id}: singular or unstable structure; stiffness pivot failed at free DOF {col}"
            )
        if pivot != col:
            a[col], a[pivot] = a[pivot], a[col]
            b[col], b[pivot] = b[pivot], b[col]
        pivot_value = a[col][col]
        for row in range(col+1, n):
            factor = a[row][col]/pivot_value
            if factor == 0.0:
                continue
            a[row][col] = 0.0
            for j in range(col+1, n):
                a[row][j] -= factor*a[col][j]
            b[row] -= factor*b[col]
    x = [0.0]*n
    for row in range(n-1, -1, -1):
        residual = b[row] - sum(a[row][j]*x[j] for j in range(row+1, n))
        x[row] = residual/a[row][row]
    return x


def _rotation_axes(start, end):
    ex = _unit(tuple(end[i]-start[i] for i in range(3)), "frame member")
    reference = (0.0, 0.0, 1.0)
    if abs(_dot(ex, reference)) > 0.95:
        reference = (1.0, 0.0, 0.0)
    ey = _unit(_cross(reference, ex), "local y axis")
    ez = _unit(_cross(ex, ey), "local z axis")
    # Rows map a global vector into member-local coordinates.
    return [list(ex), list(ey), list(ez)]


def _element_transform(rotation):
    t = _zeros(12, 12)
    for block in (0, 3, 6, 9):
        for i in range(3):
            for j in range(3):
                t[block+i][block+j] = rotation[i][j]
    return t


def _add_submatrix(target, indices, values):
    for i, row in enumerate(indices):
        for j, col in enumerate(indices):
            target[row][col] += values[i][j]


def _local_stiffness(*, length, E, G, A, Iy, Iz, J):
    """12x12 Euler-Bernoulli space-frame stiffness in local coordinates."""
    k = _zeros(12, 12)
    axial = E*A/length
    torsion = G*J/length
    _add_submatrix(k, [0, 6], [[axial, -axial], [-axial, axial]])
    _add_submatrix(k, [3, 9], [[torsion, -torsion], [-torsion, torsion]])

    l = length
    # Translation in local y and rotation about local z: bending stiffness E*Iz.
    ez = E*Iz
    by = [
        [12*ez/l**3, 6*ez/l**2, -12*ez/l**3, 6*ez/l**2],
        [6*ez/l**2, 4*ez/l, -6*ez/l**2, 2*ez/l],
        [-12*ez/l**3, -6*ez/l**2, 12*ez/l**3, -6*ez/l**2],
        [6*ez/l**2, 2*ez/l, -6*ez/l**2, 4*ez/l],
    ]
    _add_submatrix(k, [1, 5, 7, 11], by)

    # Translation in local z and rotation about local y: bending stiffness E*Iy.
    ey = E*Iy
    bz = [
        [12*ey/l**3, -6*ey/l**2, -12*ey/l**3, -6*ey/l**2],
        [-6*ey/l**2, 4*ey/l, 6*ey/l**2, 2*ey/l],
        [-12*ey/l**3, 6*ey/l**2, 12*ey/l**3, 6*ey/l**2],
        [-6*ey/l**2, 2*ey/l, 6*ey/l**2, 4*ey/l],
    ]
    _add_submatrix(k, [2, 4, 8, 10], bz)
    return k


def _uniform_local_load_vector(qx, qy, qz, length):
    """Consistent 12-DOF member load vector for uniform local line loads.

    q values are N/mm (numerically equal to kN/m). End moments are N*mm.
    """
    f = [0.0]*12
    # Axial distributed load.
    f[0] += qx*length/2
    f[6] += qx*length/2
    # Local-y loading, Hermite beam interpolation in (v, rz).
    f[1] += qy*length/2
    f[5] += qy*length**2/12
    f[7] += qy*length/2
    f[11] -= qy*length**2/12
    # Local-z loading, with right-hand rotation about local y.
    f[2] += qz*length/2
    f[4] -= qz*length**2/12
    f[8] += qz*length/2
    f[10] += qz*length**2/12
    return f


def _check_provenance(item: Mapping[str, Any], label: str, model_status: str) -> str:
    expected = (
        "verified" if model_status == "reviewed_structural_model"
        else "illustrative_fixture_not_for_design"
    )
    if item.get("verification_status") != expected:
        raise SpaceFrameInputError(
            f"{label} verification_status must be {expected!r} for this model type"
        )
    reference = str(item.get("source_reference", item.get("factor_source_reference", ""))).strip()
    if not reference:
        raise SpaceFrameInputError(f"{label} requires source_reference")
    if expected == "verified":
        if not str(item.get("reviewer_role", "")).strip() or not str(
            item.get("reviewer_registration", "")
        ).strip():
            raise SpaceFrameInputError(
                f"{label} requires reviewer_role and reviewer_registration"
            )
    return reference


def _validate(raw: Mapping[str, Any]):
    if raw.get("schema_id") != SCHEMA_ID:
        raise SpaceFrameInputError(f"schema_id must be {SCHEMA_ID!r}")
    project = raw.get("project")
    if not isinstance(project, Mapping):
        raise SpaceFrameInputError("project must be an object")
    project_id = str(project.get("project_id", "")).strip()
    if not project_id:
        raise SpaceFrameInputError("project.project_id is required")
    model_status = project.get("model_status")
    if model_status not in {"reviewed_structural_model", "illustrative_fixture_not_for_design"}:
        raise SpaceFrameInputError("Project model must be reviewed or explicitly illustrative")
    if project.get("geometric_nonlinear", False):
        raise SpaceFrameInputError("Geometric-nonlinear/P-Delta analysis is not implemented")
    if project.get("diaphragm_constraints", False):
        raise SpaceFrameInputError("Rigid/semi-rigid floor diaphragm constraints are not implemented")
    model_id = str(project.get("analysis_model_id", "")).strip()
    if not model_id:
        raise SpaceFrameInputError("project.analysis_model_id is required")

    raw_nodes = raw.get("nodes")
    if not isinstance(raw_nodes, list) or not raw_nodes:
        raise SpaceFrameInputError("At least two nodes are required")
    nodes = {}
    dof_index = {}
    for index, node in enumerate(raw_nodes):
        if not isinstance(node, Mapping):
            raise SpaceFrameInputError("Each node must be an object")
        nid = str(node.get("node_id", "")).strip()
        if not nid or nid in nodes:
            raise SpaceFrameInputError(f"Missing or duplicate node_id {nid!r}")
        xyz = _vec3(node.get("coordinates_mm"), f"node {nid}.coordinates_mm")
        restraints = node.get("restraints")
        if not isinstance(restraints, Mapping) or any(type(restraints.get(d)) is not bool for d in DOF_NAMES):
            raise SpaceFrameInputError(f"Node {nid} must provide Boolean restraints for all six DOFs")
        nodes[nid] = {
            "coordinates_mm": xyz,
            "restraints": {d: restraints[d] for d in DOF_NAMES},
            "source_reference": _check_provenance(node, f"node {nid}", model_status),
        }
        dof_index[nid] = list(range(index*6, index*6+6))

    raw_cases = raw.get("load_cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        raise SpaceFrameInputError("At least one load case is required")
    cases = {}
    for case in raw_cases:
        if not isinstance(case, Mapping):
            raise SpaceFrameInputError("Load case must be an object")
        cid = str(case.get("case_id", "")).strip()
        if not cid or cid in cases:
            raise SpaceFrameInputError(f"Missing or duplicate load case {cid!r}")
        if case.get("category") not in {"permanent", "variable", "wind", "seismic", "temperature", "other"}:
            raise SpaceFrameInputError(f"Load case {cid} has unsupported category")
        cases[cid] = dict(case)
    self_weight_case = project.get("self_weight_load_case_id")
    if self_weight_case is not None:
        if self_weight_case not in cases or cases[self_weight_case]["category"] != "permanent":
            raise SpaceFrameInputError("self_weight_load_case_id must identify a permanent load case")

    raw_combinations = raw.get("load_combinations")
    if not isinstance(raw_combinations, list) or not raw_combinations:
        raise SpaceFrameInputError("At least one explicit load combination is required")
    combinations = {}
    for combo in raw_combinations:
        if not isinstance(combo, Mapping):
            raise SpaceFrameInputError("Load combination must be an object")
        cid = str(combo.get("combination_id", "")).strip()
        if not cid or cid in combinations:
            raise SpaceFrameInputError(f"Missing or duplicate load combination {cid!r}")
        factors = combo.get("factors")
        if not isinstance(factors, Mapping) or set(factors) != set(cases):
            raise SpaceFrameInputError(
                f"Combination {cid} must explicitly provide a factor for every load case"
            )
        if not combo.get("factor_source_reference"):
            raise SpaceFrameInputError(f"Combination {cid} requires factor_source_reference")
        _check_provenance(combo, f"load combination {cid}", model_status)
        if combo.get("status") not in {"approved_project_basis", "illustrative_fixture_not_for_design"}:
            raise SpaceFrameInputError(f"Combination {cid} needs an approved or illustrative status")
        combinations[cid] = {
            "factors": {key: float(value) for key, value in factors.items()},
            "factor_source_reference": combo["factor_source_reference"],
            "status": combo["status"],
        }

    raw_elements = raw.get("elements")
    if not isinstance(raw_elements, list) or not raw_elements:
        raise SpaceFrameInputError("At least one beam/column frame element is required")
    elements = {}
    for element in raw_elements:
        if not isinstance(element, Mapping):
            raise SpaceFrameInputError("Frame element must be an object")
        eid = str(element.get("element_id", "")).strip()
        if not eid or eid in elements:
            raise SpaceFrameInputError(f"Missing or duplicate element_id {eid!r}")
        ni, nj = str(element.get("i_node", "")), str(element.get("j_node", ""))
        if ni not in nodes or nj not in nodes or ni == nj:
            raise SpaceFrameInputError(f"Element {eid} has invalid end nodes")
        if element.get("element_kind") not in {"beam", "column"}:
            raise SpaceFrameInputError(f"Element {eid} must be a beam or column")
        if element.get("joint_behavior", "rigid") != "rigid":
            raise SpaceFrameInputError(
                f"Element {eid} end releases/springs are not implemented; rigid joints only"
            )
        start, end = nodes[ni]["coordinates_mm"], nodes[nj]["coordinates_mm"]
        length = _norm(tuple(end[i]-start[i] for i in range(3)))
        if length <= 1e-9:
            raise SpaceFrameInputError(f"Element {eid} has zero length")
        section = element.get("section")
        material = element.get("material")
        if not isinstance(section, Mapping) or not isinstance(material, Mapping):
            raise SpaceFrameInputError(f"Element {eid} requires section and material objects")
        props = {
            "A_mm2": float(section["A_mm2"]),
            "Iy_mm4": float(section["Iy_mm4"]),
            "Iz_mm4": float(section["Iz_mm4"]),
            "J_mm4": float(section["J_mm4"]),
            "E_mpa": float(material["E_mpa"]),
            "G_mpa": float(material["G_mpa"]),
        }
        if any(not isfinite(v) or v <= 0 for v in props.values()):
            raise SpaceFrameInputError(f"Element {eid} section/material properties must be positive and finite")
        for ref_field in ("section_source_reference", "material_source_reference"):
            if not str(element.get(ref_field, "")).strip():
                raise SpaceFrameInputError(f"Element {eid} requires {ref_field}")
        _check_provenance(element, f"element {eid}", model_status)
        self_weight = bool(element.get("self_weight_enabled", False))
        density = element.get("self_weight_unit_weight_kN_m3")
        if self_weight and (self_weight_case is None or density is None or float(density) <= 0):
            raise SpaceFrameInputError(
                f"Element {eid} self-weight needs a permanent load case and explicit unit weight"
            )
        rotation = _rotation_axes(start, end)
        transform = _element_transform(rotation)
        local_k = _local_stiffness(
            length=length, E=props["E_mpa"], G=props["G_mpa"],
            A=props["A_mm2"], Iy=props["Iy_mm4"], Iz=props["Iz_mm4"], J=props["J_mm4"],
        )
        dofs = dof_index[ni]+dof_index[nj]
        elements[eid] = {
            "element_id": eid, "element_kind": element["element_kind"],
            "i_node": ni, "j_node": nj, "length_mm": length,
            "dofs": dofs, "rotation": rotation, "transform": transform,
            "local_stiffness": local_k, "props": props,
            "self_weight_enabled": self_weight,
            "self_weight_unit_weight_kN_m3": float(density) if self_weight else 0.0,
            "source_reference": element["source_reference"],
        }

    supports = [
        index*6+i
        for index, node in enumerate(raw_nodes)
        for i, dof in enumerate(DOF_NAMES)
        if node["restraints"][dof]
    ]
    free = [i for i in range(len(nodes)*6) if i not in set(supports)]
    if not supports:
        raise SpaceFrameInputError("Unstable structure: singular or unstable model with no restrained DOF")
    if len(free) > 600:
        raise SpaceFrameInputError("This dense first-order solver is limited to 600 free DOFs")

    nodal_loads = raw.get("nodal_loads", [])
    if not isinstance(nodal_loads, list):
        raise SpaceFrameInputError("nodal_loads must be a list")
    for load in nodal_loads:
        if not isinstance(load, Mapping):
            raise SpaceFrameInputError("Nodal load must be an object")
        if load.get("node_id") not in nodes or load.get("load_case_id") not in cases:
            raise SpaceFrameInputError("Nodal load references an unknown node or load case")
        _vec3(load.get("force_kN"), "nodal force")
        _vec3(load.get("moment_kNm"), "nodal moment")
        _check_provenance(load, "nodal load", model_status)

    element_loads = raw.get("element_loads", [])
    if not isinstance(element_loads, list):
        raise SpaceFrameInputError("element_loads must be a list")
    for load in element_loads:
        if not isinstance(load, Mapping):
            raise SpaceFrameInputError("Element load must be an object")
        if load.get("element_id") not in elements or load.get("load_case_id") not in cases:
            raise SpaceFrameInputError("Element load references an unknown element or load case")
        _vec3(load.get("uniform_global_kN_m"), "uniform_global_kN_m")
        _check_provenance(load, "element load", model_status)

    return {
        "project": project, "nodes": nodes, "dof_index": dof_index,
        "cases": cases, "combinations": combinations, "elements": elements,
        "free": free, "supports": supports,
        "nodal_loads": nodal_loads, "element_loads": element_loads,
    }


def _assemble_stiffness(model):
    dof_count = len(model["nodes"])*6
    global_k = _zeros(dof_count, dof_count)
    for element in model["elements"].values():
        t = element["transform"]
        kg = _matmul(_matmul(_transpose(t), element["local_stiffness"]), t)
        dofs = element["dofs"]
        for i, gi in enumerate(dofs):
            for j, gj in enumerate(dofs):
                global_k[gi][gj] += kg[i][j]
    return global_k


def _combination_load_vector(model, combo):
    total = [0.0]*(len(model["nodes"])*6)
    for load in model["nodal_loads"]:
        factor = combo["factors"][load["load_case_id"]]
        node_dofs = model["dof_index"][load["node_id"]]
        forces = [v*1000.0*factor for v in load["force_kN"]]
        moments = [v*1_000_000.0*factor for v in load["moment_kNm"]]
        for index, value in enumerate(forces+moments):
            total[node_dofs[index]] += value

    loads_by_element_case = {}
    for load in model["element_loads"]:
        key = (load["element_id"], load["load_case_id"])
        q = _vec3(load["uniform_global_kN_m"], "uniform_global_kN_m")
        loads_by_element_case.setdefault(key, [0.0, 0.0, 0.0])
        for i in range(3):
            loads_by_element_case[key][i] += q[i]

    local_loads = {}
    for eid, element in model["elements"].items():
        q_global = [0.0, 0.0, 0.0]
        for case_id in model["cases"]:
            factor = combo["factors"][case_id]
            case_q = loads_by_element_case.get((eid, case_id), [0.0, 0.0, 0.0])
            for i in range(3):
                q_global[i] += factor*case_q[i]
        if element["self_weight_enabled"]:
            sw_case = model["project"]["self_weight_load_case_id"]
            sw_factor = combo["factors"][sw_case]
            area_m2 = element["props"]["A_mm2"]/1_000_000.0
            sw_kN_m = area_m2*element["self_weight_unit_weight_kN_m3"]
            q_global[2] -= sw_factor*sw_kN_m
        rotation = element["rotation"]
        q_local = [sum(rotation[i][j]*q_global[j] for j in range(3)) for i in range(3)]
        f_local = _uniform_local_load_vector(
            q_local[0], q_local[1], q_local[2], element["length_mm"]
        )
        local_loads[eid] = f_local
        f_global = _matvec(_transpose(element["transform"]), f_local)
        for dof, value in zip(element["dofs"], f_global):
            total[dof] += value
    return total, local_loads


def analyse_space_frame(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Run a linear first-order 3D space-frame solution for each load combination."""
    model = _validate(raw)
    global_k = _assemble_stiffness(model)
    free = model["free"]
    results = []
    for combo_id, combo in model["combinations"].items():
        load_vector, local_load_vectors = _combination_load_vector(model, combo)
        reduced_k = [[global_k[i][j] for j in free] for i in free]
        reduced_f = [load_vector[i] for i in free]
        reduced_u = _solve_dense(reduced_k, reduced_f, model_id=model["project"]["analysis_model_id"])
        displacement = [0.0]*(len(model["nodes"])*6)
        for dof, value in zip(free, reduced_u):
            displacement[dof] = value
        residual = [
            value-load
            for value, load in zip(_matvec(global_k, displacement), load_vector)
        ]

        node_results = []
        for node_id, dofs in model["dof_index"].items():
            d = displacement[dofs[0]:dofs[-1]+1]
            node_results.append({
                "node_id": node_id,
                "translation_mm": d[:3],
                "rotation_rad": d[3:],
                "support_reaction_kN": [residual[dofs[i]]/1000.0 for i in range(3)],
                "support_reaction_kNm": [residual[dofs[i]]/1_000_000.0 for i in range(3, 6)],
                "restraints": model["nodes"][node_id]["restraints"],
            })

        member_results = []
        for eid, element in model["elements"].items():
            global_u = [displacement[dof] for dof in element["dofs"]]
            local_u = _matvec(element["transform"], global_u)
            elastic_end_forces = _matvec(element["local_stiffness"], local_u)
            local_end_force = [
                elastic_end_forces[i]-local_load_vectors[eid][i]
                for i in range(12)
            ]
            member_results.append({
                "element_id": eid,
                "element_kind": element["element_kind"],
                "i_node": element["i_node"],
                "j_node": element["j_node"],
                "length_mm": element["length_mm"],
                "local_axes_global": element["rotation"],
                "local_end_actions_i": {
                    "axial_kN": local_end_force[0]/1000.0,
                    "shear_y_kN": local_end_force[1]/1000.0,
                    "shear_z_kN": local_end_force[2]/1000.0,
                    "torsion_kNm": local_end_force[3]/1_000_000.0,
                    "moment_y_kNm": local_end_force[4]/1_000_000.0,
                    "moment_z_kNm": local_end_force[5]/1_000_000.0,
                },
                "local_end_actions_j": {
                    "axial_kN": local_end_force[6]/1000.0,
                    "shear_y_kN": local_end_force[7]/1000.0,
                    "shear_z_kN": local_end_force[8]/1000.0,
                    "torsion_kNm": local_end_force[9]/1_000_000.0,
                    "moment_y_kNm": local_end_force[10]/1_000_000.0,
                    "moment_z_kNm": local_end_force[11]/1_000_000.0,
                },
                "source_reference": element["source_reference"],
            })
        results.append({
            "combination_id": combo_id,
            "node_results": node_results,
            "member_end_actions": member_results,
            "analysis_method": "linear_first_order_3d_euler_bernoulli_space_frame",
        })

    return {
        "schema_id": "aster_space_frame_result_v1",
        "project_id": model["project"]["project_id"],
        "analysis_model_id": model["project"]["analysis_model_id"],
        "model_status": model["project"]["model_status"],
        "status": "linear_first_order_space_frame_analysis_complete_for_supplied_model",
        "node_count": len(model["nodes"]),
        "element_count": len(model["elements"]),
        "load_combination_count": len(model["combinations"]),
        "results_by_combination": results,
        "limitations": [
            "Beam and column elements only; slabs, walls, cores, braces and foundations are not finite elements in this solver.",
            "Member loads must already represent the correct load transfer from floor systems; plate/slab reaction analysis is not implemented.",
            "Linear first-order Euler-Bernoulli analysis only; P-Delta, geometric nonlinearity, imperfections and second-order stability are not implemented.",
            "Rigid joints only; member end releases, semi-rigid connections, offsets, springs and rigid diaphragms are not implemented.",
            "Shear deformation, warping torsion, local buckling and material nonlinearity are not implemented.",
            "Section/material properties, supports and loads require reviewed source provenance and independent benchmark validation.",
            "Local member end actions are reported in local member axes. Mapping these to design-code column/beam axes requires verified section orientation and sign conventions.",
            "This solver does not design reinforcement or steel connections and does not issue a construction approval.",
        ],
        "professional_review_required": True,
        "issue_for_construction": False,
    }
