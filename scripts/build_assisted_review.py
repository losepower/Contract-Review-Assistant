"""Shared AI reference drafts, explicitly ineligible for independent human agreement."""
import hashlib
import html
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from contract_review.schema import CATEGORIES

TEXT_FIELDS=['clause_status','agreement_scope','extracted_value','physical_pages','evidence_quote','notes',
 'jurisdictions','continuation_kind','duration_state','duration_value','duration_unit','automatic_renewal',
 'renewal_limit','max_renewals','notice_event','notice_relation','temporal_qualifier','policy_applicability','policy_status',
 'prior_exposure','assistance_used','peer_discussion','manual_evidence_reason']
BOOL_FIELDS=['full_contract_checked','manual_evidence_verified','review_complete']
SET_ID='assisted-dev-30-v1'
RUBRIC='human-semantic-v1.0-assisted'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_text(encoding='utf-8'))


def seed_rows(data,reports):
    by_contract={c['contract_id']:c for c in data['contracts']}
    rows=[]
    for meta in data['cases']:
        cid,category=meta['contract_id'],meta['category'];c=by_contract[cid]
        f=next(f for f in reports[cid]['findings'] if f['category']==category);a=f['attributes']
        row={k:'' for k in TEXT_FIELDS}|{k:False for k in BOOL_FIELDS}|{k:meta[k] for k in ('case_id','contract_id','document_sha256')}
        row.update(annotation_origin='ai_assisted_shared_draft',assistance_used='yes',prior_exposure='yes',peer_discussion='',
                   agreement_scope='target_agreement',policy_applicability='uncertain',policy_status='unknown',
                   physical_pages=f"1-{len(c['pages'])}" if len(c['pages'])>1 else '1')
        if f['status']=='present':
            ev=f['evidence'][0];assert ev['quote'] in c['pages'][ev['page']-1]['text']
            row.update(clause_status='present',evidence_quote=ev['quote'],physical_pages=str(ev['page']),
                notes='AI-assisted draft based on the frozen V2.1 extraction and a source-text check. '+f['reason']+' A person must verify the PDF, qualifications and interpretation; no human confirmation has been made.')
            if category==CATEGORIES[0]:
                row.update(jurisdictions=a['jurisdiction'],extracted_value=a['jurisdiction'],policy_applicability='applicable',
                    policy_status='flag' if f['policy_status']=='flagged' else 'no_flag')
                if cid=='0b22a51c79e8':
                    row['jurisdictions']=row['extracted_value']='Province of Ontario; federal laws of Canada applicable therein'
            elif category==CATEGORIES[1]:
                row['continuation_kind']=a['continuation_kind']
                if a['continuation_kind']=='indefinite':
                    row.update(duration_state='not_applicable',automatic_renewal='not_applicable',renewal_limit='not_applicable',
                        extracted_value='After the initial fifteen Contract Years, the agreement continues until terminated; no fixed renewal period or count is stated.',
                        policy_applicability='not_applicable',policy_status='not_applicable')
                    row['notes']+=' Draft clarification: unlimited duration is not a count of fixed renewal periods; repetition fields are not_applicable.'
                else:
                    row.update(duration_state='known',duration_value=format(a['duration_value'],'g'),duration_unit=a['duration_unit'],
                        automatic_renewal='yes' if a['automatic_renewal'] is True else 'no' if a['automatic_renewal'] is False else 'unknown',
                        renewal_limit=a['renewal_limit'],max_renewals='' if a['max_renewals'] is None else str(int(a['max_renewals'])),
                        policy_applicability='applicable',policy_status='flag' if f['policy_status']=='flagged' else 'no_flag')
                    row['extracted_value']=f"Each renewal is {row['duration_value']} {row['duration_unit']}(s); automatic={row['automatic_renewal']}; repetition={row['renewal_limit']}"+(f"; maximum additional periods={row['max_renewals']}." if row['max_renewals'] else '; no finite renewal count is stated.')
                    if not row['max_renewals']:
                        row['renewal_limit']='unspecified'
                        row['notes']+=' No finite cap is stated; unspecified preserves that fact without asserting a legally unlimited right.'
            else:
                row.update(duration_state='known',duration_value=format(a['duration_value'],'g'),duration_unit=a['duration_unit'],
                    notice_event=a['notice_event'],notice_relation=a['notice_relation'],temporal_qualifier=a['temporal_qualifier'],
                    extracted_value=f"Notice event: {a['notice_event']}; notice time: {format(a['duration_value'],'g')} {a['duration_unit']}(s); relation: {a['notice_relation']}; preserve the quoted conditions.")
                if a['notice_event']=='nonrenewal' and a['notice_relation'] in ('exact','at_least') and a['duration_unit']=='day':
                    row.update(policy_applicability='applicable',policy_status='flag' if a['duration_value']>60 else 'no_flag')
                else:row.update(policy_applicability='not_applicable',policy_status='not_applicable')
        else:
            row.update(clause_status='absent',agreement_scope='not_applicable',policy_applicability='not_applicable',policy_status='not_applicable',
                extracted_value='Provisional AI draft: no qualifying '+category+' clause identified in the reviewed candidate context.',
                notes='AI-assisted absence candidate, not a verified full-document absence. The V2.1 model reported: '+f['reason']+' The proposed page range is a source-review scope, not a record that a person has checked those pages. A person must inspect the full PDF and cross-references before confirming absent; otherwise change to ambiguous/unreadable.')
        # Source-quality problems are not safely converted into full-contract absence.
        if cid in ('070cb091873f','0a0011b2742c'):
            for k in TEXT_FIELDS:
                if k not in ('prior_exposure','assistance_used','peer_discussion'):row[k]=''
            issue=('The supplied one-page file is a press release announcing an outsourcing arrangement, rather than the full operative contract.'
                   if cid=='070cb091873f' else 'The supplied file contains late execution provisions and Exhibit A, with printed pages 9-11, rather than the complete endorsement agreement.')
            row.update(clause_status='unreadable',agreement_scope='unclear',policy_applicability='uncertain',policy_status='unknown',
                physical_pages='1' if cid=='070cb091873f' else '1-2',extracted_value='The complete target agreement is not available to resolve '+category+'.',
                notes='AI-assisted source-quality assessment. '+issue+' Text is readable, but source incompleteness prevents a reliable whole-agreement judgment. Do not infer governing law from an address/forum or renewal from survival language. Obtain the complete target agreement or retain unresolved status; no human confirmation has been made.')
        if cid=='06e0914ded48' and category==CATEGORIES[1]:
            for k in ('continuation_kind','duration_state','duration_value','duration_unit','automatic_renewal','renewal_limit','max_renewals'):row[k]=''
            row.update(clause_status='ambiguous',policy_applicability='uncertain',policy_status='unknown',
                extracted_value='Fixed term ending November 30, 2019; conditional default rights if the venture continues after expiry. It is unresolved whether this is a qualifying operative extension or only a rule governing conduct after expiry.',
                notes='AI-assisted uncertainty record. The wording is conditional: it describes rights if the venture continues, without clearly granting a periodic renewal. The V2.1 interpretation is not accepted as independent human truth. A person must adjudicate the category boundary against the full agreement. No finite renewal duration is invented.')
        if cid=='07dd2aef0b15' and category in (CATEGORIES[1],CATEGORIES[2]):
            quote=next(f for f in reports[cid]['findings'] if f['category']==CATEGORIES[2])['evidence'][0]['quote']
            assert quote in c['pages'][18]['text']
            for k in ('continuation_kind','duration_state','duration_value','duration_unit','automatic_renewal','renewal_limit','max_renewals','notice_event','notice_relation','temporal_qualifier'):row[k]=''
            row.update(clause_status='ambiguous',agreement_scope='target_agreement',physical_pages='19',evidence_quote=quote,
                policy_applicability='uncertain',policy_status='unknown',
                extracted_value='Five-year initial period and not-less-than-six-month termination notice following expiry. It is unresolved whether the combined clauses explicitly establish a qualifying post-initial continuation/notice mechanism for the project categories.',
                notes='AI-assisted uncertainty record. Read clauses 15 and 16.1 together. The post-initial qualifier matters; do not call it purely generic termination. The eighteen-month renewal on pages 5-6 concerns a separate master contract hire agreement and is not transferred to this target. Keep both category judgments unresolved together until a person adjudicates the interpretation.')
        row['full_contract_checked']=row['review_complete']=row['manual_evidence_verified']=False
        rows.append(row)
    return rows


def build(output):
    source=ROOT/'review/independent-v1';original=load(source/'source-data.json')
    assert original['manifest_sha256']==sha(source/'review-manifest.json')
    reports={r['contract_id']:r for r in load(ROOT/'runs/B0-V1-V2-V21-dev/V21-reports.json')}
    rows=seed_rows(original,reports)
    output.mkdir(parents=True,exist_ok=True);(output/'pdfs').mkdir(exist_ok=True)
    for c in original['contracts']:shutil.copy2(source/c['pdf_url'],output/c['pdf_url'])
    shutil.copy2(ROOT/'scripts/review_core.js',output/'review-core.js')
    rubric=(source/'rubric.html').read_text(encoding='utf-8')
    rubric=rubric.replace('Independent Human Review Rubric','AI-Assisted Source Verification Rubric').replace('human-semantic-v1.0','human-semantic-v1.0-assisted')
    rubric=rubric.replace('Inspect source documents and record your own decisions first. Do not copy a model, assistant, expert-reference or teammate answer. If you already saw such an answer, declare it per case; the case is excluded from independent agreement. The earlier assisted pilot is excluded but previous exposure may still exist. The interface contains no reference answers or model outputs.',
        'This package intentionally contains AI-filled shared drafts derived from V2.1 and assistant source review. Both reviewer slots receive the same initial judgments. Every case is assisted and permanently excluded from independent agreement and Cohen\'s kappa. Verify, correct or reject each proposed answer against the PDF. No human completion or full-source check has been pre-confirmed.')
    rubric=rubric.replace('Both reviewers use the same rubric and cases, with different IDs and reviewer pages. Their case orders differ.', 'Both people use their own IDs and verify the shared draft in their own reviewer slots. This is assisted source verification, not two independent initial judgments.')
    rubric=rubric.replace('Export each completed review before discussing labels.', 'Export each person\'s source-verified assisted review with its original provenance.')
    rubric=rubric.replace('Agreement and Cohen\'s kappa are calculated only after real exports arrive, using valid paired independent cases.', 'This assisted package is not eligible for independent agreement or Cohen\'s kappa, including after human source verification.')
    rubric=rubric.replace('Each review starts blank and exports as draft or completed_unadjudicated.', 'Each review starts with the shared AI proposal and unchecked human confirmations, and exports as draft or completed_unadjudicated.')
    (output/'rubric.html').write_text(rubric,encoding='utf-8')
    manifest=load(source/'review-manifest.json')
    manifest.update(review_set_id=SET_ID,rubric_version=RUBRIC,review_mode='assisted',
        annotation_origin='ai_assisted_shared_draft',shared_seed_sha256=hashlib.sha256(json.dumps(rows,sort_keys=True,ensure_ascii=True).encode()).hexdigest(),
        independence='Both slots use the same AI-filled draft; no independent-human agreement/kappa claim is permitted.',
        provenance={'base_review_set_id':original['review_set_id'],'base_manifest_sha256':original['manifest_sha256'],
                    'V21_archive_sha256':load(ROOT/'runs/B0-V1-V2-V21-dev/summary.json')['archive_sha256'],
                    'method':'Existing V2.1 extraction as a candidate, literal source checks and assistant uncertainty/source-completeness review. No new model API call. Not human ground truth.'},
        hashes={'review-core.js':sha(output/'review-core.js'),'rubric.html':sha(output/'rubric.html'),'builder':sha(Path(__file__))})
    mp=output/'review-manifest.json';mp.write_text(json.dumps(manifest,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
    data={**original,'review_set_id':SET_ID,'rubric_version':RUBRIC,'manifest_sha256':sha(mp),'review_mode':'assisted','assisted_drafts':rows}
    (output/'source-data.json').write_text(json.dumps(data,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
    template=(ROOT/'scripts/independent_review_template.html').read_text(encoding='utf-8')
    template=template.replace('<title>Independent Contract Review</title>','<title>AI-Assisted Contract Review Draft</title>').replace('Independent Contract Review <span','AI-Assisted Review Draft <span')
    template=template.replace('Record your own decisions before discussing answers. Model outputs and expert reference answers are not included. Declare any earlier exposure or assistance honestly. Earlier assisted-pilot contracts are excluded; this does not prove every remaining case is unseen.',
        'All 30 proposed answers are AI-assisted and shared between reviewer slots. Check and correct them against the source. Human confirmations start unchecked. This set can never count as independent human agreement or kappa; assistance provenance is retained after export.')
    template=template.replace("let rows=new Map(SET.cases.map(m=>[m.case_id,R.blank(m)])),index=0", "let rows=new Map(SET.assisted_drafts.map(r=>[r.case_id,{...r}])),index=0")
    template=template.replace("if(row.review_complete)displayValidation();}", "$('prior_exposure').value='yes';$('assistance_used').value='yes';$('prior_exposure').disabled=true;$('assistance_used').disabled=true;if(row.review_complete)displayValidation();}")
    template=template.replace('Physical pages checked</label>','Proposed source pages - confirm you checked them</label>')
    template=template.replace('Record your own', 'Verify the proposed')
    template=template.replace('These are my recorded reviews; they are not yet adjudicated ground truth.', 'I have checked and corrected the shared AI draft myself where marked complete. It remains assisted and unadjudicated.')
    template=template.replace('Never import another person\'s answers into your reviewer page.', 'Use your own saved export for this slot; both slots start with the same declared AI draft.')
    payload=json.dumps(data,ensure_ascii=True).replace('<','\\u003c')
    for slot in ('A','B'):
        (output/f'reviewer-{slot}.html').write_text(template.replace('__REVIEW_DATA__',payload).replace('__REVIEW_SLOT__',slot),encoding='utf-8')
        draft={'review_format_version':'1.0','review_set_id':SET_ID,'manifest_sha256':sha(mp),'rubric_version':RUBRIC,
            'policy_version':data['policy_version'],'reviewer_slot':slot,'reviewer_id':'AI_DRAFT_'+slot,
            'review_mode':'assisted','annotation_origin':'ai_assisted_shared_draft','independent_work_attestation':False,
            'annotations':[dict(r) for r in rows],'completed_cases':0,'eligible_independent_cases':0,
            'annotation_state':'draft','independent_human_gold':False,'adjudicated':False,'provenance':manifest['provenance']}
        for r in draft['annotations']:r['eligible_for_independent_agreement']=False
        (output/f'draft-{slot}.json').write_text(json.dumps(draft,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
    start='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AI-Assisted Review Drafts</title><style>body{font:18px/1.7 'Segoe UI',Arial,sans-serif;max-width:940px;margin:40px auto;padding:0 24px;color:#19354c}.note{background:#fff0d5;padding:16px}a{color:#205f97}.button{display:inline-block;padding:12px 20px;background:#205f97;color:white;margin:8px;text-decoration:none;border-radius:6px}</style><h1>Two AI-Assisted Review Drafts</h1><p class="note">The same thirty AI reference judgments are prefilled for both reviewer slots. They are not two independent human reviews, and independent agreement or Cohen's kappa must not be calculated from them. No one has been marked as having completed a human check.</p><ol><li>Read the <a href="rubric.html">assisted source-verification rubric</a> and <a href="reference.html">shared AI reference sheet</a>.</li><li>Each person opens their own reviewer slot and enters their own ID. The proposed answers load automatically; import is unnecessary on first use.</li><li>Verify or correct each value, source page, quote and rule outcome against the PDF. Proposed page ranges are not proof that you checked those pages. Source-completeness problems and ambiguous cases remain unresolved.</li><li>Record your own discussion history. Human completion and whole-contract checks start unchecked. Do not tick them without checking.</li><li>Export progress regularly. Return each person's completed assisted review after actual source verification, preserving the assistance declaration.</li></ol><a class="button" href="reviewer-A.html">Open Reviewer A draft</a><a class="button" href="reviewer-B.html">Open Reviewer B draft</a><p>draft-A.json and draft-B.json are also supplied as AI draft files, with AI_DRAFT IDs rather than student identities. Opening the reviewer pages with your own ID is the simplest route. No VPN, token or installation is needed. The separate original independent-review package remains unchanged; copying these answers there would not make them independent.</p></html>'''
    (output/'START-HERE.html').write_text(start,encoding='utf-8')
    cards=[]
    for r in rows:
        cards.append('<details><summary>'+html.escape(r['case_id'])+' - '+html.escape(r['clause_status'])+'</summary><p><b>Value:</b> '+html.escape(r['extracted_value'])+'</p><p><b>Proposed pages:</b> '+html.escape(r['physical_pages'])+'</p><blockquote>'+html.escape(r['evidence_quote'] or 'No affirmative source quotation.')+'</blockquote><p><b>Rule:</b> '+html.escape(r['policy_applicability']+' / '+r['policy_status'])+'</p><p>'+html.escape(r['notes'])+'</p></details>')
    (output/'reference.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>Shared AI Reference Draft</title><style>body{font:16px/1.65 Arial,sans-serif;max-width:1100px;margin:35px auto;padding:0 22px;color:#19354c}details{padding:16px;border:1px solid #ccd7e2;margin:12px 0}summary{cursor:pointer;font-weight:bold}p,blockquote{overflow-wrap:anywhere}blockquote{background:#f2f6fa;padding:12px}</style><h1>Shared AI Reference Draft - Thirty Cases</h1><p>One shared assistant-generated draft, not two independent human reviews. Source problems and ambiguity are preserved. Every proposed answer requires source verification; no human confirmations are prefilled.</p>'+''.join(cards)+'</html>',encoding='utf-8')
    (output/'README.txt').write_text('''AI-ASSISTED SHARED REVIEW DRAFTS

Open START-HERE.html after fully extracting this folder. Both reviewer pages already contain the same thirty AI draft judgments; no initial import is needed. Each person enters their own ID, checks and corrects the answers against the source, and exports their own assisted review. draft-A.json and draft-B.json are the two requested filled draft files, using explicit AI_DRAFT identities. They are not completed student reviews.

Assistance provenance is permanent for this review set. Independent-case eligibility remains zero even if someone changes an exposure field. These files cannot provide independent human agreement, Cohen's kappa, or independent judge-calibration ground truth. Actual source verification can produce human-checked assisted records, with that limitation reported.

Human completion, full-contract review, PDF transcription verification and the global declaration all start unchecked. Proposed page ranges are source-review suggestions, not a statement that a student checked them. Discussion history is left for the actual person. Do not claim unread supplied material as reviewed. Exports remain unadjudicated.

The draft uses the existing V2.1 outputs as candidates, checked literal excerpts, and explicit assistant revisions for incomplete sources and ambiguous interpretations. The one-page press release and the two-page incomplete endorsement fragment are unresolved rather than asserted to prove whole-contract absence. Other absent labels remain provisional until full-source checking. Conditional continuation and the maintenance term/notice interpretation remain ambiguous. No source or CUAD reference label has been altered.

The original independent-review package is unchanged. Copying these answers into it still constitutes assisted work. Independent review and judge calibration must be reported honestly as outstanding unless actual suitable human evidence is obtained.

No VPN, model API token, Python, server or installation is required. Full PDFs are included. Data: CUAD v1, The Atticus Project, CC BY 4.0. https://zenodo.org/records/4595826
''',encoding='utf-8')
    print(json.dumps({'cases_per_draft':len(rows),'shared_drafts':2,'status_counts':dict(Counter(r['clause_status'] for r in rows)),
        'human_confirmations':0,'eligible_independent_cases':0,'new_model_calls':0},indent=2))


if __name__=='__main__':build(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'review/assisted-v1')
