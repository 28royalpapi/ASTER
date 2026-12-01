"""Export the unpriced ASTER quantity take-off from a building workflow JSON."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any, Sequence


def _rows(report: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in report.get("lines", []):
        rows.append({
            "record_type": "boq_work_item",
            "item_id": line["item_id"],
            "work_section": line["work_section"],
            "description": line["description"],
            "quantity": line["quantity"],
            "unit": line["unit"],
            "procurement_quantity": "",
            "procurement_unit": "",
            "evidence_status": line["evidence_status"],
            "measurement_basis": line["measurement_basis"],
            "source_ids": ";".join(line.get("source_element_ids", [])),
        })
    for item in report.get("materials", []):
        rows.append({
            "record_type": "material_requirement",
            "item_id": item["material_id"],
            "work_section": "Materials",
            "description": item["description"],
            "quantity": item["quantity"],
            "unit": item["unit"],
            "procurement_quantity": item["procurement_quantity"],
            "procurement_unit": item["procurement_unit"],
            "evidence_status": item["evidence_status"],
            "measurement_basis": item["basis"],
            "source_ids": ";".join(item.get("source_item_ids", [])),
        })
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export ASTER's unpriced BOQ and material requirements from aster-build JSON."
    )
    parser.add_argument("--workflow", type=Path, required=True, help="JSON output from aster-build")
    parser.add_argument("--output", type=Path, required=True, help="Output .json or .csv file")
    parser.add_argument("--format", choices=("json", "csv"), help="Optional output format; otherwise inferred from extension")
    args = parser.parse_args(argv)

    try:
        workflow = json.loads(args.workflow.read_text(encoding="utf-8"))
        if not isinstance(workflow, dict):
            raise ValueError("Workflow JSON root must be an object")
        report = workflow.get("quantity_takeoff")
        if not isinstance(report, dict):
            raise ValueError("Workflow contains no quantity_takeoff report; add quantity_takeoff inputs to the project config")
        output_format = args.format or args.output.suffix.lower().lstrip(".")
        if output_format not in {"json", "csv"}:
            raise ValueError("Output format must be JSON or CSV")
        destination = args.output.expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        if output_format == "json":
            destination.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        else:
            rows = _rows(report)
            fieldnames = [
                "record_type", "item_id", "work_section", "description",
                "quantity", "unit", "procurement_quantity", "procurement_unit",
                "evidence_status", "measurement_basis", "source_ids",
            ]
            with destination.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(rows)
        print(json.dumps({
            "status": report.get("status"),
            "output": str(destination),
            "boq_lines": len(report.get("lines", [])),
            "material_rows": len(report.get("materials", [])),
            "prices_included": bool(report.get("prices_included", False)),
        }, indent=2))
        return 0
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
