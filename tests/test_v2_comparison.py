import unittest

from contract_review.compare_v2 import paired_changes, score_v2_finding
from contract_review.evaluation import aggregate


class V2ComparisonTests(unittest.TestCase):
    def test_generation_context_does_not_inflate_top_five_retrieval(self):
        gold = {'case_id': 'x:c', 'contract_id': 'x', 'category': 'c', 'is_answerable': True,
                'gold_spans': ['required source evidence'], 'reference_attribute_text': ''}
        finding = {'status': 'present', 'evidence': [{'quote': 'required source evidence'}], 'policy_status': 'unknown'}
        request = {'retrieval_top5': [{'chunk_id': 'a', 'text': 'unrelated text'}],
                   'chunks': [{'chunk_id': 'b', 'text': 'required source evidence'}]}
        row = score_v2_finding(finding, request, gold)
        self.assertFalse(row['normalized_gold_span_contained_at_5'])
        self.assertTrue(row['presence_correct'])

    def test_failed_negative_is_not_scored_as_correct_abstention(self):
        gold = {'case_id': 'x:c', 'contract_id': 'x', 'category': 'c', 'is_answerable': False,
                'gold_spans': [], 'reference_attribute_text': ''}
        finding = {'status': 'parse_error', 'evidence': [], 'policy_status': 'unknown', 'reason': 'Validation failed'}
        row = score_v2_finding(finding, {'retrieval_top5': []}, gold)
        metrics = aggregate([row])
        self.assertEqual(metrics['candidate_presence_accuracy'], 0)
        self.assertEqual(metrics['correct_no_candidate_rate'], 0)
        self.assertEqual(metrics['processing_errors'], 1)

    def test_extraction_failure_does_not_erase_successful_retrieval(self):
        gold = {'case_id': 'x:c', 'contract_id': 'x', 'category': 'c', 'is_answerable': True,
                'gold_spans': ['real source'], 'reference_attribute_text': ''}
        finding = {'status': 'parse_error', 'evidence': [], 'policy_status': 'unknown', 'reason': 'Validation failed'}
        row = score_v2_finding(finding, {'retrieval_top5': [{'chunk_id': 'a', 'text': 'real source'}]}, gold)
        self.assertTrue(row['normalized_gold_span_contained_at_5'])
        self.assertFalse(row['presence_correct'])

    def test_paired_changes_report_regressions_and_require_identical_cases(self):
        a = [{'case_id': 'a', 'presence_correct': True}, {'case_id': 'b', 'presence_correct': False}]
        b = [{'case_id': 'a', 'presence_correct': False}, {'case_id': 'b', 'presence_correct': True}]
        self.assertEqual((paired_changes(a, b)['improved'], paired_changes(a, b)['regressed']), (1, 1))
        with self.assertRaises(ValueError):
            paired_changes(a, b[:1])
