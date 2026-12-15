"""Development diagnostics only. Risk/attribute accuracy awaits human policy labels."""
import csv
import hashlib
import html
import json
import platform
import statistics
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

from .baseline import review_pdf
from .dataset import validate_data
from .documents import load_json, save_json
from .retrieval import tokens
from .schema import CATEGORIES, ReviewReport


def text_key(text: str) -> str:
    # The exact comparison ignores whitespace, punctuation and case, but not words.
    return " ".join(tokens(text))


def token_f1(prediction: str, gold: str) -> float:
    p, g = Counter(tokens(prediction)), Counter(tokens(gold))
    common = sum((p & g).values())
    return 2 * common / (sum(p.values()) + sum(g.values())) if p and g else float(not p and not g)


def score_case(finding: dict, retrieved: list[dict], gold: dict) -> dict:
    spans = gold["gold_spans"]
    predicted = bool(finding["evidence"])
    quote = " ".join(e["quote"] for e in finding["evidence"])
    # Candidate detection is distinct from successful attribute extraction.
    containment = any(text_key(s) and any(text_key(s) in text_key(c["text"]) for c in retrieved) for s in spans)
    return {"case_id": gold["case_id"], "contract_id": gold["contract_id"], "category": gold["category"],
            "gold_answerable": gold["is_answerable"], "candidate_detected": predicted,
            "presence_correct": predicted == gold["is_answerable"],
            "normalized_gold_span_contained_at_5": bool(containment) if spans else None,
            "best_span_token_f1": max((token_f1(quote, s) for s in spans), default=float(not predicted)),
            "status": finding["status"], "policy_status": finding["policy_status"],
            "citation_pages": [e["page"] for e in finding["evidence"] if "page" in e],
            "quote": quote, "gold_spans": spans,
            "reference_attribute_text": gold["reference_attribute_text"],
            "retrieved_chunk_ids": [c["chunk_id"] for c in retrieved], "error": ""}


def aggregate(rows: list[dict]) -> dict:
    positives = [r for r in rows if r["gold_answerable"]]
    negatives = [r for r in rows if not r["gold_answerable"]]
    tp = sum(r["candidate_detected"] for r in positives)
    fp = sum(r["candidate_detected"] for r in negatives)
    return {"cases": len(rows), "answerable": len(positives), "unanswerable": len(negatives),
            "candidate_presence_accuracy": sum(r["presence_correct"] for r in rows) / len(rows) if rows else None,
            "candidate_precision": tp / (tp + fp) if tp + fp else None,
            "candidate_recall": tp / len(positives) if positives else None,
            "correct_no_candidate_rate": sum(not r["candidate_detected"] and not r["error"] for r in negatives) / len(negatives) if negatives else None,
            "normalized_gold_span_containment_at_5": sum(bool(r["normalized_gold_span_contained_at_5"]) for r in positives) / len(positives) if positives else None,
            "mean_best_span_token_f1_answerable": statistics.mean(r["best_span_token_f1"] for r in positives) if positives else None,
            "processing_errors": sum(bool(r["error"]) for r in rows)}


def evaluate(root: Path, split_name: str = "dev") -> dict:
    if split_name != "dev":
        raise ValueError("Milestone 1 only runs on dev. Reserved evaluation remains untouched.")
    validation = validate_data(root)
    manifest = load_json(root / "data/manifest.json")
    policy = load_json(root / "config/policy.json")
    gold_path = root / "data/gold/dev.jsonl"
    gold = {r["case_id"]: r for r in map(json.loads, gold_path.read_text(encoding="utf-8").splitlines())}
    output = root / "runs/B0-dev"
    output.mkdir(parents=True, exist_ok=True)
    rows, traces, reports, parsing = [], [], [], []
    start = time.perf_counter()
    records = [r for r in manifest["records"] if r["split"] == split_name]
    for i, record in enumerate(records, 1):
        contract_id = record["contract_id"]
        print(f"[{i}/{len(records)}] B0 {contract_id}", flush=True)
        case_ids = [f"{contract_id}:{c}" for c in CATEGORIES]
        try:
            report, retrieved, document = review_pdf(root / record["pdf"], policy, contract_id)
            serialized = report.model_dump(mode="json")
            # Re-read through the same schema that consumers receive.
            ReviewReport.model_validate_json(report.model_dump_json())
            save_json(output / "reports" / f"{contract_id}.json", serialized)
            save_json(root / "data/processed" / f"{contract_id}.json", document)
            reports.append(serialized)
            page_text = " ".join(p["text"] for p in document["pages"])
            page_key = text_key(page_text)
            for finding in serialized["findings"]:
                case_id = f"{contract_id}:{finding['category']}"
                row = score_case(finding, retrieved[finding["category"]], gold[case_id])
                row["contract_title"] = record["title"]
                rows.append(row)
            parsing.append({"contract_id": contract_id, "page_count": len(document["pages"]),
                            "empty_pages": [p["page"] for p in document["pages"] if not p["text"]],
                            "characters": len(page_text),
                            "reference_spans": sum(len(gold[c]["gold_spans"]) for c in case_ids),
                            "reference_spans_found_in_pdf_text": sum(text_key(s) in page_key for c in case_ids for s in gold[c]["gold_spans"]),
                            "error": ""})
            traces.append({"contract_id": contract_id, "version": "B0", "document_sha256": report.document_sha256,
                           "latency_s": report.latency_s, "model_calls": 0, "model_cost_usd": 0.0})
        except Exception as exc:
            # Keep all selected contracts/categories in metrics, including failed parses.
            error = f"{type(exc).__name__}: {exc}"
            for case_id in case_ids:
                case = gold[case_id]
                rows.append({"case_id": case_id, "contract_id": contract_id, "category": case["category"],
                             "gold_answerable": case["is_answerable"], "candidate_detected": False,
                             "presence_correct": False, "normalized_gold_span_contained_at_5": False if case["is_answerable"] else None,
                             "best_span_token_f1": 0.0, "status": "parse_error", "policy_status": "unknown", "quote": "",
                             "gold_spans": case["gold_spans"], "reference_attribute_text": case["reference_attribute_text"],
                             "retrieved_chunk_ids": [], "error": error})
            parsing.append({"contract_id": contract_id, "error": error})
            traces.append({"contract_id": contract_id, "version": "B0", "error": error, "model_calls": 0})
    citations = [e for r in reports for f in r["findings"] for e in f["evidence"]]
    latencies = sorted(r["latency_s"] for r in reports)
    summary = {"milestone": "1: PDF + B0, not the final course deliverable", "version": "B0", "split": "dev",
               "created_at": datetime.now(timezone.utc).isoformat(), "validation": validation,
               "contracts_selected": len(records), "contracts_completed": len(reports),
               "manual_review_contracts": sum(r["recommendation"] == "manual_review" for r in reports),
               "fully_resolved_contracts": sum(r["review_status"] == "complete_within_scope" for r in reports),
               "schema_valid_reports_over_selected": len(reports) / len(records),
               "citation_literal_match_rate": sum(e["citation_verified"] for e in citations) / len(citations) if citations else None,
               "citation_count": len(citations), "overall": aggregate(rows),
               "by_category": {c: aggregate([r for r in rows if r["category"] == c]) for c in CATEGORIES},
               "latency_p50_s": statistics.median(latencies) if latencies else None,
               "latency_p95_s": latencies[max(0, __import__('math').ceil(.95 * len(latencies)) - 1)] if latencies else None,
               "wall_time_s": time.perf_counter() - start, "model_calls": 0, "model_cost_usd": 0,
               "run_manifest": {"python": sys.version, "platform": platform.platform(),
                   "dependencies": {p: version(p) for p in ("pypdf", "pydantic")},
                   "gold_sha256": hashlib.sha256(gold_path.read_bytes()).hexdigest(),
                   "policy_sha256": hashlib.sha256((root / "config/policy.json").read_bytes()).hexdigest(),
                   "source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((root / "contract_review").glob("*.py"))}},
               "not_yet_evaluated": ["Attribute accuracy", "Company-policy flags against human gold", "V1 and V2", "LLM judge", "Security before/after"],
               "notes": ["Development results, not heldout claims. No model was called.",
                   "Containment@5 means any normalized expert span is a substring of a retrieved chunk; it is not gold-page Recall@5.",
                   "Literal citation validity does not imply semantic support.",
                   "CUAD clause labels are expert references; our company-policy labels still require human annotation.",
                   "All failures remain in the denominator. Empty metric denominators are null."]}
    save_json(output / "summary.json", summary)
    save_json(output / "parsing-audit.json", parsing)
    (output / "predictions.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    (output / "traces.jsonl").write_text("".join(json.dumps(r) + "\n" for r in traces), encoding="utf-8")
    with (output / "error-analysis.csv").open("w", encoding="utf-8-sig", newline="") as out:
        fields = ["case_id", "category", "gold_answerable", "candidate_detected", "presence_correct", "status", "quote", "gold_spans", "error"]
        writer = csv.DictWriter(out, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    write_html(output / "report.html", summary, rows)
    return summary


def write_html(path: Path, summary: dict, rows: list[dict]):
    esc = lambda x: html.escape(str(x))
    pct = lambda x: "N/A" if x is None else f"{x:.1%}"
    table = "".join(f"<tr><td>{esc(c)}</td><td>{m['cases']}</td><td>{pct(m['candidate_presence_accuracy'])}</td>"
                    f"<td>{pct(m['normalized_gold_span_containment_at_5'])}</td><td>{pct(m['mean_best_span_token_f1_answerable'])}</td></tr>"
                    for c, m in summary["by_category"].items())
    examples = "".join(f"<details><summary>{esc(r['case_id'])} | {esc(r['status'])}</summary>"
                       f"<p>Contract: {esc(r.get('contract_title', r['contract_id']))}</p>"
                       f"<p><a href='../../data/raw/{esc(r['contract_id'])}.pdf#page={next(iter(r.get('citation_pages', [])), 1)}'>Open contract PDF</a> | Cited physical page numbers: {esc(r.get('citation_pages', []))}</p>"
                       f"<p>Predicted evidence: {esc(r['quote'] or 'Not found')}</p><p>Reference annotations: {esc(r['gold_spans'])}</p>"
                       f"<p>Processing error: {esc(r['error'] or 'None')}</p></details>" for r in rows)
    path.write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Contract Review Assistant: Milestone 1 Results</title><style>body{{font:16px/1.7 'Segoe UI',Arial,sans-serif;max-width:1080px;margin:40px auto;padding:0 24px;color:#172b42;background:#f7f9fc}}h1{{line-height:1.3}}table{{border-collapse:collapse;background:white;width:100%}}th,td{{text-align:left;padding:12px;border:1px solid #ccd7e2}}.note,details{{padding:16px;background:white;border:1px solid #ccd7e2;border-radius:8px;margin:12px 0}}summary{{cursor:pointer}}p{{overflow-wrap:anywhere}}</style>
<h1>Contract Review Assistant: B0 Development Results</h1><div class="note"><b>Milestone 1 only. The course project is still in progress.</b><br>
This run reads actual contract PDFs and makes no LLM calls. V1, V2, human company-policy labels and security experiments are pending.</div>
<p>Development set: {summary['contracts_selected']} contracts and {len(rows)} review cases. Successfully processed: {summary['contracts_completed']} contracts. The reserved test set has not been evaluated.</p>
<p><b>All three checks resolved: {summary['fully_resolved_contracts']} contracts. Human review required: {summary['manual_review_contracts']} contracts.</b> These counts measure coverage, not decision correctness.</p>
<table><tr><th>Category</th><th>Cases</th><th>Candidate-presence accuracy</th><th>Gold-span containment@5</th><th>Mean span token F1 on answerable cases</th></tr>{table}</table>
<p>Containment@5 checks whether the top five chunks fully contain at least one normalized reference span. It is not gold-page Recall@5. Reference spans come from CUAD expert annotations.</p>
<p>Literal citation match rate: {pct(summary['citation_literal_match_rate'])} ({summary['citation_count']} citations). This checks text existence only; it does not establish extraction correctness or semantic support.</p>
<p>Median B0 latency per contract: {summary['latency_p50_s'] or 0:.3f} seconds. Model-call cost: USD 0.</p>
<h2>Case-by-case inspection</h2><p>Expand a case to compare predicted evidence with reference annotations for human review and error analysis.</p>{examples}
<p>Data source: <a href="https://zenodo.org/records/4595826">The Atticus Project | CUAD v1 | CC BY 4.0</a>. Company review rules are fictional preferences defined for this experiment.</p></html>""", encoding="utf-8")
