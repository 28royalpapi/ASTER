"""CLI for ASTER's controlled drawing-intelligence example generator."""
from __future__ import annotations

import argparse
import json

from .drawing_intelligence_examples import audit_jsonl, write_jsonl


def main() -> int:
    parser=argparse.ArgumentParser(description="Generate/audit ASTER drawing-intelligence cases")
    parser.add_argument("--output",required=True)
    parser.add_argument("--per-topic",type=int,default=10000)
    parser.add_argument("--seed",type=int,default=20261204)
    parser.add_argument("--audit-output")
    parser.add_argument("--audit-input")
    args=parser.parse_args()
    if args.audit_input:
        report=audit_jsonl(args.audit_input,expected_per_topic=args.per_topic)
        print(json.dumps(report,indent=2,sort_keys=True))
        return 0 if not report["errors"] else 2
    summary=write_jsonl(output_path=args.output,per_topic=args.per_topic,seed=args.seed)
    print(json.dumps(summary,indent=2,sort_keys=True))
    if args.audit_output:
        report=audit_jsonl(args.output,expected_per_topic=args.per_topic)
        with open(args.audit_output,"w",encoding="utf-8") as stream:
            json.dump(report,stream,indent=2,sort_keys=True)
            stream.write("\n")
        if report["errors"]:
            print(json.dumps({"audit_errors":report["errors"]},indent=2))
            return 2
    return 0


if __name__=="__main__":
    raise SystemExit(main())
