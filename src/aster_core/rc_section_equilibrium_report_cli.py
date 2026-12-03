"""CLI for rendering an RC section action-equilibrium calculation book."""
from __future__ import annotations
import argparse, json
from pathlib import Path
from .rc_section_equilibrium_report import RCSectionEquilibriumReportError, render_rc_section_equilibrium_report

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render a calculation book from a converged ASTER RC section equilibrium result.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("build/rc-section-equilibrium.md"))
    args = parser.parse_args(argv)
    try:
        report = json.loads(args.input.read_text(encoding="utf-8"))
        markdown = render_rc_section_equilibrium_report(report)
    except (OSError, json.JSONDecodeError, RCSectionEquilibriumReportError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(markdown, encoding="utf-8")
    print(json.dumps({"status": "rc_section_equilibrium_book_written", "output": str(args.output), "characters": len(markdown)}, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
