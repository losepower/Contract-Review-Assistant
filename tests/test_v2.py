"""Boundaries that matter for the new V2 retrieval and report contract."""
import unittest

from pydantic import ValidationError

from contract_review.baseline import review_document
from contract_review.retrieval_v2 import ContractRetrievalTool, numbered_sections
from contract_review.schema import CATEGORIES, ReviewReport


class V2Tests(unittest.TestCase):
    def test_heading_offsets_exclude_street_addresses(self):
        raw = '120 Main Street\nARTICLE II TERM\nThe agreement continues.\n3. Governing Law\nDelaware applies.'
        sections = numbered_sections(raw)
        self.assertEqual([s['label'] for s in sections], ['ARTICLE II TERM', '3. Governing Law'])
        normalized = ' '.join(raw.split())
        for section in sections:
            self.assertTrue(normalized[section['start']:].startswith(section['label']))

    def test_context_is_bounded_and_keeps_source_offsets_and_document_scope(self):
        pages = [{'page': i + 1, 'text': ('Term renewal notice prior expiry. ' * 150), 'sections': []}
                 for i in range(8)]
        tool = ContractRetrievalTool({'document_sha256': 'a' * 64, 'pages': pages}, 'synthetic')
        for category in CATEGORIES:
            result, trace = tool.query(category)
            self.assertLessEqual(len(result['retrieval_top5']), 5)
            self.assertLessEqual(len(result['chunks']), 10)
            self.assertLessEqual(sum(len(c['text']) for c in result['chunks']), 12000)
            self.assertEqual(trace['input']['document_sha256'], 'a' * 64)
            for chunk in result['chunks']:
                self.assertEqual(chunk['contract_id'], 'synthetic')
                self.assertEqual(chunk['text'], pages[chunk['page'] - 1]['text'][chunk['start']:chunk['end']])

    def test_notice_context_includes_indefinite_continuation(self):
        text = ('ARTICLE II TERM. The initial term is ten years. The agreement shall continue in full force '
                'and effect thereafter until terminated on thirty calendar days written notice.')
        tool = ContractRetrievalTool({'document_sha256': 'b' * 64,
                                    'pages': [{'page': 1, 'text': text, 'sections': []}]}, 'synthetic')
        result, _ = tool.query(CATEGORIES[2])
        self.assertTrue(any(text == c['text'] for c in result['chunks']))
        for invalid in ('unknown', ''):
            with self.assertRaises(ValueError):
                tool.query(invalid)
        with self.assertRaises(ValueError):
            tool.query(CATEGORIES[0], top_k=6)

    def test_v2_unknown_cannot_become_a_successful_review(self):
        report, _ = review_document({'document_sha256': 'c' * 64, 'pages': [{'page': 1, 'text': 'Services apply.'}]},
                                    'synthetic', 'synthetic.pdf', {'version': 'test'})
        payload = report.model_dump()
        payload.update(version='V2', schema_version='0.2')
        self.assertEqual(ReviewReport.model_validate(payload).recommendation, 'manual_review')
        payload.update(review_status='complete_within_scope', recommendation='no_flag_within_scope')
        with self.assertRaises(ValidationError):
            ReviewReport.model_validate(payload)
