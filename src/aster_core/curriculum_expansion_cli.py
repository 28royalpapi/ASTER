"""CLI for curriculum audit and structured student lesson export."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from .curriculum_expansion import (
    audit_curriculum_expansion, build_student_lesson, load_curriculum_sources,
    write_student_lesson, _read, FOUNDATIONAL_BANK_PATH, STRUCTURAL_CASES_PATH
)


def audit_main() -> int:
    parser = argparse.ArgumentParser(description="Audit ASTER's 500k curriculum and example specification")
    parser.add_argument("--master")
    parser.add_argument("--teaching-path")
    parser.add_argument("--expansion")
    parser.add_argument("--foundational-bank", default=str(FOUNDATIONAL_BANK_PATH))
    parser.add_argument("--structural-cases", default=str(STRUCTURAL_CASES_PATH))
    parser.add_argument("--output")
    args = parser.parse_args()
    master, teaching, expansion = load_curriculum_sources(
        master_path=args.master or __import__("aster_core.curriculum_expansion", fromlist=["MASTER_PATH"]).MASTER_PATH,
        teaching_path=args.teaching_path or __import__("aster_core.curriculum_expansion", fromlist=["TEACHING_PATH"]).TEACHING_PATH,
        expansion_path=args.expansion or __import__("aster_core.curriculum_expansion", fromlist=["EXPANSION_PATH"]).EXPANSION_PATH)
    audit = audit_curriculum_expansion(
        master, teaching, expansion,
        foundational_bank=_read(args.foundational_bank),
        structural_cases=_read(args.structural_cases))
    payload = audit.to_dict()
    output = json.dumps(payload, indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).expanduser().resolve().write_text(output + "\n", encoding="utf-8")
    print(output)
    return 0 if audit.specification_valid else 2


def lesson_main() -> int:
    parser = argparse.ArgumentParser(description="Compile a topic-linked ASTER student lesson package")
    parser.add_argument("--lesson-id", required=True)
    parser.add_argument("--master")
    parser.add_argument("--teaching-path")
    parser.add_argument("--expansion")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    master, teaching, expansion = load_curriculum_sources(
        master_path=args.master or __import__("aster_core.curriculum_expansion", fromlist=["MASTER_PATH"]).MASTER_PATH,
        teaching_path=args.teaching_path or __import__("aster_core.curriculum_expansion", fromlist=["TEACHING_PATH"]).TEACHING_PATH,
        expansion_path=args.expansion or __import__("aster_core.curriculum_expansion", fromlist=["EXPANSION_PATH"]).EXPANSION_PATH)
    package = build_student_lesson(lesson_id=args.lesson_id, master=master, teaching=teaching, expansion=expansion)
    target = write_student_lesson(package, args.output)
    print(json.dumps({
        "output": str(target), "lesson_id": args.lesson_id,
        "linked_topics": len(package["topics"]),
        "code_gate": package["code_gate"]["status"],
        "example_status": package["worked_example_contract"]["status"],
        "training_status": package["training_status"]
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(lesson_main())
