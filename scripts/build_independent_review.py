"""Build a blank source-only 30-case review pack. Never load gold or model outputs."""
import hashlib
import html
import json
import shutil
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from contract_review.schema import CATEGORIES

# Purposive development calibration panel: shorter contracts plus complex term/notice sources.
# IDs select documents only; no expected answers enter the review payload or validators.
SELECTED=['070cb091873f','0a0011b2742c','0b22a51c79e8','085a3e496d4a','062938077753',
          '046d08e9d871','06e0914ded48','0554c36e8592','05215f08be84','07dd2aef0b15']
SET_ID='independent-dev-30-v1'
RUBRIC_VERSION='human-semantic-v1.0'
RUBRIC='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Independent Review Rubric</title><style>body{font:17px/1.7 'Segoe UI',Arial,sans-serif;max-width:1000px;margin:35px auto;padding:0 22px;color:#19354c}table{border-collapse:collapse;width:100%}td,th{border:1px solid #cbd7e3;padding:10px;text-align:left}.note{background:#fff6de;padding:16px}h1{line-height:1.25}a{color:#205f97}</style>
<h1>Independent Human Review Rubric</h1><p>Version: human-semantic-v1.0. Thirty development cases per reviewer. This panel supports annotation calibration and error analysis, not held-out performance.</p>
<p class="note">Inspect source documents and record your own decisions first. Do not copy a model, assistant, expert-reference or teammate answer. If you already saw such an answer, declare it per case; the case is excluded from independent agreement. The earlier assisted pilot is excluded but previous exposure may still exist. The interface contains no reference answers or model outputs.</p>
<h2>Procedure</h2><ol><li>Both reviewers use the same rubric and cases, with different IDs and reviewer pages. Their case orders differ.</li><li>Use the full PDF and source-text search. Check the relevant paragraph, exceptions, definitions and cross-references. Physical PDF pages start at 1.</li><li>Record status, the affected agreement, structured category attributes, exact evidence and a reason. Do not force a guess: ambiguous and unreadable are valid judgments.</li><li>Apply the fictional company rule separately from extracting the facts. State whether it applies.</li><li>Declare prior answers, help and discussion honestly, mark the case reviewed, and export JSON backups regularly.</li><li>Export each completed review before discussing labels. Preserve both original files. Reconcile differences in a separate adjudication record; never replace the originals.</li></ol>
<h2>Clause status</h2><table><tr><th>Label</th><th>Meaning</th></tr><tr><td>present</td><td>A qualifying category fact about the target or an attached addendum is supported by readable source evidence.</td></tr><tr><td>absent</td><td>No qualifying clause is found after checking the full contract. Record all checked pages and the search performed. Missing annotations or model failure do not prove absence.</td></tr><tr><td>ambiguous</td><td>Readable source supports competing interpretations or does not resolve a relevant attribute/event. Quote the text and explain the alternatives.</td></tr><tr><td>unreadable</td><td>Source quality or extraction prevents a reliable review. State what could not be checked; inspect the PDF before choosing this.</td></tr></table>
<h2>Governing Law</h2><p>Record the law governing the target agreement, including all explicitly stated jurisdictions and qualifications. Do not substitute venue, an address, place of incorporation, or a generic legal-compliance provision. Semicolon-separated jurisdiction text is sufficient; do not remove relevant federal-law qualifiers.</p>
<h2>Renewal Term</h2><p>Look for an operative renewal/extension or explicitly established continuation after an initial term. An initial duration, an expiry event, a duration tied to another lease, general termination rights, or a conditional rule about what happens if parties continue is not by itself proof of an operative renewal mechanism. Inspect the full context. If the boundary remains unresolved, record ambiguous and explain.</p><p>For fixed periodic renewal, record each additional period, source unit, automatic versus optional mechanism, and finite repetition count if stated. Distinguish one additional period from an unlimited or unspecified number of periods. Do not use a definition of Contract Year as proof of annual renewal.</p><p>For explicitly established indefinite continuation, use continuation_kind=indefinite and duration_state=not_applicable. Leave numeric period and count blank, and set automatic_renewal and renewal_limit to not_applicable: no fixed renewal periods are being counted. Describe its termination conditions in the extracted value/notes.</p>
<h2>Notice Period To Terminate Renewal</h2><p>Record what notice controls: stopping renewal, exercising a renewal option, or ending explicitly established post-initial continuation. A breach cure period or generic termination right alone is insufficient. Cite context establishing the event; cross-references matter. If the notice event depends on a continuation interpretation, keep the reasoning consistent across the two category reviews or explain the uncertainty.</p><p>The duration fields in this category describe NOTICE time. They remain populated when continuation itself is indefinite. Preserve source units; never approximate months as days.</p><table><tr><th>Source wording</th><th>Project relation label</th></tr><tr><td>within N days before expiry</td><td>within: a window</td></tr><tr><td>at least / not less than / no later than N before expiry</td><td>at_least: a required advance deadline</td></tr><tr><td>plain N days prior / before, without another qualifier</td><td>exact under this annotation convention</td></tr><tr><td>another or unresolved operator</td><td>other or unknown, with an explanation</td></tr></table><p>This is a declared annotation convention. Copy the literal qualifier and preserve exceptions. Do not change the wording to make a company rule easier to apply.</p>
<h2 id="policy">Fictional company rules</h2><table><tr><th>Rule</th><th>Applicability and outcome</th></tr><tr><td>GOV-01</td><td>For resolved governing jurisdictions, flag if any is outside New York/Delaware; otherwise no_flag. Preserve qualifiers and explain uncertain jurisdiction normalization.</td></tr><tr><td>RENEW-01</td><td>For a supported fixed renewal period in months/years, flag if each period exceeds twelve months; otherwise no_flag. Initial terms, indefinite continuation and unrelated agreements are outside this rule's supported comparison.</td></tr><tr><td>NOTICE-01</td><td>For supported nonrenewal notice in days with relation at_least or exact, flag above sixty days; otherwise no_flag. Windows, renewal-option notice, notice ending indefinite continuation and calendar-month/year comparisons are outside this rule's supported comparison.</td></tr></table>
<p>Choose applicability=applicable, not_applicable or uncertain first. Use flag/no_flag only for an applicable, resolved comparison. Use outcome=not_applicable when the rule is outside scope, including an absent category; use unknown for unresolved facts/applicability. Ambiguous or unreadable cases require unknown. These labels are more detailed than the model's unknown: later evaluation may map human not_applicable and unknown to the model's unknown while preserving the human distinction. A category outcome never approves a whole contract.</p>
<p>Synthetic examples for understanding the rule: a fixed eighteen-month renewal exceeds twelve months; a known forty-seven-day advance nonrenewal period is below sixty days; a sixty-six-day within window is outside the advance-notice rule. These are invented examples, not answers to the review contracts.</p>
<h2>Evidence and uncertainty</h2><p>Copy a contiguous passage from a recorded physical page, including necessary conditions. Use notes for other cross-references. Text existence is not semantic support. If no single passage is sufficient, explain the ambiguity rather than invent a quotation. A PDF transcription can differ from extracted text; in that case explicitly verify it against the PDF and record the mismatch. No mismatch is automatically treated as verified.</p>
<p>For present, fill relevant structured attributes and a readable value. For absent/ambiguous/unreadable, leave structured category attributes blank; describe excluded material or competing interpretations in value/notes. To declare absent, check the whole document and record every page, for example 1-12.</p>
<h2>Provenance and reporting</h2><p>Each review starts blank and exports as draft or completed_unadjudicated. Independence eligibility is based on the reviewer's self-report, source checks and completion; it is not externally certified. Agreement and Cohen's kappa are calculated only after real exports arrive, using valid paired independent cases. Exposed/assisted cases remain available for adjudication but are excluded from those metrics. No synthetic test label or existing assisted annotation counts as a new human answer.</p><p>Data: CUAD v1, The Atticus Project, CC BY 4.0. Source: <a href="https://zenodo.org/records/4595826">CUAD v1 release</a>. Reserved evaluation contracts are not included.</p></html>'''


def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def build(output):
    output.mkdir(parents=True,exist_ok=True);(output/'pdfs').mkdir(exist_ok=True)
    records={r['contract_id']:r for r in json.loads((ROOT/'data/manifest.json').read_text(encoding='utf-8'))['records']}
    assisted=json.loads((ROOT/'data/annotations/assisted/pilot-NYY-assisted.json').read_text(encoding='utf-8'))
    excluded={r['contract_id'] for r in assisted['annotations']}
    assert len(SELECTED)==len(set(SELECTED))==10 and not (set(SELECTED)&excluded)
    contracts=[];cases=[];manifest_records=[]
    for cid in SELECTED:
        r=records[cid];assert r['split']=='dev' and r['official_split']=='train'
        pdf=ROOT/r['pdf'];assert digest(pdf)==r['pdf_sha256']
        d=json.loads((ROOT/'data/processed'/f'{cid}.json').read_text(encoding='utf-8'));assert d['document_sha256']==r['pdf_sha256']
        pages=[{'page':p['page'],'text':p['text']} for p in d['pages']]
        text_sha=hashlib.sha256(json.dumps(pages,ensure_ascii=True,sort_keys=True).encode()).hexdigest()
        c={'contract_id':cid,'title':r['title'],'document_sha256':r['pdf_sha256'],'pdf_url':f'pdfs/{cid}.pdf','pages':pages}
        contracts.append(c);shutil.copy2(pdf,output/'pdfs'/f'{cid}.pdf')
        manifest_records.append({k:c[k] for k in ('contract_id','title','document_sha256','pdf_url')}|{'page_count':len(pages),'extracted_pages_sha256':text_sha})
        cases.extend({'case_id':f'{cid}:{category}','contract_id':cid,'category':category,'document_sha256':r['pdf_sha256']} for category in CATEGORIES)
    shutil.copy2(ROOT/'scripts/review_core.js',output/'review-core.js')
    (output/'rubric.html').write_text(RUBRIC,encoding='utf-8')
    manifest={'review_set_id':SET_ID,'rubric_version':RUBRIC_VERSION,'policy_version':'synthetic-company-v0.1','contracts':manifest_records,'cases':cases,
      'selection':'Purposive development calibration panel: shorter documents plus complex term/notice sources. No representative-population or held-out claim.',
      'assisted_pilot_contracts_excluded':sorted(excluded),'independence':'No answers in the interface. Prior exposure is declared per case; absence of embedded answers does not prove unseen cases.',
      'hashes':{'review-core.js':digest(output/'review-core.js'),'rubric.html':digest(output/'rubric.html'),'template':digest(ROOT/'scripts/independent_review_template.html'),'builder':digest(Path(__file__))}}
    mp=output/'review-manifest.json';mp.write_text(json.dumps(manifest,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
    data={k:manifest[k] for k in ('review_set_id','rubric_version','policy_version')}
    data.update(manifest_sha256=digest(mp),contracts=contracts,cases=cases)
    (output/'source-data.json').write_text(json.dumps(data,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
    template=(ROOT/'scripts/independent_review_template.html').read_text(encoding='utf-8')
    payload=json.dumps(data,ensure_ascii=True).replace('<','\\u003c')
    for slot in ('A','B'):
        (output/f'reviewer-{slot}.html').write_text(template.replace('__REVIEW_DATA__',payload).replace('__REVIEW_SLOT__',slot),encoding='utf-8')
    start='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Start Independent Review</title><style>body{font:18px/1.7 'Segoe UI',Arial,sans-serif;max-width:900px;margin:45px auto;padding:0 24px;color:#19354c}a{color:#175d9e}.button{display:inline-block;padding:12px 22px;margin:10px;background:#205f97;color:white;text-decoration:none;border-radius:7px}.note{background:#fff6de;padding:16px}</style><h1>Start Independent Contract Review</h1><p>Two people review the same ten development contracts and thirty category cases independently. All answer fields start blank. No VPN, model token, Python or installation is required.</p><ol><li>Keep the extracted folder intact. Read the <a href="rubric.html">common rubric</a>.</li><li>Person one opens Reviewer A; person two opens Reviewer B on their own computer. Enter different reviewer IDs.</li><li>Record source evidence and your own labels. Choose ambiguous rather than guessing. Declare earlier answers/help/discussion per case.</li><li>Export JSON backups regularly. Both people finish and export before discussing answers.</li><li>Return the two original JSON exports for agreement analysis and a separate adjudication step.</li></ol><a class="button" href="reviewer-A.html">Open Reviewer A</a><a class="button" href="reviewer-B.html">Open Reviewer B</a><p class="note">Previously assisted pilot contracts are excluded. If you have already seen an answer to another selected case, mark that exposure honestly. Such a case is excluded from independent agreement, even if your current answer differs. Never copy the same answers into two reviewer IDs.</p><p>The source panel includes full extracted text and physical-page links to the PDFs. Check the PDF where extraction is unclear. Read README.txt for backup/import guidance. The reserved test set remains untouched.</p></html>'''
    (output/'START-HERE.html').write_text(start,encoding='utf-8')
    (output/'README.txt').write_text('''INDEPENDENT CONTRACT REVIEW - 30 CASES PER PERSON

1. Extract the whole ZIP and keep its folders together.
2. Open START-HERE.html. Read rubric.html.
3. Person one uses reviewer-A.html; person two uses reviewer-B.html, on separate computers or separate copies. Use different reviewer IDs.
4. Each person reviews all thirty cases independently. Case order differs; case IDs match. There is no need for a VPN, API token, Python, server or internet connection.
5. Select clause status and affected agreement; enter value, pages, evidence, category attributes if present, policy applicability/outcome, reason and exposure declarations.
6. Select I have reviewed this case only after checking the source. The form checks field completeness and literal quotations, not semantic correctness.
7. Export progress (JSON) regularly. Use Import your own saved JSON to restore progress. Browser storage can be unavailable for local files, so keep exported backups. Reopening the same reviewer page with the same ID may restore local progress. Switching page or ID does not automatically transfer it.
8. When all forms pass, confirm the exposure declaration and use Export completed review. Keep each person's original JSON. Do not discuss answers until both files are exported. Return both JSON files, for example review-NYY-A.json and review-ABC-B.json. These filenames are examples, not required IDs.

The panel excludes five earlier assisted-pilot contracts. It deliberately includes short and complex development documents and is not a representative evaluation sample. Prior exposure is still possible; declare it per case. Exposed, assisted, discussed or incomplete cases are excluded from independent agreement metrics. If too few clean pairs remain, additional reviews will be needed rather than treating assisted work as independent.

Ambiguous is a legitimate source judgment, not a failure to finish. Absent requires inspecting the whole source, recording all physical pages and explaining the search. For uncertain text, check the full PDF; extracted text can be imperfect. Fields are in English because this is an English-taught course.

No human answers have been generated for you. No model outputs, CUAD answer spans, previous human annotations, credentials or reserved contracts are in this package. No agreement or kappa result exists until actual reviews are returned. The later analysis preserves originals and creates a separate adjudication record; matching labels alone do not establish correctness.

DATA: CUAD v1, The Atticus Project, CC BY 4.0. https://zenodo.org/records/4595826
''',encoding='utf-8')
    print(json.dumps({'contracts':len(contracts),'cases_per_reviewer':len(cases),'physical_source_pages':sum(len(c['pages']) for c in contracts),
        'assisted_contracts_excluded':len(excluded),'model_answers_in_interface':False,'human_labels_generated':0},indent=2))


if __name__=='__main__':build(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'review/independent-v1')
