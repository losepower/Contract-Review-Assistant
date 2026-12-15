import unittest
from contract_review.judge_audit import agreement, parse_reply


class JudgeAuditTests(unittest.TestCase):
    def test_invalid_and_missing_predictions_stay_in_denominator(self):
        m=agreement(['PASS','FAIL'],['PASS','INVALID'])
        self.assertEqual(m['cases'],2)
        self.assertEqual(m['accuracy_all_cases'],.5)

    def test_constant_and_empty_agreement_have_undefined_kappa(self):
        self.assertIsNone(agreement(['PASS'],['PASS'])['kappa_all_cases_invalid_as_third_label'])
        self.assertIsNone(agreement([],[])['accuracy_all_cases'])
        with self.assertRaises(ValueError):agreement(['PASS'],[])

    def test_balanced_perfect_and_opposite_labels(self):
        self.assertEqual(agreement(['PASS','FAIL'],['PASS','FAIL'])['kappa_all_cases_invalid_as_third_label'],1)
        self.assertEqual(agreement(['PASS','FAIL'],['FAIL','PASS'])['kappa_all_cases_invalid_as_third_label'],-1)

    def test_reply_schema_rejects_unsupported_verdict_and_extra_data(self):
        self.assertEqual(parse_reply('```json\n{"verdict":"PASS","reason":"Supported."}\n```')['verdict'],'PASS')
        for bad in ('[]','{"verdict":"MAYBE","reason":"x"}','{"verdict":"PASS","reason":""}','{"verdict":"PASS","reason":"x","score":1}'):
            with self.assertRaises(ValueError):parse_reply(bad)
