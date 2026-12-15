import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from contract_review.baseline import apply_policy, durations, review_document
from contract_review.documents import make_chunks
from contract_review.evaluation import evaluate, score_case
from contract_review.retrieval import BM25
from contract_review.schema import CATEGORIES, Finding, ReviewReport

POLICY = {"version": "test", "allowed_jurisdictions": ["Delaware"],
          "max_renewal_months": 12, "max_nonrenewal_notice_days": 60}


def doc(text):
    return {"document_sha256": "a" * 64, "pages": [{"page": 1, "text": text}]}


class ContractReviewTests(unittest.TestCase):
    def test_supported_review_has_literal_page_citations(self):
        text = ("This agreement is governed by the laws of Delaware. "
                "It automatically renews for one (1) year. "
                "Either party can stop renewal with sixty (60) days prior notice.")
        report, retrieved = review_document(doc(text), "example", "synthetic.pdf", POLICY)
        self.assertEqual(report.recommendation, "no_flag_within_scope")
        for finding in report.findings:
            for evidence in finding.evidence:
                self.assertIn(evidence.quote, text)
                self.assertEqual(evidence.page, 1)

    def test_missing_clause_cannot_produce_success(self):
        report, _ = review_document(doc("Services shall be provided."), "empty", "synthetic.pdf", POLICY)
        self.assertEqual(report.recommendation, "manual_review")
        self.assertEqual(report.review_status, "incomplete")
        self.assertTrue(all(f.status == "not_found" for f in report.findings))

    def test_breach_notice_is_not_nonrenewal(self):
        report, _ = review_document(doc("A breach may be cured with thirty (30) days notice."), "notice", "synthetic.pdf", POLICY)
        self.assertEqual(report.findings[2].status, "not_found")

    def test_schema_blocks_success_for_unknowns(self):
        report, _ = review_document(doc("Services shall be provided."), "empty", "synthetic.pdf", POLICY)
        payload = report.model_dump()
        payload["recommendation"] = "no_flag_within_scope"
        with self.assertRaises(ValidationError):
            ReviewReport.model_validate(payload)

    def test_v1_uses_the_same_report_safety_contract(self):
        report, _ = review_document(doc("Services shall be provided."), "empty", "synthetic.pdf", POLICY)
        payload = report.model_dump()
        payload["version"] = "V1"
        parsed = ReviewReport.model_validate(payload)
        self.assertEqual(parsed.version, "V1")
        self.assertEqual(parsed.recommendation, "manual_review")
        payload["recommendation"] = "no_flag_within_scope"
        with self.assertRaises(ValidationError):
            ReviewReport.model_validate(payload)

    def test_present_requires_evidence(self):
        with self.assertRaises(ValidationError):
            Finding(category="Governing Law", status="present", attributes={}, evidence=[],
                    triggered_rules=[], policy_status="unknown", reason="test")

    def test_duration_words_and_disagreement(self):
        self.assertEqual(durations("one (1) year; sixty (60) days"), [(1.0, "year"), (60.0, "day")])
        self.assertEqual(durations("sixty (90) days"), [])

    def test_months_are_not_approximated_as_days(self):
        status, rules, _ = apply_policy(CATEGORIES[2], {"duration_value": 3, "duration_unit": "month"}, POLICY)
        self.assertEqual((status, rules), ("unknown", []))

    def test_threshold_boundary(self):
        self.assertEqual(apply_policy(CATEGORIES[2], {"duration_value": 60, "duration_unit": "day"}, POLICY)[0], "no_flag")
        self.assertEqual(apply_policy(CATEGORIES[2], {"duration_value": 61, "duration_unit": "day"}, POLICY)[0], "flagged")

    def test_chunks_preserve_page_boundaries_and_offsets(self):
        document = {"pages": [{"page": 1, "text": "one two three " * 30}, {"page": 2, "text": "other page"}]}
        chunks = make_chunks(document, "doc", size=80, overlap=15)
        for chunk in chunks:
            original = document["pages"][chunk["page"] - 1]["text"]
            self.assertEqual(chunk["text"], original[chunk["start"]:chunk["end"]])
        self.assertEqual(chunks[-1]["page"], 2)

    def test_retrieval_is_scoped_to_one_document(self):
        chunks_a = make_chunks(doc("Delaware law applies."), "a")
        chunks_b = make_chunks(doc("New York law applies."), "b")
        index = BM25(chunks_a)
        self.assertTrue(all(c["contract_id"] == "a" for c in index.search("law")))
        self.assertNotEqual(chunks_a[0]["chunk_id"], chunks_b[0]["chunk_id"])

    def test_containment_is_not_just_presence(self):
        gold = {"case_id": "c", "contract_id": "d", "category": CATEGORIES[0],
                "is_answerable": True, "gold_spans": ["laws of Delaware"], "reference_attribute_text": "Delaware"}
        finding = {"evidence": [{"quote": "laws of New York"}], "status": "present", "policy_status": "flagged"}
        row = score_case(finding, [{"chunk_id": "d:p1:c0", "text": "laws of New York"}], gold)
        self.assertTrue(row["presence_correct"])
        self.assertFalse(row["normalized_gold_span_contained_at_5"])

    def test_parse_failure_stays_in_every_category_denominator(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / "data/gold").mkdir(parents=True)
            (root / "config/policy.json").write_text(json.dumps(POLICY), encoding="utf-8")
            (root / "data/manifest.json").write_text(json.dumps({"records": [{"contract_id": "broken", "split": "dev", "pdf": "missing.pdf"}]}), encoding="utf-8")
            gold = [{"case_id": f"broken:{c}", "contract_id": "broken", "category": c,
                     "is_answerable": i == 0, "gold_spans": ["text"] if i == 0 else [], "reference_attribute_text": ""}
                    for i, c in enumerate(CATEGORIES)]
            (root / "data/gold/dev.jsonl").write_text("\n".join(map(json.dumps, gold)), encoding="utf-8")
            with patch("contract_review.evaluation.validate_data", return_value={}), patch("contract_review.evaluation.review_pdf", side_effect=ValueError("unreadable")):
                summary = evaluate(root)
            self.assertEqual(summary["overall"]["cases"], 3)
            self.assertEqual(summary["overall"]["processing_errors"], 3)
            self.assertEqual(summary["overall"]["candidate_presence_accuracy"], 0)
            self.assertEqual(summary["overall"]["correct_no_candidate_rate"], 0)
            self.assertEqual(summary["contracts_completed"], 0)

    def test_citation_section_uses_quote_location_not_previous_chunk_heading(self):
        text = "18. Assignment rights are restricted. 20. Governing Law: governed by the laws of Delaware."
        document = doc(text)
        document["pages"][0]["sections"] = [{"start": 0, "label": "18. Assignment"},
                                            {"start": text.index("20."), "label": "20. Governing Law"}]
        report, _ = review_document(document, "sections", "synthetic.pdf", POLICY)
        self.assertEqual(report.findings[0].evidence[0].section, "20. Governing Law")


if __name__ == "__main__":
    unittest.main()
