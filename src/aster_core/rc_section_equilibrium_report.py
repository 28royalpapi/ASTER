"""Human-readable report for converged RC section action-equilibrium solutions."""
from __future__ import annotations
import math
from typing import Any, Mapping

class RCSectionEquilibriumReportError(ValueError):
    pass

def _fmt(value: Any, field: str) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise RCSectionEquilibriumReportError(f"{field} must be numeric") from exc
    if not math.isfinite(number):
        raise RCSectionEquilibriumReportError(f"{field} must be finite")
    return f"{number:,.8g}"

def render_rc_section_equilibrium_report(report: Mapping[str, Any]) -> str:
    if report.get("status") != "section_action_equilibrium_converged":
        raise RCSectionEquilibriumReportError("Only a converged section action-equilibrium result can be reported")
    use = str(report.get("engineering_use_status", "")).lower()
    if "material_section_equilibrium_only" not in use or "not_a_code_resistance" not in use:
        raise RCSectionEquilibriumReportError("Equilibrium report must remain explicitly non-code-resistance")
    target, calculated, residuals, strain = (report.get("target_actions"), report.get("calculated_actions"),
                                               report.get("action_residuals"), report.get("solved_strain_state"))
    if not all(isinstance(item, Mapping) for item in (target, calculated, residuals, strain)):
        raise RCSectionEquilibriumReportError("Converged equilibrium result is missing action, residual or strain data")
    lines = [
        "# ASTER RC Section Action-Equilibrium Calculation", "",
        f"- Section: {report.get('section_id', 'unspecified')}",
        f"- Solver: {report.get('solver_id', 'unspecified')}",
        f"- Iterations: {report.get('iteration_count')}",
        "- Scope: inverse plane-strain equilibrium for supplied material curves", "",
        "## Target actions and calculated section resultants", "",
        "| Action | Target | Calculated | Residual |", "|---|---:|---:|---:|",
        f"| N (N) | {_fmt(target.get('N_n'), 'target N')} | {_fmt(calculated.get('N_compression_positive_n'), 'calculated N')} | {_fmt(residuals.get('N_n'), 'N residual')} |",
        f"| Mx (N·mm) | {_fmt(target.get('Mx_n_mm'), 'target Mx')} | {_fmt(calculated.get('Mx_n_mm'), 'calculated Mx')} | {_fmt(residuals.get('Mx_n_mm'), 'Mx residual')} |",
        f"| My (N·mm) | {_fmt(target.get('My_n_mm'), 'target My')} | {_fmt(calculated.get('My_n_mm'), 'calculated My')} | {_fmt(residuals.get('My_n_mm'), 'My residual')} |", "",
        "## Solved strain state", "",
        f"- epsilon_0: {_fmt(strain.get('epsilon_0'), 'epsilon_0')}",
        f"- kappa_x: {_fmt(strain.get('curvature_x_per_mm'), 'kappa_x')} 1/mm",
        f"- kappa_y: {_fmt(strain.get('curvature_y_per_mm'), 'kappa_y')} 1/mm",
        f"- Strain plane: {strain.get('formula', 'not recorded')}",
        f"- Scaled residual norm: {_fmt(residuals.get('scaled_residual_norm'), 'scaled residual norm')}",
        f"- Convergence tolerance: {_fmt(residuals.get('tolerance'), 'tolerance')}", "",
        "## Reinforcement bar response", "",
        "| Bar ID | x (mm) | y (mm) | Strain | Steel stress (N/mm²) |",
        "|---|---:|---:|---:|---:|"
    ]
    bars = report.get("reinforcement_bar_results", [])
    if not bars:
        raise RCSectionEquilibriumReportError("Converged equilibrium result has no reinforcement bar results")
    for bar in bars:
        lines.append(f"| {bar.get('bar_id')} | {_fmt(bar.get('x_from_left_mm'), 'bar x')} | {_fmt(bar.get('y_from_bottom_mm'), 'bar y')} | {_fmt(bar.get('strain'), 'bar strain')} | {_fmt(bar.get('steel_stress_n_per_mm2'), 'bar stress')} |")
    history = report.get("iteration_history", [])
    if not history:
        raise RCSectionEquilibriumReportError("Converged equilibrium result has no iteration history")
    lines.extend(["", "## Iteration history", "",
                  "| Iteration | epsilon_0 | kappa_x (1/mm) | kappa_y (1/mm) | Scaled residual norm |",
                  "|---:|---:|---:|---:|---:|"])
    for item in history:
        lines.append(f"| {item.get('iteration')} | {_fmt(item.get('epsilon_0'), 'iteration epsilon')} | {_fmt(item.get('curvature_x_per_mm'), 'iteration kappa x')} | {_fmt(item.get('curvature_y_per_mm'), 'iteration kappa y')} | {_fmt(item.get('scaled_residual_norm'), 'iteration residual')} |")
    lines.extend(["", "## Engineering limitations", "",
        "- This is a converged material-section equilibrium solution only, not a code resistance or column design check.",
        "- Supplied stress-strain curve endpoints are not automatically code ultimate strain limits or design resistance criteria.",
        "- No BS/Eurocode partial factors, National Annex rules, slenderness, second-order effects, buckling, shear, links/ties, confinement, anchorage or laps are checked.",
        "- A converged equilibrium state does not prove the column is adequate or approve construction.", ""])
    return "\n".join(lines)
