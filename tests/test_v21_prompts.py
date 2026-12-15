"""Regression contracts for the category confusion found in the live V2 run."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_v21_batch import messages
from contract_review.schema import CATEGORIES


class V21PromptTests(unittest.TestCase):
    def fields(self, category):
        text = messages(category, {'contract_id': 'synthetic'}, [])[0]['content']
        return json.loads(text.split('Field contract: ', 1)[1])

    def test_notice_duration_is_independent_of_renewal_duration(self):
        fields = self.fields(CATEGORIES[2])
        self.assertIn('NOTICE', fields['duration_value'])
        self.assertIn('end_indefinite_continuation', fields['duration_unit'])
        for name in ('continuation_kind', 'automatic_renewal', 'renewal_limit', 'max_renewals'):
            self.assertEqual(fields[name], 'must be null')

    def test_governing_law_cannot_populate_notice_or_renewal_time(self):
        fields = self.fields(CATEGORIES[0])
        self.assertEqual(fields['duration_value'], 'must be null')
        self.assertNotEqual(fields['jurisdictions'], 'must be []')

    def test_renewal_keeps_its_period_and_clears_notice_fields(self):
        fields = self.fields(CATEGORIES[1])
        self.assertIn('EACH fixed renewal period', fields['duration_value'])
        for name in ('notice_event', 'notice_relation', 'temporal_qualifier'):
            self.assertEqual(fields[name], 'must be null')
