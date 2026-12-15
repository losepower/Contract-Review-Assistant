"""Build a local English annotation pilot without modifying gold labels or B0 runs."""
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from contract_review.documents import load_json, save_json
from contract_review.evaluation import text_key

PILOT_IDS = ["08ff77afee05", "003dad31b238", "02c103718431", "02b6afb6c1ee", "0029a30d7dda"]
PURPOSES = [
    "Clear renewal and nonrenewal notice; jurisdiction outside the allowlist.",
    "B0 selects a wrong duration; distinguish the initial term, renewal length, and a notice window.",
    "Short agreement with no CUAD renewal annotations; inspect the contract before declaring absence.",
    "Supply agreement: distinguish the governing law from unrelated jurisdictions and termination language.",
    "Multiple governing-law jurisdictions and an unrelated reference to permit renewal.",
]


def build():
    manifest = load_json(ROOT / "data/manifest.json")
    records = {r["contract_id"]: r for r in manifest["records"] if r["split"] == "dev"}
    gold = [json.loads(s) for s in (ROOT / "data/gold/dev.jsonl").read_text(encoding="utf-8").splitlines()]
    contracts = []
    for cid, purpose in zip(PILOT_IDS, PURPOSES):
        record = records[cid]
        document = load_json(ROOT / "data/processed" / f"{cid}.json")
        baseline = load_json(ROOT / "runs/B0-dev/reports" / f"{cid}.json")
        cases = []
        for case in (r for r in gold if r["contract_id"] == cid):
            matched = [p["page"] for p in document["pages"] if any(text_key(s) in text_key(p["text"]) for s in case["gold_spans"])]
            finding = next(f for f in baseline["findings"] if f["category"] == case["category"])
            cases.append({"case_id": case["case_id"], "category": case["category"],
                          "reference_spans": case["gold_spans"], "reference_value": case["reference_attribute_text"],
                          "reference_page_matches": matched,
                          "page_match_method": "Normalized complete-span containment on one physical PDF page; navigation aid, not a human verification.",
                          "baseline": finding})
        contracts.append({"contract_id": cid, "title": record["title"], "pdf_sha256": record["pdf_sha256"],
                          "pdf_url": "../" + record["pdf"], "page_count": len(document["pages"]),
                          "purpose": purpose, "cases": cases})
    data = {"pilot_version": "0.1", "policy_version": load_json(ROOT / "config/policy.json")["version"],
            "provenance": "Development pilot. CUAD expert references and B0 predictions are supplied as aids. Human annotations start blank.",
            "contracts": contracts}
    output = ROOT / "review"
    output.mkdir(exist_ok=True)
    save_json(output / "pilot-reference.json", data)
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    template = (ROOT / "scripts/pilot_template.html").read_text(encoding="utf-8")
    (output / "pilot.html").write_text(template.replace("__PILOT_DATA__", payload), encoding="utf-8")
    print(json.dumps({"contracts": len(contracts), "cases": sum(len(c["cases"]) for c in contracts),
                      "reference_pages": {c["contract_id"]: sorted({p for r in c["cases"] for p in r["reference_page_matches"]}) for c in contracts}}, indent=2))


if __name__ == "__main__":
    build()
