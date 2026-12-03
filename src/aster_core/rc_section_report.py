"""Human-readable report for explicit reinforced-concrete section response cases."""
from __future__ import annotations
import json, math
from pathlib import Path
from typing import Any, Mapping

class RCSectionReportError(ValueError):
    pass

def _fmt(value: Any, field: str) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise RCSectionReportError(f"{field} must be numeric") from exc
    if not math.isfinite(number):
        raise RCSectionReportError(f"{field} must be finite")
    return f"{number:,.8g}"

def render_rc_section_report(report: Mapping[str, Any]) -> str:
    if report.get("status") != "section_response_complete" or not report.get("responses"):
        raise RCSectionReportError("Unsupported or incomplete RC section response status")
    use = str(report.get("engineering_use_status", "")).lower()
    if not use.startswith("material_section_response_only_not_a_code_resistance"):
        raise RCSectionReportError("RC section report accepts material-response-only results")
    geometry, materials = report.get("geometry"), report.get("material_profiles")
    if not isinstance(geometry, Mapping) or not isinstance(materials, Mapping):
        raise RCSectionReportError("RC section report is missing geometry or material provenance")
    lines = [
        "# ASTER Reinforced-Concrete Section Response", "",
        f"- Section: {report.get('section_id', 'unspecified')}",
        f"- Solver: {report.get('solver_id', 'unspecified')}",
        f"- Status: {report.get('status')}",
        "- Scope: supplied-material strain-compatibility response only", "",
        "## Section geometry", "",
        f"- Shape: {geometry.get('shape')}",
        f"- Width: {_fmt(geometry.get('width_mm'), 'width_mm')} mm",
        f"- Depth: {_fmt(geometry.get('depth_mm'), 'depth_mm')} mm",
        f"- Gross concrete area: {_fmt(geometry.get('gross_area_mm2'), 'gross_area_mm2')} mm²",
        f"- Explicitly positioned reinforcement bars: {geometry.get('reinforcement_bar_count')}",
        f"- Total supplied steel area: {_fmt(geometry.get('reinforcement_total_area_mm2'), 'reinforcement_total_area_mm2')} mm²", "",
        "## Material source register", "",
        "| Material | Property status | Source reference | Curve points |",
        "|---|---|---|---:|"
    ]
    concrete = materials.get("concrete", {})
    lines.append(f"| Concrete {concrete.get('material_id')} | {concrete.get('property_status')} | {concrete.get('source_reference')} | {concrete.get('stress_strain_point_count')} |")
    for item in materials.get("reinforcement", []):
        lines.append(f"| Steel {item.get('material_id')} | {item.get('property_status')} | {item.get('source_reference')} | {item.get('stress_strain_point_count')} |")
    lines.extend(["", "## Strain-case response", ""])
    for response in report["responses"]:
        strain, resultants = response.get("strain_plane", {}), response.get("resultants", {})
        contributions, integration = response.get("component_contributions", {}), response.get("integration", {})
        lines.extend([
            f"### Case {response.get('case_id')} — {response.get('description', '')}", "",
            f"- Plane strain at centroid, epsilon_0: {_fmt(strain.get('epsilon_0'), 'epsilon_0')}",
            f"- Curvature kappa_x: {_fmt(strain.get('curvature_x_per_mm'), 'kappa_x')} 1/mm",
            f"- Curvature kappa_y: {_fmt(strain.get('curvature_y_per_mm'), 'kappa_y')} 1/mm",
            f"- Strain equation: {strain.get('formula')}",
            f"- Minimum / maximum section strain: {_fmt(strain.get('minimum_section_strain'), 'min strain')} / {_fmt(strain.get('maximum_section_strain'), 'max strain')}", "",
            "| Resultant | Calculated value |", "|---|---:|",
            f"| N (compression positive) | {_fmt(resultants.get('N_compression_positive_n'), 'N')} N |",
            f"| Mx | {_fmt(resultants.get('Mx_n_mm'), 'Mx')} N·mm |",
            f"| My | {_fmt(resultants.get('My_n_mm'), 'My')} N·mm |", "",
            "Component contributions:", ""
        ])
        for key, value in contributions.items():
            lines.append(f"- {key}: {_fmt(value, key)}")
        lines.extend(["", "### Reinforcement bar response", "",
                      "| Bar ID | x (mm) | y (mm) | Area (mm²) | Strain | Steel stress (N/mm²) | Material/source status |",
                      "|---|---:|---:|---:|---:|---:|---|"])
        for bar in response.get("reinforcement_bar_results", []):
            lines.append(f"| {bar.get('bar_id')} | {_fmt(bar.get('x_from_left_mm'), 'bar x')} | {_fmt(bar.get('y_from_bottom_mm'), 'bar y')} | {_fmt(bar.get('area_mm2'), 'bar area')} | {_fmt(bar.get('strain'), 'bar strain')} | {_fmt(bar.get('steel_stress_n_per_mm2'), 'bar stress')} | {bar.get('status')} / {bar.get('source_reference')} |")
        lines.extend(["", f"- Concrete fibre count: {integration.get('concrete_fibre_count')}",
                      f"- Mesh: {integration.get('mesh_nx')} × {integration.get('mesh_ny')}",
                      f"- Fibre area: {_fmt(integration.get('concrete_fibre_area_mm2'), 'fibre area')} mm²", ""])
    lines.extend(["## Limitations", ""])
    lines.extend(f"- {item}" for item in report.get("limitations", []))
    lines.extend(["", "**Important:** This report does not find the strain state, design reinforcement, check column stability or determine code resistance. It reports only the response to explicitly supplied strain states and material curves.", ""])
    return "\n".join(lines)

def render_rc_section_report_file(input_path: str | Path, output_path: str | Path) -> str:
    try:
        report = json.loads(Path(input_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RCSectionReportError(f"Cannot read RC section response JSON: {exc}") from exc
    if not isinstance(report, Mapping):
        raise RCSectionReportError("RC section response JSON root must be an object")
    markdown = render_rc_section_report(report)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(markdown, encoding="utf-8")
    return markdown
