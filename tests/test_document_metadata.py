import unittest
from contract_review.document_metadata import structural_pages,enrich_chunks,heading_lines


class DocumentMetadataTests(unittest.TestCase):
    def test_long_numeric_clause_and_unicode_spaces(self):
        pages=structural_pages(['1.1\u00a0"Affiliate" means an entity controlled by another party.\n1.2\u00a0Payment shall be due in thirty days.'],'test')
        self.assertEqual([m['label'] for m in pages[0]['markers']],['1.1','1.2'])
        for marker in pages[0]['markers']:
            self.assertEqual(pages[0]['text'][marker['start']:marker['start']+len(marker['label'])],marker['label'])

    def test_word_form_heading_and_cross_page_continuation(self):
        pages=structural_pages(['SECTION FIFTEEN. CONTRACT EXTENSION\nThe parties discuss renewal.','Continued text without a repeated heading.'],'test')
        self.assertEqual(pages[0]['markers'][0]['label'],'SECTION FIFTEEN. CONTRACT EXTENSION')
        self.assertTrue(pages[1]['spans'][0]['inherited_from_previous_page'])
        self.assertEqual(pages[1]['spans'][0]['section_ref']['page'],1)

    def test_toc_and_signatures_do_not_leak_section_context(self):
        pages=structural_pages(['ARTICLE I\nDefinitions.','TABLE OF CONTENTS\nARTICLE II TERM 3\n2.1 Duration 4','Unidentified appendix text.','ARTICLE II\nTerm.\nIN WITNESS WHEREOF\nSignature.'],'test')
        self.assertEqual(pages[1]['page_kind'],'table_of_contents')
        self.assertIsNone(pages[2]['spans'][0]['section_ref'])
        self.assertIsNone(pages[3]['spans'][-1]['section_ref'])

    def test_cross_section_chunk_never_claims_one_heading(self):
        pages=structural_pages(['1. Term\nOne year.\n2. Payment\nMonthly.'],'test')
        text=pages[0]['text'];chunk={'chunk_id':'t:p1:c0','page':1,'start':0,'end':len(text),'text':text}
        result=enrich_chunks(pages,[chunk])[0]
        self.assertEqual(result['section_status'],'multiple_sections')
        self.assertIsNone(result['section'])
        self.assertEqual(len(result['section_refs']),2)

    def test_dates_addresses_and_section_references_are_not_headings(self):
        markers,_=heading_lines('2020. The date of signing.\n123 Main Street\nSection 4.1 of this Agreement applies.\nThe amount is 1.5 percent.')
        self.assertEqual(markers,[])

    def test_unknown_preamble_remains_explicit(self):
        pages=structural_pages(['This agreement is made today.\nARTICLE II\nTERM'],'test')
        text=pages[0]['text'];result=enrich_chunks(pages,[{'page':1,'start':0,'end':len(text),'text':text}])[0]
        self.assertEqual(result['section_status'],'partial')
        self.assertIsNone(result['section'])

    def test_toc_continuation_without_title_is_excluded(self):
        raw='5.5 Late Payments 20\n5.6 Taxes 20\nARTICLE 6 WARRANTIES 21\n6.1 Mutual Warranties 21\n6.2 Compliance with Law 21\n6.3 Product Warranty 21'
        markers,kind=heading_lines(raw)
        self.assertEqual(kind,'table_of_contents');self.assertEqual(markers,[])

    def test_separate_line_section_title_retains_parent(self):
        pages=structural_pages(['SECTION 1\nDEFINITIONS\n1.1 "Affiliate" means another entity.'],'test')
        refs=[s['section_ref'] for s in pages[0]['spans'] if s['section_ref']]
        self.assertEqual(refs[0]['label'],'SECTION 1 DEFINITIONS')
        self.assertEqual(refs[-1]['parent_section_id'],refs[0]['section_id'])

if __name__=='__main__':unittest.main()
