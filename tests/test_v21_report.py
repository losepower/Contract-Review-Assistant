import unittest

from contract_review.compare_v21 import correction_checks


class CorrectionReportTests(unittest.TestCase):
    def test_absent_or_partial_records_cannot_count_as_repaired(self):
        result = correction_checks([{'contract_id': '003dad31b238', 'findings': [{
            'category': 'Notice Period To Terminate Renewal', 'status': 'present',
            'attributes': {'duration_value': None, 'duration_unit': 'day', 'notice_relation': 'within', 'notice_event': 'nonrenewal'}}]}])
        self.assertFalse(result['independent_human_gold'])
        self.assertEqual(result['present_notices_missing_duration'], 1)
        self.assertTrue(all(not check['matched'] for check in result['selected_checks']))

    def test_complete_development_check_is_still_not_independent_gold(self):
        result = correction_checks([{'contract_id': '003dad31b238', 'findings': [{
            'category': 'Notice Period To Terminate Renewal', 'status': 'present',
            'attributes': {'duration_value': 60, 'duration_unit': 'day', 'notice_relation': 'within', 'notice_event': 'nonrenewal'}}]}])
        self.assertTrue(result['selected_checks'][0]['matched'])
        self.assertFalse(result['independent_human_gold'])
