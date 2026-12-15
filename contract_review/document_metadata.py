"""Source-grounded structural metadata, separate from frozen inference/retrieval.

No CUAD labels or model calls. Text, original chunk IDs and boundaries remain
identical to the frozen V2 reader. Multi-section chunks retain every overlap;
unknown structure is explicit rather than replaced with a guessed heading.
"""
import hashlib
import re
from pathlib import Path

from pypdf import PdfReader

from .documents import make_chunks,normalize,save_json,load_json
from .retrieval_v2 import read_pdf_v2

VERSION='source-structure-v1'
WORD_NUMBERS='ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE TEN ELEVEN TWELVE THIRTEEN FOURTEEN FIFTEEN SIXTEEN SEVENTEEN EIGHTEEN NINETEEN TWENTY FIRST SECOND THIRD FOURTH FIFTH SIXTH SEVENTH EIGHTH NINTH TENTH ELEVENTH TWELFTH THIRTEENTH FOURTEENTH FIFTEENTH SIXTEENTH SEVENTEENTH EIGHTEENTH NINETEENTH TWENTIETH'.split()
ID=r'(?:\d{1,3}(?:\.\d{1,3})*|'+ '|'.join(sorted(WORD_NUMBERS,key=len,reverse=True))+r'|[IVXLCDM]+|[A-Z])'
PREFIX=re.compile(r'^(ARTICLE|SECTION|EXHIBIT|SCHEDULE|APPENDIX)\s+('+ID+r')(?!\w)',re.I)
NUMBER=re.compile(r'^(\d{1,3}(?:\.\d{1,3}){0,4})([.)]?)(?:\s+|$)')
ROMAN=re.compile(r'^([IVXLCDM]{1,6})[.)]\s+',re.I)
LEGAL_TITLE=re.compile(r'\b(?:GOVERNING LAW|TERM AND|TERMINATION|CONFIDENTIALITY|INDEMNIFICATION|LIMITATION OF LIABILITY|ASSIGNMENT|ENTIRE AGREEMENT|DISPUTE RESOLUTION|NOTICES|DEFINITIONS)\b')


def compact_heading(line,prefix_end):
    """Use a literal title only when it is short; otherwise retain its identifier."""
    tail=line[prefix_end:].lstrip(' .:-')
    title=re.split(r'\.\s+',tail,maxsplit=1)[0].strip()
    if title and len(title)<=75 and not re.search(r'\b(?:shall|must|will|means|agrees|hereby|wishing)\b',title,re.I):
        # Keep an actual prefix substring rather than synthesizing heading text.
        pos=line.find(title,prefix_end)
        return line[:pos+len(title)].strip()
    return line[:prefix_end].strip()


def heading_lines(raw):
    """Recognize printed identifiers, including long clauses and Unicode spaces."""
    lines=[];raw_start=0
    for raw_line in raw.splitlines(keepends=True):
        text=normalize(raw_line)
        prefix=normalize(raw[:raw_start]);start=len(prefix)+bool(prefix)
        if text:lines.append((start,text))
        raw_start+=len(raw_line)
    normalized=normalize(raw)
    toc=bool(re.search(r'\bTABLE OF CONTENTS\b',normalized[:600],re.I))
    toc=toc or bool(lines and lines[0][1].upper()=='CONTENTS')
    structural_lines=[text for _,text in lines if PREFIX.match(text) or NUMBER.match(text)]
    numbered_entries=sum(bool(re.search(r'\s+\d{1,3}$',text)) for text in structural_lines)
    # A continuation page may omit TABLE OF CONTENTS but still consists of
    # dense heading/page-number entries. Do not treat those as body sections.
    toc=toc or bool(len(structural_lines)>=5 and numbered_entries>=5 and numbered_entries/len(structural_lines)>=.7)
    if toc:return [],'table_of_contents'
    if not normalized:return [],'empty_page'
    markers=[]
    for start,line in lines:
        if re.match(r'^(?:IN WITNESS WHEREOF|SIGNATURE PAGE|SIGNATURES)\b',line,re.I):
            markers.append({'start':start,'kind':'boundary','label':None,'source_heading':None})
            continue
        match=PREFIX.match(line)
        if match:
            tail=line[match.end():].lstrip(' .:-')
            # A sentence referring to an existing section is not its heading.
            if re.match(r'^(?:of|under|above|below|shall|is|applies|provides|hereof)\b',tail,re.I):continue
            kind=match.group(1).lower();label=compact_heading(line,match.end())
        else:
            match=NUMBER.match(line)
            if match:
                ident=match.group(1)
                if not match.group(2) and '.' not in ident:
                    tail=line[match.end():]
                    if int(ident)>60 or not tail or len(tail)>75 or not tail.isupper():continue
                kind='clause';label=compact_heading(line,match.end())
            else:
                match=ROMAN.match(line)
                if match:kind='clause';label=compact_heading(line,match.end())
                elif len(line)<=85 and line.isupper() and LEGAL_TITLE.search(line):kind='heading';label=line
                else:continue
        assert normalized[start:start+len(label)]==label,(start,label)
        markers.append({'start':start,'kind':kind,'label':label,'source_heading':label})
    # A printed article/section identifier and its next-line uppercase title
    # belong to one heading. Preserve the exact normalized source substring.
    consumed=set()
    for marker in markers:
        if marker['kind'] not in {'article','section','exhibit','schedule','appendix'}:continue
        idx=next(i for i,line in enumerate(lines) if line[0]==marker['start'])
        if idx+1>=len(lines):continue
        next_start,title=lines[idx+1]
        if len(title)<=85 and title.isupper() and not PREFIX.match(title) and not NUMBER.match(title):
            between=normalized[marker['start']+len(marker['label']):next_start]
            if not between.strip():
                marker['label']=normalized[marker['start']:next_start+len(title)]
                marker['source_heading']=marker['label'];consumed.add(next_start)
    return sorted([m for m in markers if m['start'] not in consumed],key=lambda m:m['start']),'text_page'


def structural_pages(raw_pages,contract_id):
    pages=[];active=None;parent=None;counter=0
    for page_num,raw in enumerate(raw_pages,1):
        text=normalize(raw);markers,quality=heading_lines(raw)
        if quality!='text_page':active=None;parent=None
        spans=[];position=0
        for marker in markers:
            if marker['start']>position:
                spans.append({'start':position,'end':marker['start'],'section_ref':active,'inherited_from_previous_page':bool(active and active['page']<page_num)})
            position=marker['start']
            if marker['kind']=='boundary':active=None;parent=None;continue
            counter+=1
            if marker['kind'] in {'article','section','exhibit','schedule','appendix','heading'}:parent=None
            active={'section_id':f'{contract_id}:structure:s{counter}','label':marker['label'],'kind':marker['kind'],
                    'page':page_num,'start':marker['start'],'source_heading':marker['source_heading'],'parent_section_id':parent['section_id'] if parent else None}
            if marker['kind'] in {'article','section','exhibit','schedule','appendix'}:parent=active
        if position<len(text):spans.append({'start':position,'end':len(text),'section_ref':active,'inherited_from_previous_page':bool(active and active['page']<page_num)})
        pages.append({'page':page_num,'text':text,'page_kind':quality,'markers':markers,'spans':spans})
    return pages


def enrich_chunks(pages,chunks):
    result=[]
    for chunk in chunks:
        page=pages[chunk['page']-1];overlaps=[]
        for span in page['spans']:
            start=max(chunk['start'],span['start']);end=min(chunk['end'],span['end'])
            if start<end:
                overlaps.append({'start':start,'end':end,'section':span['section_ref'],'inherited_from_previous_page':span['inherited_from_previous_page']})
        refs={s['section']['section_id']:s['section'] for s in overlaps if s['section']}
        has_unknown=any(s['section'] is None for s in overlaps)
        status='unknown' if not refs else 'partial' if has_unknown else 'single_section' if len(refs)==1 else 'multiple_sections'
        result.append({**chunk,'section':next(iter(refs.values()))['label'] if status=='single_section' else None,
                       'metadata_version':VERSION,'section_status':status,'section_refs':list(refs.values()),'section_spans':overlaps})
    return result


def build_document_metadata(pdf,contract_id):
    original=read_pdf_v2(pdf);reader=PdfReader(pdf,strict=False)
    raw_pages=[p.extract_text() or '' for p in reader.pages]
    pages=structural_pages(raw_pages,contract_id)
    assert [p['text'] for p in pages]==[p['text'] for p in original['pages']]
    chunks=make_chunks(original,contract_id,1800,350)
    for chunk in chunks:chunk['chunk_id']=chunk['chunk_id'].replace(':p',':v2:p',1)
    enhanced=enrich_chunks(pages,chunks)
    for before,after in zip(chunks,enhanced):
        for field in ['chunk_id','contract_id','page','start','end','text']:assert before[field]==after[field]
        assert after['text']==pages[after['page']-1]['text'][after['start']:after['end']]
        spans=after['section_spans']
        assert spans and spans[0]['start']==after['start'] and spans[-1]['end']==after['end']
        assert all(a['end']==b['start'] for a,b in zip(spans,spans[1:]))
        for section in after['section_refs']:
            origin=pages[section['page']-1]['text']
            assert origin[section['start']:section['start']+len(section['source_heading'])]==section['source_heading']
    return {'metadata_version':VERSION,'contract_id':contract_id,'document_sha256':original['document_sha256'],
            'frozen_v2_nonnull_single_section':sum(c['section'] is not None for c in chunks),'pages':pages,'chunks':enhanced}


def build_metadata_index(root,output=None):
    output=output or root/'data/processed/source-structure-v1';output.mkdir(parents=True,exist_ok=True)
    manifest=load_json(root/'data/manifest.json');rows=[];all_chunks=[]
    freeze=load_json(root/'config/final-evaluation-freeze.json')
    for name,expected in freeze['source_code_sha256'].items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=expected:raise ValueError('Frozen inference changed: '+name)
    for record in manifest['records']:
        data=build_document_metadata(root/record['pdf'],record['contract_id'])
        assert data['document_sha256']==record['pdf_sha256']
        save_json(output/(record['contract_id']+'.json'),data)
        items=data['chunks'];all_chunks.extend(items)
        rows.append({'contract_id':record['contract_id'],'split':record['split'],'pages':len(data['pages']),'chunks':len(items),
             'frozen_v2_single_section':data['frozen_v2_nonnull_single_section'],
             'single_section':sum(c['section_status']=='single_section' for c in items),
             'multiple_sections':sum(c['section_status']=='multiple_sections' for c in items),
             'partial':sum(c['section_status']=='partial' for c in items),'unknown':sum(c['section_status']=='unknown' for c in items)})
    total=len(all_chunks)
    summary={'metadata_version':VERSION,'documents':len(rows),'pages':sum(r['pages'] for r in rows),'chunks':total,
       'frozen_v2_single_section':sum(r['frozen_v2_single_section'] for r in rows),
       **{field:sum(r[field] for r in rows) for field in ['single_section','multiple_sections','partial','unknown']},
       'chunks_with_any_source_grounded_section':sum(bool(c['section_refs']) for c in all_chunks),
       'original_text_chunk_ids_pages_offsets_unchanged':True,'model_calls':0,
       'scope':'Companion structural index only; frozen retrieval, model prompts, predictions and benchmark scores are unchanged. Coverage is not heading accuracy.',
       'per_document':rows}
    save_json(output/'summary.json',summary)
    evaluate_metadata_quality(root,output)
    return summary


def evaluate_metadata_quality(root,index_dir):
    """Reproduce declared development spot checks, not whole-corpus accuracy."""
    import html
    fixture=load_json(root/'config/document-quality-checks.json');results=[]
    canonical=lambda value:re.sub(r'[^a-z0-9]','',value.lower())
    total=0;passed=0
    for check in fixture['checks']:
        data=load_json(index_dir/(check['contract_id']+'.json'));page=data['pages'][check['page']-1]
        headings=[m['label'] for m in page['markers'] if m['label']]
        tests=[{'kind':'page_kind','reference':check['page_kind'],'passed':page['page_kind']==check['page_kind']}]
        for expected in check['headings']:
            tests.append({'kind':'heading_prefix','reference':expected,'passed':any(canonical(label).startswith(canonical(expected)) for label in headings)})
        for phrase in check['body_phrases']:
            tests.append({'kind':'normalized_phrase_preservation','reference':phrase,'passed':canonical(phrase) in canonical(page['text'])})
        if check['page_kind']=='table_of_contents':tests.append({'kind':'toc_entries_not_body_sections','reference':'no structural body heading on TOC page','passed':not headings})
        results.append({**check,'recognized_headings':headings,'tests':tests})
        total+=len(tests);passed+=sum(t['passed'] for t in tests)
    summary=load_json(index_dir/'summary.json')
    report={'version':'document-quality-v1','reference_origin':fixture['reference_origin'],'development_pages_checked':len(results),
        'checks':total,'passed':passed,'all_checks_passed':passed==total,'corpus_metadata':summary,'page_checks':results,
        'all_original_chunk_text_ids_pages_offsets_preserved':True,
        'limitation':'Purposive development spot checks used to develop this structural index; not independent human labels, CER, representative parsing accuracy or new model-quality results.'}
    dest=root/'runs/document-quality-v1';save_json(dest/'summary.json',report)
    def table(head,rows):
        return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+html.escape(str(c))+'</th>' for c in head)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+html.escape(str(c))+'</td>' for c in row)+'</tr>' for row in rows)+'</tbody></table></div>'
    rows=[[r['contract_id'],r['page'],r['page_kind'],sum(t['passed'] for t in r['tests']),len(r['tests']),'; '.join(r['recognized_headings'])] for r in results]
    body=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Document structure and parsing quality</title><style>body{{font:16px/1.65 system-ui;background:#f1f5f9;color:#17304a;margin:0}}main{{max-width:1080px;margin:30px auto;background:white;padding:32px}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{text-align:left;vertical-align:top;padding:10px;border-bottom:1px solid #d9e2eb}}th{{background:#edf2f7}}.scroll{{overflow:auto}}img{{max-width:100%}}code{{overflow-wrap:anywhere}}h2{{margin-top:30px}}a{{color:#08639b}}</style></head><body><main>
<h1>Document structure and parsing quality</h1><p>Contract Review Assistant · 6 December 2026 · source-structure-v1</p>
<p>A companion metadata index provides source-grounded headings, parent identifiers, physical pages, offsets, cross-page continuation and every section overlap in a chunk. Frozen PDF text, original chunk IDs/boundaries, retrieval, model inputs and predictions are unchanged. The reserved 59/60 result belongs to that original frozen model pipeline.</p>
<h2>Corrected baseline and improved metadata</h2>
<p>The earlier 137/1,334 (10.3%) figure used the legacy B0 reader with V2-size chunks. The actual frozen V2 reader has {summary['frozen_v2_single_section']}/1,334 (16.0%) chunks with a single non-null section label. Both readers are retained. These are metadata-availability figures, not recognition accuracy.</p>
{table(['Measure','Chunks'],[['Original frozen V2: single label',summary['frozen_v2_single_section']],['New: one source-grounded section',summary['single_section']],['New: multiple source-grounded sections',summary['multiple_sections']],['New: partial, with an unknown segment',summary['partial']],['New: unknown structure',summary['unknown']],['New: at least one source-grounded section',summary['chunks_with_any_source_grounded_section']],['Total, unchanged',summary['chunks']]])}
<p>Multi-section chunks keep an explicit list of source headings and intersection spans instead of claiming one heading. Contents pages, preambles, signatures and unrecognized text remain explicitly unknown where appropriate. Coverage is not inflated by inventing generic section names. Each of the 40 source PDFs is hash-verified; the 660-page index verifies original text and chunk offsets and every heading's literal source location.</p>
<h2>Visual development spot checks</h2><p>{passed}/{total} declared checks passed on {len(results)} development pages: page kind, heading prefixes, selected quantity/date/body phrases and rejection of contents entries as body sections. References were recorded from assistant visual inspection of rendered originals, and were used during development of this structural index. They are not independent student annotations or heldout accuracy estimates. Punctuation/whitespace-insensitive phrase checks are not character error rate.</p>
{table(['Contract','Physical page','Page kind','Passed','Checks','Recognized headings'],rows)}
<p>Directory continuation pages without a repeated TABLE OF CONTENTS title are recognized by dense heading/page-number entries. Long numbered clauses, nonbreaking spaces, standalone numeric identifiers, Roman article numbers, word-form section numbers and titles on separate lines are supported. Address/year lines and inline section references are excluded by the covered guards.</p>
<h2>Reproduce</h2><pre>python -m contract_review document-metadata</pre><p>The command rebuilds <code>data/processed/source-structure-v1/</code> and <code>runs/document-quality-v1/</code> from included PDFs without a model, key or VPN. It verifies the original inference freeze. The regular offline reproduction command also runs this stage when the quality fixture is included.</p>
<h2>Source pages and limitations</h2><p>No OCR or universal layout/table reconstruction is claimed. Some sections remain unidentified, inheritance can still be imperfect on unseen structures, and source numbering itself can be inconsistent. A section ID establishes location, not legal meaning. Scanned PDFs without usable text still require OCR or explicit failure handling.</p>'''
    for check in results:
        body+=f'<details><summary>{check["contract_id"]}: physical page {check["page"]}</summary><p><a href="../../data/raw/{check["contract_id"]}.pdf#page={check["page"]}">Original PDF</a></p><img alt="Original development PDF page visually inspected for parsing checks" src="../../docs/document-quality/assets/{check["image"]}"></details>'
    body+='<p>CUAD source documents: The Atticus Project, CC BY 4.0; original attribution is in data/CUAD_README.txt.</p></main></body></html>'
    (dest/'report.html').write_text(body,encoding='utf-8')
    if passed!=total:raise ValueError('A declared document-quality check failed; inspect runs/document-quality-v1/summary.json')
    return report
