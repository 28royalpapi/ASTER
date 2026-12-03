"""Deterministic 2D elastic frame analysis for ASTER.

Units:
- node coordinates: mm
- force: N
- moment: N*mm
- elastic modulus: N/mm² (MPa)
- area: mm²
- second moment of area: mm⁴
- member distributed loads: N/mm in member-local axes

Scope: small-displacement, linear-elastic Euler-Bernoulli plane-frame members with
axial and bending stiffness, nodal actions and constant local member UDLs.
This is an analysis engine, not a BS/Eurocode member design checker.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence


SOLVER_VERSION = "aster-frame2d-0.1.0"
DOF_PER_NODE = 3
MAX_FREE_DOFS = 300


class FrameAnalysisError(ValueError):
    """Raised when a frame model cannot be safely assembled or solved."""


@dataclass(frozen=True)
class Node:
    node_id: str
    x_mm: float
    y_mm: float
    restraints: tuple[bool, bool, bool]
    loads: Mapping[str, tuple[float, float, float]]


@dataclass(frozen=True)
class MemberLoad:
    load_case_id: str
    qx_n_per_mm: float
    qy_n_per_mm: float


@dataclass(frozen=True)
class FrameMember:
    member_id: str
    start_node: str
    end_node: str
    elastic_modulus_n_per_mm2: float
    area_mm2: float
    inertia_mm4: float
    loads: tuple[MemberLoad, ...]


@dataclass(frozen=True)
class LoadCase:
    load_case_id: str
    name: str


@dataclass(frozen=True)
class FrameModel:
    model_id: str
    project_id: str
    nodes: tuple[Node, ...]
    members: tuple[FrameMember, ...]
    load_cases: tuple[LoadCase, ...]
    combinations: tuple[dict[str, Any], ...]
    provenance: dict[str, Any]


def _finite(value: Any, name: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise FrameAnalysisError(f"{name} must be numeric") from exc
    if not math.isfinite(result):
        raise FrameAnalysisError(f"{name} must be finite")
    return result


def _positive(value: Any, name: str) -> float:
    result = _finite(value, name)
    if result <= 0:
        raise FrameAnalysisError(f"{name} must be positive")
    return result


def _matrix_zeros(rows: int, cols: int) -> list[list[float]]:
    return [[0.0 for _ in range(cols)] for _ in range(rows)]


def _vector_add_into(target: list[float], indices: Sequence[int], values: Sequence[float]) -> None:
    for index, value in zip(indices, values):
        target[index] += value


def _matrix_add_into(
    target: list[list[float]],
    row_indices: Sequence[int],
    col_indices: Sequence[int],
    values: Sequence[Sequence[float]],
) -> None:
    for i, global_i in enumerate(row_indices):
        for j, global_j in enumerate(col_indices):
            target[global_i][global_j] += values[i][j]


def _transpose(matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    return [list(row) for row in zip(*matrix)]


def _matmul(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> list[list[float]]:
    bt = _transpose(b)
    return [[sum(x*y for x, y in zip(row, col)) for col in bt] for row in a]


def _matvec(matrix: Sequence[Sequence[float]], vector: Sequence[float]) -> list[float]:
    return [sum(a*b for a, b in zip(row, vector)) for row in matrix]


def _transpose_matvec(matrix: Sequence[Sequence[float]], vector: Sequence[float]) -> list[float]:
    return _matvec(_transpose(matrix), vector)


def _solve_linear_system(
    matrix: Sequence[Sequence[float]],
    rhs: Sequence[float],
    *,
    relative_pivot_tolerance: float = 1e-12,
) -> list[float]:
    """Solve with diagonal stiffness scaling and partial pivoting.

    Scaling reduces numerical imbalance between translational and rotational
    degrees of freedom. A zero/non-positive diagonal still signals an
    unsupported or singular degree of freedom in this linear-elastic model.
    """
    n = len(rhs)
    if n == 0:
        return []
    if len(matrix) != n or any(len(row) != n for row in matrix):
        raise FrameAnalysisError("Reduced stiffness matrix has inconsistent dimensions")

    diagonal_scales = []
    for index in range(n):
        diagonal = float(matrix[index][index])
        if not math.isfinite(diagonal) or diagonal <= 0:
            raise FrameAnalysisError(
                f"Frame stiffness is singular or unstable at reduced degree of freedom {index}; check supports, releases and connectivity"
            )
        diagonal_scales.append(math.sqrt(diagonal))

    a = [
        [
            float(matrix[i][j]) / (diagonal_scales[i] * diagonal_scales[j])
            for j in range(n)
        ]
        for i in range(n)
    ]
    b = [float(rhs[i]) / diagonal_scales[i] for i in range(n)]
    scale = max((abs(value) for row in a for value in row), default=0.0)
    if not math.isfinite(scale) or scale <= 0:
        raise FrameAnalysisError("Global stiffness matrix is zero or invalid; the frame is a mechanism")
    threshold = scale * relative_pivot_tolerance

    for pivot_col in range(n):
        pivot_row = max(range(pivot_col, n), key=lambda row: abs(a[row][pivot_col]))
        pivot = a[pivot_row][pivot_col]
        if not math.isfinite(pivot) or abs(pivot) <= threshold:
            raise FrameAnalysisError(
                f"Frame stiffness is singular or unstable at reduced degree of freedom {pivot_col}; check supports, releases and connectivity"
            )
        if pivot_row != pivot_col:
            a[pivot_col], a[pivot_row] = a[pivot_row], a[pivot_col]
            b[pivot_col], b[pivot_row] = b[pivot_row], b[pivot_col]
        pivot = a[pivot_col][pivot_col]
        for row in range(pivot_col + 1, n):
            factor = a[row][pivot_col] / pivot
            if factor == 0.0:
                continue
            a[row][pivot_col] = 0.0
            for col in range(pivot_col + 1, n):
                a[row][col] -= factor * a[pivot_col][col]
            b[row] -= factor * b[pivot_col]

    scaled_solution = [0.0] * n
    for row in range(n - 1, -1, -1):
        residual = b[row] - sum(
            a[row][col] * scaled_solution[col] for col in range(row + 1, n)
        )
        scaled_solution[row] = residual / a[row][row]
        if not math.isfinite(scaled_solution[row]):
            raise FrameAnalysisError("Linear solver produced a non-finite displacement")
    solution = [
        scaled_solution[index] / diagonal_scales[index]
        for index in range(n)
    ]
    return solution


def load_frame_model(raw: Mapping[str, Any]) -> FrameModel:
    if raw.get("schema_version") != "1.0.0":
        raise FrameAnalysisError("Frame model schema_version must be 1.0.0")
    if raw.get("units") != {
        "length": "mm",
        "force": "N",
        "moment": "N*mm",
        "stress": "N/mm2",
        "area": "mm2",
        "inertia": "mm4",
        "distributed_load": "N/mm",
    }:
        raise FrameAnalysisError("Frame model units must exactly match the documented SI/mm convention")
    model_id = str(raw.get("model_id", "")).strip()
    project_id = str(raw.get("project_id", "")).strip()
    if not model_id or not project_id:
        raise FrameAnalysisError("model_id and project_id are required")

    raw_cases = raw.get("load_cases", [])
    if not isinstance(raw_cases, list) or not raw_cases:
        raise FrameAnalysisError("At least one load case is required")
    cases: list[LoadCase] = []
    case_ids: set[str] = set()
    for item in raw_cases:
        if not isinstance(item, Mapping):
            raise FrameAnalysisError("Each load case must be an object")
        cid = str(item.get("load_case_id", "")).strip()
        if not cid or cid in case_ids:
            raise FrameAnalysisError("Load case IDs must be non-empty and unique")
        case_ids.add(cid)
        cases.append(LoadCase(cid, str(item.get("name", cid))))

    raw_nodes = raw.get("nodes", [])
    if not isinstance(raw_nodes, list) or len(raw_nodes) < 2:
        raise FrameAnalysisError("At least two frame nodes are required")
    nodes: list[Node] = []
    node_ids: set[str] = set()
    for item in raw_nodes:
        if not isinstance(item, Mapping):
            raise FrameAnalysisError("Each node must be an object")
        nid = str(item.get("node_id", "")).strip()
        if not nid or nid in node_ids:
            raise FrameAnalysisError("Node IDs must be non-empty and unique")
        node_ids.add(nid)
        restraints_raw = item.get("restraints")
        if not isinstance(restraints_raw, Mapping):
            raise FrameAnalysisError(f"{nid}: restraints must provide ux, uy and rz booleans")
        restraints = tuple(restraints_raw.get(key) for key in ("ux", "uy", "rz"))
        if any(not isinstance(value, bool) for value in restraints):
            raise FrameAnalysisError(f"{nid}: restraints ux, uy and rz must be booleans")
        loads_raw = item.get("loads", {})
        if not isinstance(loads_raw, Mapping):
            raise FrameAnalysisError(f"{nid}: loads must be an object keyed by load_case_id")
        loads: dict[str, tuple[float, float, float]] = {}
        for load_case_id, load in loads_raw.items():
            if load_case_id not in case_ids:
                raise FrameAnalysisError(f"{nid}: nodal load references unknown load case {load_case_id}")
            if not isinstance(load, Mapping):
                raise FrameAnalysisError(f"{nid}/{load_case_id}: nodal load must be an object")
            loads[str(load_case_id)] = (
                _finite(load.get("fx_n", 0), f"{nid}.{load_case_id}.fx_n"),
                _finite(load.get("fy_n", 0), f"{nid}.{load_case_id}.fy_n"),
                _finite(load.get("mz_n_mm", 0), f"{nid}.{load_case_id}.mz_n_mm"),
            )
        nodes.append(Node(
            nid,
            _finite(item.get("x_mm"), f"{nid}.x_mm"),
            _finite(item.get("y_mm"), f"{nid}.y_mm"),
            restraints,
            loads,
        ))

    raw_members = raw.get("members", [])
    if not isinstance(raw_members, list) or not raw_members:
        raise FrameAnalysisError("At least one frame member is required")
    members: list[FrameMember] = []
    member_ids: set[str] = set()
    for item in raw_members:
        if not isinstance(item, Mapping):
            raise FrameAnalysisError("Each frame member must be an object")
        mid = str(item.get("member_id", "")).strip()
        if not mid or mid in member_ids:
            raise FrameAnalysisError("Member IDs must be non-empty and unique")
        member_ids.add(mid)
        start, end = str(item.get("start_node", "")), str(item.get("end_node", ""))
        if start not in node_ids or end not in node_ids or start == end:
            raise FrameAnalysisError(f"{mid}: start_node and end_node must be two distinct existing nodes")
        raw_member_loads = item.get("loads", [])
        if not isinstance(raw_member_loads, list):
            raise FrameAnalysisError(f"{mid}: loads must be a list")
        loads: list[MemberLoad] = []
        for load in raw_member_loads:
            if not isinstance(load, Mapping):
                raise FrameAnalysisError(f"{mid}: member load must be an object")
            load_case_id = str(load.get("load_case_id", ""))
            if load_case_id not in case_ids:
                raise FrameAnalysisError(f"{mid}: member load references unknown load case {load_case_id}")
            loads.append(MemberLoad(
                load_case_id,
                _finite(load.get("qx_n_per_mm", 0), f"{mid}.{load_case_id}.qx_n_per_mm"),
                _finite(load.get("qy_n_per_mm", 0), f"{mid}.{load_case_id}.qy_n_per_mm"),
            ))
        members.append(FrameMember(
            mid, start, end,
            _positive(item.get("elastic_modulus_n_per_mm2"), f"{mid}.elastic_modulus_n_per_mm2"),
            _positive(item.get("area_mm2"), f"{mid}.area_mm2"),
            _positive(item.get("inertia_mm4"), f"{mid}.inertia_mm4"),
            tuple(loads),
        ))

    combinations_raw = raw.get("load_combinations", [])
    if not isinstance(combinations_raw, list):
        raise FrameAnalysisError("load_combinations must be a list")
    combinations: list[dict[str, Any]] = []
    combo_ids: set[str] = set()
    for item in combinations_raw:
        if not isinstance(item, Mapping):
            raise FrameAnalysisError("Each load combination must be an object")
        combo_id = str(item.get("combination_id", "")).strip()
        if not combo_id or combo_id in combo_ids:
            raise FrameAnalysisError("Load combination IDs must be non-empty and unique")
        combo_ids.add(combo_id)
        factors_raw = item.get("factors", {})
        if not isinstance(factors_raw, Mapping) or not factors_raw:
            raise FrameAnalysisError(f"{combo_id}: factors must map load case IDs to factors")
        factors: dict[str, float] = {}
        for case_id, factor in factors_raw.items():
            if case_id not in case_ids:
                raise FrameAnalysisError(f"{combo_id}: unknown load case {case_id}")
            factors[str(case_id)] = _finite(factor, f"{combo_id}.{case_id}.factor")
        combinations.append({
            "combination_id": combo_id,
            "name": str(item.get("name", combo_id)),
            "factors": factors,
            "combination_basis": str(item.get("combination_basis", "user_supplied_linear_combination")),
        })

    return FrameModel(
        model_id=model_id,
        project_id=project_id,
        nodes=tuple(nodes),
        members=tuple(members),
        load_cases=tuple(cases),
        combinations=tuple(combinations),
        provenance=dict(raw.get("provenance", {})),
    )


def _member_matrices(
    member: FrameMember,
    node_lookup: Mapping[str, Node],
) -> tuple[list[list[float]], list[list[float]], list[int], float, float, float]:
    start = node_lookup[member.start_node]
    end = node_lookup[member.end_node]
    dx, dy = end.x_mm - start.x_mm, end.y_mm - start.y_mm
    length = math.hypot(dx, dy)
    if length <= 1e-9:
        raise FrameAnalysisError(f"{member.member_id}: member length is zero")
    c, s = dx / length, dy / length
    e, area, inertia = (
        member.elastic_modulus_n_per_mm2,
        member.area_mm2,
        member.inertia_mm4,
    )
    ea_l = e * area / length
    ei = e * inertia
    l2, l3 = length * length, length * length * length
    k = _matrix_zeros(6, 6)
    k[0][0] = k[3][3] = ea_l
    k[0][3] = k[3][0] = -ea_l
    k[1][1] = k[4][4] = 12 * ei / l3
    k[1][4] = k[4][1] = -12 * ei / l3
    k[1][2] = k[2][1] = 6 * ei / l2
    k[1][5] = k[5][1] = 6 * ei / l2
    k[4][2] = k[2][4] = -6 * ei / l2
    k[4][5] = k[5][4] = -6 * ei / l2
    k[2][2] = 4 * ei / length
    k[5][5] = 4 * ei / length
    k[2][5] = k[5][2] = 2 * ei / length

    transform = [
        [c, s, 0, 0, 0, 0],
        [-s, c, 0, 0, 0, 0],
        [0, 0, 1, 0, 0, 0],
        [0, 0, 0, c, s, 0],
        [0, 0, 0, -s, c, 0],
        [0, 0, 0, 0, 0, 1],
    ]
    kg = _matmul(_matmul(_transpose(transform), k), transform)
    indices = [
        DOF_PER_NODE * list(node_lookup).index(member.start_node) + i for i in range(3)
    ] + [
        DOF_PER_NODE * list(node_lookup).index(member.end_node) + i for i in range(3)
    ]
    return k, kg, indices, length, c, s


def _local_equivalent_udl(load: MemberLoad, length: float) -> list[float]:
    qx, qy = load.qx_n_per_mm, load.qy_n_per_mm
    return [
        qx * length / 2,
        qy * length / 2,
        qy * length * length / 12,
        qx * length / 2,
        qy * length / 2,
        -qy * length * length / 12,
    ]


def _assemble(
    model: FrameModel,
    case_factors: Mapping[str, float],
) -> tuple[list[list[float]], list[float], list[dict[str, Any]], dict[str, Any]]:
    node_lookup = {node.node_id: node for node in model.nodes}
    node_index = {node.node_id: i for i, node in enumerate(model.nodes)}
    total_dofs = len(model.nodes) * DOF_PER_NODE
    global_k = _matrix_zeros(total_dofs, total_dofs)
    global_f = [0.0] * total_dofs
    member_assembly: list[dict[str, Any]] = []
    member_calculations: list[dict[str, Any]] = []

    for node in model.nodes:
        node_base = node_index[node.node_id] * DOF_PER_NODE
        for case_id, factor in case_factors.items():
            fx, fy, mz = node.loads.get(case_id, (0.0, 0.0, 0.0))
            global_f[node_base] += fx * factor
            global_f[node_base + 1] += fy * factor
            global_f[node_base + 2] += mz * factor

    for member in model.members:
        start = node_lookup[member.start_node]
        end = node_lookup[member.end_node]
        dx, dy = end.x_mm - start.x_mm, end.y_mm - start.y_mm
        length = math.hypot(dx, dy)
        if length <= 1e-9:
            raise FrameAnalysisError(f"{member.member_id}: member length is zero")
        k_local, k_global, indices, length, c, s = _member_matrices(member, node_lookup)
        _matrix_add_into(global_k, indices, indices, k_global)

        f_local = [0.0] * 6
        for load in member.loads:
            factor = case_factors.get(load.load_case_id, 0.0)
            if factor == 0.0:
                continue
            equivalent = _local_equivalent_udl(load, length)
            for i, value in enumerate(equivalent):
                f_local[i] += value * factor
        transform = [
            [c, s, 0, 0, 0, 0],
            [-s, c, 0, 0, 0, 0],
            [0, 0, 1, 0, 0, 0],
            [0, 0, 0, c, s, 0],
            [0, 0, 0, -s, c, 0],
            [0, 0, 0, 0, 0, 1],
        ]
        f_global = _transpose_matvec(transform, f_local)
        _vector_add_into(global_f, indices, f_global)
        member_assembly.append({
            "member": member,
            "k_local": k_local,
            "transform": transform,
            "indices": indices,
            "length_mm": length,
            "c": c,
            "s": s,
            "f_local": f_local,
        })
        axial_stiffness = member.elastic_modulus_n_per_mm2 * member.area_mm2 / length
        bending_12_ei_l3 = 12 * member.elastic_modulus_n_per_mm2 * member.inertia_mm4 / (length ** 3)
        bending_6_ei_l2 = 6 * member.elastic_modulus_n_per_mm2 * member.inertia_mm4 / (length ** 2)
        bending_4_ei_l = 4 * member.elastic_modulus_n_per_mm2 * member.inertia_mm4 / length
        bending_2_ei_l = 2 * member.elastic_modulus_n_per_mm2 * member.inertia_mm4 / length
        member_calculations.append({
            "member_id": member.member_id,
            "start_node": member.start_node,
            "end_node": member.end_node,
            "length_mm": round(length, 6),
            "direction_cosine": round(c, 10),
            "direction_sine": round(s, 10),
            "elastic_modulus_n_per_mm2": member.elastic_modulus_n_per_mm2,
            "area_mm2": member.area_mm2,
            "inertia_mm4": member.inertia_mm4,
            "stiffness_term_substitutions": {
                "EA_over_L_n_per_mm": round(axial_stiffness, 10),
                "12EI_over_L3_n_per_mm": round(bending_12_ei_l3, 10),
                "6EI_over_L2_n": round(bending_6_ei_l2, 10),
                "4EI_over_L_n_mm": round(bending_4_ei_l, 8),
                "2EI_over_L_n_mm": round(bending_2_ei_l, 8),
            },
            "equations": {
                "axial_stiffness": "EA/L",
                "local_transverse_stiffness_terms": [
                    "12EI/L^3", "6EI/L^2", "4EI/L", "2EI/L"
                ],
                "equivalent_uniform_load": "[qx L/2, qy L/2, qy L^2/12, qx L/2, qy L/2, -qy L^2/12]",
            },
            "equivalent_local_load_vector": [round(value, 8) for value in f_local],
        })
    return global_k, global_f, member_assembly, {
        "member_calculations": member_calculations,
        "node_order": [node.node_id for node in model.nodes],
    }


def _equilibrium(
    model: FrameModel,
    reaction: Sequence[float],
    external: Sequence[float],
) -> dict[str, float]:
    rx = ry = rm = ex = ey = em = 0.0
    for index, node in enumerate(model.nodes):
        base = index * DOF_PER_NODE
        rx += reaction[base]
        ry += reaction[base + 1]
        rm += reaction[base + 2] + node.x_mm * reaction[base + 1] - node.y_mm * reaction[base]
        ex += external[base]
        ey += external[base + 1]
        em += external[base + 2] + node.x_mm * external[base + 1] - node.y_mm * external[base]
    return {
        "sum_reaction_fx_n": rx,
        "sum_reaction_fy_n": ry,
        "sum_reaction_mz_n_mm": rm,
        "sum_external_fx_n": ex,
        "sum_external_fy_n": ey,
        "sum_external_mz_n_mm": em,
        "residual_fx_n": rx + ex,
        "residual_fy_n": ry + ey,
        "residual_mz_n_mm": rm + em,
    }


def _solve_case(
    model: FrameModel,
    case_id: str,
    case_factors: Mapping[str, float],
    *,
    free_dof_limit: int,
) -> dict[str, Any]:
    global_k, global_f, member_data, assembly_trace = _assemble(model, case_factors)
    restraints = [
        restraint
        for node in model.nodes
        for restraint in node.restraints
    ]
    fixed = [i for i, restrained in enumerate(restraints) if restrained]
    free = [i for i, restrained in enumerate(restraints) if not restrained]
    if not fixed:
        raise FrameAnalysisError("At least one restrained support degree of freedom is required")
    if len(free) > free_dof_limit:
        raise FrameAnalysisError(
            f"Frame has {len(free)} free DOFs; dense solver safety limit is {free_dof_limit}"
        )
    kff = [[global_k[i][j] for j in free] for i in free]
    ff = [global_f[i] for i in free]
    free_solution = _solve_linear_system(kff, ff)
    displacements = [0.0] * len(global_f)
    for dof, value in zip(free, free_solution):
        displacements[dof] = value
    reactions = [
        value - applied for value, applied in zip(_matvec(global_k, displacements), global_f)
    ]

    node_displacements = {}
    node_reactions = {}
    support_reactions = {}
    for i, node in enumerate(model.nodes):
        base = i * DOF_PER_NODE
        disp = {
            "ux_mm": displacements[base],
            "uy_mm": displacements[base + 1],
            "rz_rad": displacements[base + 2],
        }
        react = {
            "fx_n": reactions[base],
            "fy_n": reactions[base + 1],
            "mz_n_mm": reactions[base + 2],
        }
        node_displacements[node.node_id] = {key: round(value, 10) for key, value in disp.items()}
        node_reactions[node.node_id] = {key: round(value, 8) for key, value in react.items()}
        support = {
            key: round(value, 8)
            for key, value, restrained in zip(
                ("fx_n", "fy_n", "mz_n_mm"), react.values(), node.restraints
            ) if restrained
        }
        if support:
            support_reactions[node.node_id] = support

    member_end_actions = {}
    for entry in member_data:
        member = entry["member"]
        indices = entry["indices"]
        d_global = [displacements[index] for index in indices]
        d_local = _matvec(entry["transform"], d_global)
        f_member = [
            a - b
            for a, b in zip(_matvec(entry["k_local"], d_local), entry["f_local"])
        ]
        member_end_actions[member.member_id] = {
            "start_node": member.start_node,
            "end_node": member.end_node,
            "start": {
                "n_axial_n": round(f_member[0], 8),
                "v_local_n": round(f_member[1], 8),
                "m_local_n_mm": round(f_member[2], 8),
            },
            "end": {
                "n_axial_n": round(f_member[3], 8),
                "v_local_n": round(f_member[4], 8),
                "m_local_n_mm": round(f_member[5], 8),
            },
        }
    equilibrium = _equilibrium(model, reactions, global_f)
    max_force_residual = max(abs(equilibrium["residual_fx_n"]), abs(equilibrium["residual_fy_n"]))
    max_moment_residual = abs(equilibrium["residual_mz_n_mm"])
    force_scale = max(
        1.0,
        sum(abs(global_f[index * DOF_PER_NODE]) + abs(global_f[index * DOF_PER_NODE + 1]) for index in range(len(model.nodes))),
    )
    moment_scale = max(
        1.0,
        sum(
            abs(global_f[index * DOF_PER_NODE + 2])
            + abs(model.nodes[index].x_mm * global_f[index * DOF_PER_NODE + 1])
            + abs(model.nodes[index].y_mm * global_f[index * DOF_PER_NODE])
            for index in range(len(model.nodes))
        ),
    )
    equilibrium_check = {
        "force_residual_ratio": max_force_residual / force_scale,
        "moment_residual_ratio": max_moment_residual / moment_scale,
        "tolerance": 1e-8,
        "status": "pass" if (
            max_force_residual / force_scale <= 1e-8
            and max_moment_residual / moment_scale <= 1e-8
        ) else "fail",
    }
    if equilibrium_check["status"] != "pass":
        raise FrameAnalysisError("Solved frame fails the global force/moment equilibrium residual check")
    return {
        "load_case_id": case_id,
        "case_factors": dict(case_factors),
        "displacements": node_displacements,
        "node_reactions": node_reactions,
        "support_reactions": support_reactions,
        "member_end_actions": member_end_actions,
        "global_equilibrium": equilibrium,
        "equilibrium_check": equilibrium_check,
        "calculation_trace": assembly_trace,
    }


def _combine_results(
    combination: Mapping[str, Any],
    case_results: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    factors = combination["factors"]
    keys = next(iter(case_results.values()))
    node_ids = keys["displacements"].keys()
    member_ids = keys["member_end_actions"].keys()

    def combined_dict(section: str, key: str, components: Sequence[str]) -> dict[str, Any]:
        output = {}
        for identity in (node_ids if section in {"displacements", "node_reactions", "support_reactions"} else member_ids):
            values = {}
            for component in components:
                present = False
                total = 0.0
                for case_id, factor in factors.items():
                    case_item = case_results[case_id][section].get(identity)
                    if case_item and component in case_item:
                        present = True
                        total += factor * case_item[component]
                if present:
                    values[component] = round(total, 10 if component.endswith("_mm") or component.endswith("_rad") else 8)
            if values:
                output[identity] = values
        return output

    displacements = combined_dict("displacements", "", ("ux_mm", "uy_mm", "rz_rad"))
    reactions = combined_dict("node_reactions", "", ("fx_n", "fy_n", "mz_n_mm"))
    support_reactions = combined_dict("support_reactions", "", ("fx_n", "fy_n", "mz_n_mm"))
    member_actions = {}
    for member_id in member_ids:
        start = {}
        end = {}
        for section_name, target in (("start", start), ("end", end)):
            for component in ("n_axial_n", "v_local_n", "m_local_n_mm"):
                target[component] = round(sum(
                    factors[case_id] * case_results[case_id]["member_end_actions"][member_id][section_name][component]
                    for case_id in factors
                ), 8)
        member_actions[member_id] = {
            "start_node": case_results[next(iter(factors))]["member_end_actions"][member_id]["start_node"],
            "end_node": case_results[next(iter(factors))]["member_end_actions"][member_id]["end_node"],
            "start": start,
            "end": end,
        }

    equilibrium_values = {}
    for component in (
        "sum_reaction_fx_n", "sum_reaction_fy_n", "sum_reaction_mz_n_mm",
        "sum_external_fx_n", "sum_external_fy_n", "sum_external_mz_n_mm",
        "residual_fx_n", "residual_fy_n", "residual_mz_n_mm",
    ):
        equilibrium_values[component] = sum(
            factors[case_id] * case_results[case_id]["global_equilibrium"][component]
            for case_id in factors
        )
    return {
        "combination_id": combination["combination_id"],
        "name": combination["name"],
        "combination_basis": combination["combination_basis"],
        "case_factors": factors,
        "displacements": displacements,
        "node_reactions": reactions,
        "support_reactions": support_reactions,
        "member_end_actions": member_actions,
        "global_equilibrium": equilibrium_values,
        "combination_note": "Linear superposition only; the supplied factors and combination basis were not code-validated by this analysis module.",
    }



def _member_action_diagrams(
    model: FrameModel,
    member_end_actions: Mapping[str, Mapping[str, Any]],
    case_factors: Mapping[str, float],
    *,
    regular_divisions: int = 20,
) -> dict[str, Any]:
    """Reconstruct exact local N/V/M polynomials and interior moment extrema."""
    if not isinstance(regular_divisions, int) or not 2 <= regular_divisions <= 500:
        raise FrameAnalysisError("regular_divisions must be an integer from 2 to 500")
    node_lookup = {node.node_id: node for node in model.nodes}
    output: dict[str, Any] = {}
    for member in model.members:
        end_actions = member_end_actions.get(member.member_id)
        if not isinstance(end_actions, Mapping) or not isinstance(end_actions.get("start"), Mapping):
            raise FrameAnalysisError(f"{member.member_id}: start member end actions are required")
        dx = node_lookup[member.end_node].x_mm - node_lookup[member.start_node].x_mm
        dy = node_lookup[member.end_node].y_mm - node_lookup[member.start_node].y_mm
        length = math.hypot(dx, dy)
        if length <= 1e-9:
            raise FrameAnalysisError(f"{member.member_id}: member length is zero")
        qx = sum(load.qx_n_per_mm * case_factors.get(load.load_case_id, 0.0) for load in member.loads)
        qy = sum(load.qy_n_per_mm * case_factors.get(load.load_case_id, 0.0) for load in member.loads)
        start = end_actions["start"]
        n0, v0, m0 = float(start["n_axial_n"]), float(start["v_local_n"]), float(start["m_local_n_mm"])
        stations = {round(length * i / regular_divisions, 9): "regular_sample" for i in range(regular_divisions + 1)}
        # With V(x)=V0-qy*x and M'(x)=-V(x), dM/dx=0 at x=V0/qy.
        if abs(qy) > 1e-12:
            critical = -v0 / qy
            if 1e-9 < critical < length - 1e-9:
                stations[round(critical, 9)] = "moment_stationary_point"
        rows = []
        for x, reason in sorted(stations.items()):
            rows.append({
                "x_from_start_mm": x,
                "station_reason": reason,
                "N_local_n": n0 - qx * x,
                "V_local_n": -v0 - qy * x,
                "M_local_n_mm": -m0 + v0 * x + qy * x * x / 2.0,
            })
        ns = [row["N_local_n"] for row in rows]
        vs = [row["V_local_n"] for row in rows]
        ms = [row["M_local_n_mm"] for row in rows]
        output[member.member_id] = {
            "local_axis_length_mm": length,
            "uniform_distributed_loads": {"qx_n_per_mm": qx, "qy_n_per_mm": qy},
            "stations": rows,
            "envelopes": {
                "N_min_n": min(ns), "N_max_n": max(ns),
                "V_min_n": min(vs), "V_max_n": max(vs),
                "M_min_n_mm": min(ms), "M_max_n_mm": max(ms),
            },
            "diagram_basis": "exact linear axial/shear and quadratic moment expressions for constant local UDLs",
        }
    return output


def analyze_frame2d(
    model: FrameModel,
    *,
    free_dof_limit: int = MAX_FREE_DOFS,
) -> dict[str, Any]:
    if free_dof_limit < 1:
        raise FrameAnalysisError("free_dof_limit must be positive")
    node_ids = [node.node_id for node in model.nodes]
    node_lookup = {node.node_id: node for node in model.nodes}
    for member in model.members:
        if member.start_node not in node_lookup or member.end_node not in node_lookup:
            raise FrameAnalysisError(f"{member.member_id}: node lookup failed")
    input_summary = {
        "node_count": len(model.nodes),
        "member_count": len(model.members),
        "load_case_count": len(model.load_cases),
        "load_combination_count": len(model.combinations),
        "dof_count": len(node_ids) * DOF_PER_NODE,
    }
    case_results: dict[str, dict[str, Any]] = {}
    for load_case in model.load_cases:
        case_id = load_case.load_case_id
        case_results[case_id] = _solve_case(
            model, case_id, {case_id: 1.0},
            free_dof_limit=free_dof_limit,
        )
        case_results[case_id]["member_action_diagrams"] = _member_action_diagrams(
            model, case_results[case_id]["member_end_actions"], {case_id: 1.0}
        )
    combinations = []
    for combo in model.combinations:
        combined = _combine_results(combo, case_results)
        combined["member_action_diagrams"] = _member_action_diagrams(
            model, combined["member_end_actions"], combo["factors"]
        )
        combinations.append(combined)
    return {
        "schema_version": "1.0.0",
        "solver_id": SOLVER_VERSION,
        "model_id": model.model_id,
        "project_id": model.project_id,
        "status": "analysis_complete",
        "engineering_use_status": "analysis_only_not_a_code_design_or_construction_approval",
        "analysis_method": "linear_elastic_small_displacement_euler_bernoulli_2d_frame",
        "input_summary": input_summary,
        "input_provenance": model.provenance,
        "load_cases": list(case_results.values()),
        "load_combinations": combinations,
        "limitations": [
            "2D plane-frame analysis only; no out-of-plane action, torsion or spatial frame response.",
            "Small-displacement linear-elastic stiffness only; no P-Delta, material nonlinearity, cracking, creep, shrinkage or staged construction.",
            "Euler-Bernoulli members; no shear-deformation/Timoshenko effect.",
            "Only constant member-local axial/transverse distributed loads and nodal forces/moments are implemented.",
            "No hinges/releases, offsets, springs, diaphragms, shells/plates, stability design or buckling checks.",
            "No load combinations are produced from a building code; supplied combination factors are linearly superposed as entered.",
            "This analysis does not perform BS/Eurocode resistance, serviceability, durability, fire, detailing or reinforcement checks.",
            "Engineering use requires independent benchmark validation and qualified review; no construction approval is produced.",
        ],
    }


def analyze_frame2d_file(
    input_path: str | Path,
    output_path: str | Path,
    *,
    free_dof_limit: int = MAX_FREE_DOFS,
) -> dict[str, Any]:
    source = Path(input_path)
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FrameAnalysisError(f"Cannot read 2D frame input: {exc}") from exc
    if not isinstance(raw, Mapping):
        raise FrameAnalysisError("2D frame input root must be an object")
    # Accept either a direct frame model or the output wrapper from the
    # architectural-grid frame builder. The exact outer input is checksummed.
    model_input = raw.get("frame_model") if isinstance(raw.get("frame_model"), Mapping) else raw
    model = load_frame_model(model_input)
    canonical = json.dumps(raw, sort_keys=True, separators=(",", ":"), allow_nan=False)
    report = analyze_frame2d(model, free_dof_limit=free_dof_limit)
    report["input_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if isinstance(raw.get("warnings"), list):
        report["builder_warnings"] = list(raw["warnings"])
    if "status" in raw and "frame_model" in raw:
        report["frame_builder_status"] = raw.get("status")
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return report
