"""Export ASTER's unpriced BOQ and Gantt-linked material allocations."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any, Sequence


CSV_FIELDS = [
    "record_type", "item_id", "work_section", "description",
    "quantity", "unit", "procurement_quantity", "procurement_unit",
    "evidence_status", "measurement_basis", "source_ids",
    "activity_id", "allocation_fraction", "link_basis", "quantity_scope",
]


def _blank_row(record_type: str) -> dict[str, Any]:
    return {field: "" for field in CSV_FIELDS} | {"record_type": record_type}


def _rows(
    report: dict[str, Any],
    activity_links: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in report.get("lines", []):
        allocations = line.get("activity_allocations", [])
        row = _blank_row("boq_work_item")
        row.update({
            "item_id": line["item_id"],
            "work_section": line["work_section"],
            "description": line["description"],
            "quantity": line["quantity"],
            "unit": line["unit"],
            "evidence_status": line["evidence_status"],
            "measurement_basis": line["measurement_basis"],
            "source_ids": ";".join(line.get("source_element_ids", [])),
            "activity_id": ";".join(
                item.get("activity_id", "") for item in allocations
            ),
            "allocation_fraction": ";".join(
                str(item.get("fraction", "")) for item in allocations
            ),
        })
        rows.append(row)

    for item in report.get("materials", []):
        row = _blank_row("material_requirement")
        row.update({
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
        rows.append(row)

    for link in activity_links or []:
        event_id = link.get("activity_id", "")
        for item in link.get("allocated_boq_quantities", []):
            row = _blank_row("gantt_boq_allocation")
            row.update({
                "item_id": item.get("item_id", ""),
                "work_section": "Gantt allocation",
                "description": f"Allocated BOQ quantity for {event_id}",
                "quantity": item.get("quantity", ""),
                "unit": item.get("unit", ""),
                "measurement_basis": item.get("basis", ""),
                "activity_id": event_id,
                "allocation_fraction": item.get("fraction", ""),
                "link_basis": link.get("link_basis", ""),
                "quantity_scope": link.get("quantity_scope", ""),
            })
            rows.append(row)

        for item in link.get("allocated_material_quantities", []):
            row = _blank_row("gantt_material_allocation")
            row.update({
                "item_id": item.get("material_id", ""),
                "work_section": "Gantt material allocation",
                "description": item.get("description", ""),
                "quantity": item.get("quantity", ""),
                "unit": item.get("unit", ""),
                "procurement_quantity": item.get("procurement_quantity", ""),
                "procurement_unit": item.get("procurement_unit", ""),
                "measurement_basis": item.get("basis", ""),
                "activity_id": event_id,
                "link_basis": link.get("link_basis", ""),
                "quantity_scope": link.get("quantity_scope", ""),
            })
            rows.append(row)

        # When no explicit allocation exists, emit reference rows without a
        # numeric quantity so project totals are not repeated as consumption.
        if not link.get("allocated_boq_quantities") and not link.get("allocated_material_quantities"):
            for item_id in link.get("boq_item_ids", []):
                row = _blank_row("gantt_boq_reference")
                row.update({
                    "item_id": item_id,
                    "work_section": "Gantt reference",
                    "description": f"Project-total BOQ reference for {event_id}",
                    "activity_id": event_id,
                    "link_basis": link.get("link_basis", ""),
                    "quantity_scope": link.get("quantity_scope", ""),
                })
                rows.append(row)
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export ASTER's unpriced BOQ and Gantt-linked material allocations from aster-build JSON."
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
        activity_links = workflow.get("activity_material_links", [])
        if not isinstance(activity_links, list):
            raise ValueError("activity_material_links must be a JSON array")
        output_format = args.format or args.output.suffix.lower().lstrip(".")
        if output_format not in {"json", "csv"}:
            raise ValueError("Output format must be JSON or CSV")
        destination = args.output.expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        if output_format == "json":
            payload = {
                "quantity_takeoff": report,
                "activity_material_links": activity_links,
            }
            destination.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        else:
            rows = _rows(report, activity_links)
            with destination.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
                writer.writeheader()
                writer.writerows(rows)
        print(json.dumps({
            "status": report.get("status"),
            "output": str(destination),
            "boq_lines": len(report.get("lines", [])),
            "material_rows": len(report.get("materials", [])),
            "activity_links": len(activity_links),
            "prices_included": bool(report.get("prices_included", False)),
        }, indent=2))
        return 0
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
