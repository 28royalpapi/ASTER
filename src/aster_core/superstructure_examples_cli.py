"""Generate and audit the first 50,000 ASTER superstructure teaching cases."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from .superstructure_examples import audit_jsonl, write_jsonl


def main() -> int:
    parser=argparse.ArgumentParser(description="Generate 10,000 deterministic educational examples for each of five superstructure topics")
    parser.add_argument("--output",required=True,help="Output JSONL path")
    parser.add_argument("--per-topic",type=int,default=10000)
    parser.add_argument("--seed",type=int,default=20261204)
    parser.add_argument("--audit-output",help="Optional JSON audit report path")
    args=parser.parse_args()
    result=write_jsonl(output_path=args.output,per_topic=args.per_topic,seed=args.seed)
    audit=audit_jsonl(args.output,expected_per_topic=args.per_topic)
    report={**result,"audit":audit}
    if args.audit_output:
        destination=Path(args.audit_output).expanduser().resolve()
        destination.parent.mkdir(parents=True,exist_ok=True)
        destination.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
        report["audit_output"]=str(destination)
    print(json.dumps(report,indent=2,ensure_ascii=False))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
