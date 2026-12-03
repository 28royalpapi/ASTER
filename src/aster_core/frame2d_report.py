"""Human-readable calculation book for ASTER's linear-elastic Frame2D solver."""
from __future__ import annotations
import json, math
from pathlib import Path
from typing import Any, Mapping

class FrameReportError(ValueError):
    pass

def _fmt(value: Any, field: str = "value") -> str:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise FrameReportError(f"{field} must be numeric") from exc
    if not math.isfinite(number):
        raise FrameReportError(f"{field} must be finite")
    return f"{number:,.8g}"

def _validate(report: Mapping[str, Any]) -> None:
    if report.get("status") != "analysis_complete":
        raise FrameReportError("Only a complete Frame2D analysis result can be reported")
    use = str(report.get("engineering_use_status", "")).lower()
    if "analysis_only" not in use or "approved_for_construction" in use:
        raise FrameReportError("Frame calculation book is analysis-only; approval/design claims are rejected")
    if not isinstance(report.get("load_cases"), list) or not report["load_cases"]:
        raise FrameReportError("Analysis report has no load-case results")
    if not isinstance(report.get("input_summary"), Mapping):
        raise FrameReportError("Analysis report is missing input_summary")

def render_frame2d_calculation_book(report: Mapping[str, Any]) -> str:
    _validate(report)
    lines = [
        "# ASTER Frame2D Calculation Book", "",
        f"- Project: {report.get('project_id', 'unspecified')}",
        f"- Model: {report.get('model_id', 'unspecified')}",
        f"- Solver: {report.get('solver_id', 'unspecified')}",
        f"- Method: {report.get('analysis_method', 'unspecified')}",
        "- Status: complete linear-elastic 2D plane-frame analysis",
        "- Engineering use: analysis only; not a code design or construction approval", "",
        "## Model summary", ""
    ]
    for key, value in report["input_summary"].items():
        lines.append(f"- {key.replace('_', ' ').title()}: {value}")
    lines.extend(["", "## Member stiffness calculations", ""])
    found_trace = False
    for case in report["load_cases"]:
        trace = case.get("calculation_trace", {})
        members = trace.get("member_calculations", []) if isinstance(trace, Mapping) else []
        if not members:
            continue
        found_trace = True
        lines.extend([f"### Load case {case.get('load_case_id', 'unknown')}", ""])
        for member in members:
            terms = member.get("stiffness_term_substitutions", {})
            lines.extend([
                f"#### Member {member.get('member_id', 'unknown')}", "",
                f"- Nodes: {member.get('start_node')} to {member.get('end_node')}",
                f"- Length: {_fmt(member.get('length_mm'), 'length_mm')} mm",
                f"- E: {_fmt(member.get('elastic_modulus_n_per_mm2'), 'E')} N/mm²",
                f"- A: {_fmt(member.get('area_mm2'), 'A')} mm²",
                f"- I: {_fmt(member.get('inertia_mm4'), 'I')} mm⁴", "",
                "| Stiffness term | Substitution result |", "|---|---:|",
                f"| EA/L | {_fmt(terms.get('EA_over_L_n_per_mm'), 'EA/L')} N/mm |",
                f"| 12EI/L^3 | {_fmt(terms.get('12EI_over_L3_n_per_mm'), '12EI/L3')} N/mm |",
                f"| 6EI/L² | {_fmt(terms.get('6EI_over_L2_n'), '6EI/L2')} N |",
                f"| 4EI/L | {_fmt(terms.get('4EI_over_L_n_mm'), '4EI/L')} N·mm |",
                f"| 2EI/L | {_fmt(terms.get('2EI_over_L_n_mm'), '2EI/L')} N·mm |", "",
                "Equivalent local member load vector [Fx1, Fy1, M1, Fx2, Fy2, M2]:", "",
                ", ".join(_fmt(x) for x in member.get("equivalent_local_load_vector", [])), ""
            ])
    if not found_trace:
        raise FrameReportError("Analysis result has no member stiffness calculation trace")
    lines.extend(["## Support reactions", ""])
    for case in report["load_cases"]:
        lines.extend([f"### Load case {case.get('load_case_id', 'unknown')}", ""])
        reactions = case.get("support_reactions", {})
        if reactions:
            lines.extend(["| Support node | Fx (N) | Fy (N) | Mz (N·mm) |", "|---|---:|---:|---:|"])
            for node_id, values in reactions.items():
                lines.append(f"| {node_id} | {_fmt(values.get('fx_n', 0))} | {_fmt(values.get('fy_n', 0))} | {_fmt(values.get('mz_n_mm', 0))} |")
        else:
            lines.append("No restrained support reactions were recorded.")
        lines.append("")
    lines.extend(["## Member end actions", ""])
    for case in report["load_cases"]:
        lines.extend([f"### Load case {case.get('load_case_id', 'unknown')}", "",
                      "| Member | End | N (N) | V (N) | M (N·mm) |", "|---|---|---:|---:|---:|"])
        for member_id, value in case.get("member_end_actions", {}).items():
            for end in ("start", "end"):
                result = value[end]
                lines.append(f"| {member_id} | {end} | {_fmt(result['n_axial_n'])} | {_fmt(result['v_local_n'])} | {_fmt(result['m_local_n_mm'])} |")
        lines.append("")
    lines.extend(["## Global equilibrium", ""])
    for case in report["load_cases"]:
        eq = case.get("global_equilibrium", {})
        check = case.get("equilibrium_check", {})
        lines.extend([
            f"### Load case {case.get('load_case_id', 'unknown')}", "",
            f"- ΣFx residual: {_fmt(eq.get('residual_fx_n'), 'residual Fx')} N",
            f"- ΣFy residual: {_fmt(eq.get('residual_fy_n'), 'residual Fy')} N",
            f"- ΣMz residual: {_fmt(eq.get('residual_mz_n_mm'), 'residual Mz')} N·mm",
            f"- Residual check: **{check.get('status', 'not recorded')}**", ""
        ])
    combos = report.get("load_combinations", [])
    if combos:
        lines.extend(["## User-supplied linear combinations", ""])
        for combo in combos:
            factors = ", ".join(f"{key} × {_fmt(value)}" for key, value in combo.get("case_factors", {}).items())
            lines.append(f"- {combo.get('combination_id')} — {combo.get('name', '')}: {factors}")
            lines.append(f"  - Basis: {combo.get('combination_basis', 'not stated')}")
            lines.append(f"  - {combo.get('combination_note', 'Linear superposition only.')}")
        lines.append("")
    lines.extend(["## Limitations", ""])
    lines.extend(f"- {item}" for item in report.get("limitations", []))
    lines.extend(["", "**Important:** This calculation book documents numerical analysis only. It does not establish code compliance, member capacity, serviceability, reinforcement adequacy or approval for construction.", ""])
    return "\n".join(lines)

def render_frame2d_calculation_book_file(input_path: str | Path, output_path: str | Path) -> str:
    try:
        report = json.loads(Path(input_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FrameReportError(f"Cannot read Frame2D analysis JSON: {exc}") from exc
    if not isinstance(report, Mapping):
        raise FrameReportError("Frame2D analysis JSON root must be an object")
    markdown = render_frame2d_calculation_book(report)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(markdown, encoding="utf-8")
    return markdown
