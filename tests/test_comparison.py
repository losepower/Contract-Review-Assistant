import unittest

from contract_review.compare import failure_rows, paired_contract_bootstrap
from contract_review.evaluation import aggregate
from contract_review.schema import CATEGORIES


class ComparisonTests(unittest.TestCase):
    def test_bootstrap_keeps_identical_contract_deltas(self):
        before=[{'case_id':f'{c}:{i}','contract_id':c,'presence_correct':False} for c in ('a','b') for i in range(3)]
        after=[dict(r,presence_correct=True) for r in before]
        result=paired_contract_bootstrap(before,after,iterations=200)
        self.assertEqual(result['delta'],1)
        self.assertEqual(result['percentile_95_interval'],[1,1])
        self.assertEqual(result['resampling_unit'],'contract')

    def test_mismatched_cases_cannot_be_compared_as_paired(self):
        with self.assertRaises(ValueError):
            paired_contract_bootstrap([{'case_id':'a','contract_id':'c','presence_correct':True}],
                                      [{'case_id':'b','contract_id':'c','presence_correct':True}],iterations=20)

    def test_failed_import_is_not_scored_as_correct_absence(self):
        gold={f'c:{category}':{'is_answerable':False,'gold_spans':[],'reference_attribute_text':''} for category in CATEGORIES}
        rows=failure_rows('c',gold,'Malformed input')
        result=aggregate(rows)
        self.assertEqual(result['cases'],3)
        self.assertEqual(result['processing_errors'],3)
        self.assertEqual(result['candidate_presence_accuracy'],0)
        self.assertEqual(result['correct_no_candidate_rate'],0)


if __name__=='__main__':
    unittest.main()
