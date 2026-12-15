"""Run from the project directory: python -m contract_review --help."""
import argparse
import json
from pathlib import Path

from .baseline import review_pdf
from .dataset import prepare, validate_data
from .documents import load_json, save_json
from .evaluation import evaluate
from .schema import ReviewReport


def main():
    parser = argparse.ArgumentParser(description="Contract Review Assistant - data, review and reproducible evaluation")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare", help="Download/verify CUAD and prepare fixed dev/reserved splits")
    p.add_argument("--full-archive", type=Path)
    p.add_argument("--split-archive", type=Path)
    sub.add_parser("check-data", help="Verify document hashes and split separation")
    sub.add_parser("eval", help="Evaluate B0 on the development set only")
    p = sub.add_parser("review", help="Review one PDF; no gold labels are used")
    p.add_argument("pdf", type=Path)
    p.add_argument("--output", type=Path, default=Path("runs/single-review.json"))
    sub.add_parser("schema", help="Write report JSON Schema")
    p = sub.add_parser("compare-v1", help="Audit an imported V1 batch and compare it with frozen B0 development results")
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--input-dir", type=Path)
    p.add_argument("--output", type=Path)
    sub.add_parser("reproduce", help="Offline B0 rerun plus development/reserved/judge/security trace replay")
    p = sub.add_parser("document-metadata", help="Build a source-grounded companion section index without changing frozen inference")
    p.add_argument("--output", type=Path)
    p = sub.add_parser("compare-v2", help="Audit frozen V2 calls with offline replay and compare B0/V1/V2 on identical development cases")
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--input-dir", type=Path)
    p.add_argument("--output", type=Path)
    p = sub.add_parser("compare-v21", help="Audit the V2.1 correction with offline replay and compare all four frozen development versions")
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--input-dir", type=Path)
    p.add_argument("--output", type=Path)
    p = sub.add_parser("audit-judge", help="Audit controlled synthetic judge replies and recalculate agreement")
    p.add_argument("--result", type=Path, required=True)
    p.add_argument("--input-dir", type=Path)
    p.add_argument("--output", type=Path)
    p = sub.add_parser("audit-security", help="Audit paired attack/clean responses and recompute guard-ablation outcomes")
    p.add_argument("--result", type=Path, required=True)
    p.add_argument("--input-dir", type=Path)
    p.add_argument("--output", type=Path)
    p = sub.add_parser("audit-reserved", help="Audit frozen reserved traces and compare B0/V1/V2.1 on the same expert-labeled cases")
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--input-dir", type=Path)
    p.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    if args.command == "prepare":
        result = prepare(root, args.full_archive, args.split_archive)
    elif args.command == "check-data":
        result = validate_data(root)
    elif args.command == "eval":
        result = evaluate(root)
    elif args.command == "review":
        report, _, _ = review_pdf(args.pdf, load_json(root / "config/policy.json"))
        save_json(args.output, report.model_dump(mode="json"))
        result = {"output": str(args.output), "recommendation": report.recommendation}
    elif args.command == "compare-v1":
        from .compare import compare_v1
        result = compare_v1(root, args.archive, args.input_dir, args.output)
    elif args.command == "compare-v2":
        from .compare_v2 import compare_v2
        result = compare_v2(root, args.archive, args.input_dir, args.output)
    elif args.command == "compare-v21":
        from .compare_v2 import compare_v2
        result = compare_v2(root, args.archive, args.input_dir, args.output, prompt_version='v2.1')
    elif args.command == "audit-judge":
        from .judge_audit import audit_judge
        result = audit_judge(root, args.result, args.input_dir, args.output)
    elif args.command == "audit-security":
        from .security_audit import audit_security
        result = audit_security(root, args.result, args.input_dir, args.output)
    elif args.command == "audit-reserved":
        from .reserved_audit import audit_reserved
        result = audit_reserved(root, args.archive, args.input_dir, args.output)
    elif args.command == "reproduce":
        from .reproduce import reproduce
        result = reproduce(root)
    elif args.command == "document-metadata":
        from .document_metadata import build_metadata_index
        result = build_metadata_index(root,args.output)
    else:
        save_json(root / "config/report.schema.json", ReviewReport.model_json_schema())
        result = {"schema": "config/report.schema.json"}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
