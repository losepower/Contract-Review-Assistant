import unittest
from datetime import datetime, timezone
from contract_review.reserved_audit import score_reserved, verify_calls
from contract_review.schema import CATEGORIES


class ReservedAuditTests(unittest.TestCase):
    def test_failed_negative_remains_incorrect_while_retrieval_is_separate(self):
        finding={'status':'parse_error','evidence':[],'policy_status':'unknown','reason':'Unresolved format.'}
        gold={'case_id':'x:c','contract_id':'x','category':'c','is_answerable':False,'gold_spans':[],'reference_attribute_text':''}
        row=score_reserved(finding,[],gold)
        self.assertFalse(row['presence_correct']);self.assertTrue(row['error'])
        gold.update(is_answerable=True,gold_spans=['source evidence'])
        row=score_reserved(finding,[{'chunk_id':'x','text':'source evidence'}],gold)
        self.assertTrue(row['normalized_gold_span_contained_at_5']);self.assertFalse(row['presence_correct'])

    def fixture(self):
        data={'requests':[{'category':c,'messages':[{'role':'system','content':'Synthetic test.'},{'role':'user','content':c}]} for c in CATEGORIES]}
        calls=[{'category':q['category'],'attempt':1,'request':{'model':'test','messages':q['messages'],'temperature':0,'max_tokens':2048,'chat_template_kwargs':{'enable_thinking':False}},
                'timestamp_utc':'2026-12-06T10:00:00Z','http_status':200,'transport_error':'','response_body':'{"usage":{"total_tokens":5}}','validation_error':''} for q in data['requests']]
        return data,{'calls':calls},datetime(2026,12,6,9,tzinfo=timezone.utc)

    def test_frozen_configuration_and_temporal_receipt(self):
        data,run,freeze=self.fixture();self.assertEqual(verify_calls(run,data,'test',freeze)['total_tokens'],15)
        run['calls'][0]['request']['temperature']=.7
        with self.assertRaises(ValueError):verify_calls(run,data,'test',freeze)
        data,run,freeze=self.fixture();run['calls'][0]['timestamp_utc']='2026-12-06T08:00:00Z'
        with self.assertRaises(ValueError):verify_calls(run,data,'test',freeze)

    def test_partial_http_error_text_is_retained_without_inventing_usage(self):
        data,run,freeze=self.fixture();run['calls']=run['calls'][:1];run['calls'][0].update(http_status=503,transport_error='HTTP 503',response_body='Service unavailable')
        self.assertEqual(sum(verify_calls(run,data,'test',freeze,allow_partial=True).values()),0)
        with self.assertRaises(ValueError):verify_calls(run,data,'test',freeze)
