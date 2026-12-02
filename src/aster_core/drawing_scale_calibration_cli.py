"""CLI to calibrate PDF vector coordinates to millimetres using a verified dimension."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .drawing_scale_calibration import DrawingCalibrationError, calibrate_pdf_vector_sidecar


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Calibrate one PDF vector sidecar using a verified plan dimension and independent control points."
    )
    parser.add_argument("--sidecar", type=Path, required=True)
    parser.add_argument("--calibration", type=Path, required=True, help="JSON with two point correspondences and control points.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        calibration = json.loads(args.calibration.read_text(encoding="utf-8"))
        if not isinstance(calibration, dict):
            raise DrawingCalibrationError("Calibration JSON root must be an object")
        result = calibrate_pdf_vector_sidecar(args.sidecar, calibration, args.output)
    except (OSError, json.JSONDecodeError, DrawingCalibrationError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "status": result["status"],
        "scale_mm_per_pdf_point": result["scale_mm_per_pdf_point"],
        "rotation_degrees": result["rotation_degrees"],
        "control_point_count": result["control_point_count"],
        "maximum_control_residual_mm": result["maximum_control_residual_mm"],
        "design_use_status": result["design_use_status"],
        "output": str(args.output),
    }, indent=2))
    return 0 if result["status"] != "calibration_rejected_control_residual" else 2


if __name__ == "__main__":
    raise SystemExit(main())
