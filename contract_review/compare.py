"""Audit imported V1 calls and compare frozen B0/V1 development predictions."""
import hashlib
import html
import json
import math
import random
import shutil
import statistics
import zipfile
from collections import Counter
from pathlib import Path

from .documents import load_json, normalize, read_pdf, save_json
from .evaluation import aggregate, score_case
from .schema import CATEGORIES, ReviewReport


def paired_contract_bootstrap(b0_rows: list[dict], v1_rows: list[dict], iterations=10000) -> dict:
    before = {r['case_id']: r for r in b0_rows}
    after = {r['case_id']: r for r in v1_rows}
    if set(before) != set(after):
        raise ValueError('Paired evaluation requires the same cases')
    grouped = {}
    for case_id, row in after.items():
        grouped.setdefault(row['contract_id'], []).append(int(row['presence_correct']) - int(before[case_id]['presence_correct']))
    values = [statistics.mean(rows) for _, rows in sorted(grouped.items())]
    rng = random.Random(20261204)
    samples = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(iterations))
    return {'metric': 'V1 minus B0 clause-presence agreement', 'resampling_unit': 'contract',
            'iterations': iterations, 'seed': 20261204, 'delta': statistics.mean(values),
            'percentile_95_interval': [samples[math.floor(.025*(iterations-1))], samples[math.ceil(.975*(iterations-1))]],
            'note': 'Development-set uncertainty only; not a generalization claim.'}


def failure_rows(cid: str, gold: dict, error: str) -> list[dict]:
    return [{'case_id': f'{cid}:{c}', 'contract_id': cid, 'category': c,
             'gold_answerable': gold[f'{cid}:{c}']['is_answerable'], 'candidate_detected': False,
             'presence_correct': False, 'normalized_gold_span_contained_at_5': False if gold[f'{cid}:{c}']['is_answerable'] else None,
             'best_span_token_f1': 0.0, 'status': 'parse_error', 'policy_status': 'unknown', 'quote': '',
             'gold_spans': gold[f'{cid}:{c}']['gold_spans'], 'reference_attribute_text': gold[f'{cid}:{c}']['reference_attribute_text'],
             'citation_pages': [], 'retrieved_chunk_ids': [], 'error': error} for c in CATEGORIES]


def compare_v1(root: Path, archive: Path, input_dir: Path | None = None, output: Path | None = None) -> dict:
    input_dir = input_dir or root / 'tools/v1-batch'
    output = output or root / 'runs/B0-V1-dev'
    output.mkdir(parents=True, exist_ok=True)
    manifest_path = input_dir / 'batch-manifest.json'
    manifest = load_json(manifest_path)
    gold = {r['case_id']:r for r in map(json.loads,(root/'data/gold/dev.jsonl').read_text(encoding='utf-8').splitlines())}
    baseline_path = root/'runs/B0-dev/predictions.jsonl'
    if not baseline_path.exists():
        baseline_path = root/'results/B0-dev/predictions.jsonl'
    b0_rows = list(map(json.loads,baseline_path.read_text(encoding='utf-8').splitlines()))
    if len(gold) != 60 or len(b0_rows) != 60:
        raise ValueError('Expected sixty frozen development cases')
    rows, reports, calls, audit = [], [], [], []
    usage = Counter()
    citation_count = 0
    with zipfile.ZipFile(archive) as z:
        if sum(info.file_size for info in z.infolist()) > 100_000_000:
            raise ValueError('Archive is larger than the allowed result import size')
        if len(z.namelist()) != len(set(z.namelist())) or z.testzip() is not None:
            raise ValueError('Archive is corrupt or contains duplicate members')
        batch = json.loads(z.read('batch-summary.json'))
        if batch['manifest_sha256'] != hashlib.sha256(manifest_path.read_bytes()).hexdigest():
            raise ValueError('The result archive belongs to a different batch manifest')
        for entry in manifest['contracts']:
            cid = entry['contract_id']
            try:
                data_path = input_dir / entry['input_file']
                if hashlib.sha256(data_path.read_bytes()).hexdigest() != entry['input_sha256']:
                    raise ValueError('Frozen request input was modified')
                data = load_json(data_path)
                run = json.loads(z.read('contracts/' + cid + '.json'))
                report = ReviewReport.model_validate(run['report'])
                if run['model'] != manifest['model'] or run['prompt_version'] != manifest['prompt_version']:
                    raise ValueError('Model or prompt version differs from the manifest')
                if run['input_sha256'] != entry['input_sha256'] or report.contract_id != cid:
                    raise ValueError('Input checksum or contract ID mismatch')
                document = read_pdf(root/'data/raw'/report.source_pdf)
                if report.document_sha256 != entry['document_sha256'] or document['document_sha256'] != entry['document_sha256']:
                    raise ValueError('Source PDF checksum mismatch')
                pages = {p['page']:p['text'] for p in document['pages']}
                requests = {r['category']:r for r in data['requests']}
                contract_rows = []
                contract_citations = 0
                for finding in report.findings:
                    context = requests[finding.category]
                    chunks = {c['chunk_id']:c for c in context['chunks']}
                    for evidence in finding.evidence:
                        chunk = chunks[evidence.chunk_id]
                        if evidence.page != chunk['page'] or normalize(evidence.quote) not in normalize(chunk['text']) or normalize(evidence.quote) not in pages[evidence.page]:
                            raise ValueError('Citation failed source-page/chunk verification')
                        contract_citations += 1
                    row = score_case(finding.model_dump(), context['chunks'], gold[f'{cid}:{finding.category}'])
                    row['contract_title'] = data['contract_title']
                    contract_rows.append(row)
                if report.model_calls != len(run['calls']):
                    raise ValueError('Reported model-call count differs from the trace')
                for call in run['calls']:
                    context = requests[call['category']]
                    if call['request']['messages'][:2] != context['messages'] or call['request']['model'] != manifest['model']:
                        raise ValueError('Call trace does not use the frozen prompt/context')
                    if call['response_body']:
                        envelope = json.loads(call['response_body'])
                        for key in ('prompt_tokens','completion_tokens','total_tokens'):
                            usage[key] += envelope.get('usage',{}).get(key,0)
                    calls.append(call)
                rows.extend(contract_rows)
                reports.append(report.model_dump(mode='json'))
                citation_count += contract_citations
                audit.append({'contract_id':cid,'status':'passed','citations':contract_citations})
            except Exception as exc:
                error = f'{type(exc).__name__}: {exc}'
                rows.extend(failure_rows(cid,gold,error))
                audit.append({'contract_id':cid,'status':'failed','error':error})
    before = {r['case_id']:r for r in b0_rows}
    changes = [{'case_id':r['case_id'],'b0_correct':before[r['case_id']]['presence_correct'],'v1_correct':r['presence_correct']}
               for r in rows if before[r['case_id']]['presence_correct'] != r['presence_correct']]
    summary = {'scope':'Twenty development contracts, sixty paired cases. CUAD references are unchanged; reserved tests are untouched.',
               'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
               'contracts_expected':20,'contracts_audited':len(reports),'cases':len(rows),
               'primary_metric':'Agreement with CUAD clause-presence labels, based on whether candidate evidence is returned. Not legal-review accuracy.',
               'B0':aggregate(b0_rows),'V1':aggregate(rows),
               'by_category':{c:{'B0':aggregate([r for r in b0_rows if r['category']==c]),'V1':aggregate([r for r in rows if r['category']==c])} for c in CATEGORIES},
               'paired_changes':{'improved':sum(not c['b0_correct'] and c['v1_correct'] for c in changes),'regressed':sum(c['b0_correct'] and not c['v1_correct'] for c in changes),'cases':changes},
               'paired_bootstrap':paired_contract_bootstrap(b0_rows,rows),
               'calls':len(calls),'repair_calls':sum(c['attempt']>1 for c in calls),
               'http_failures':sum(c['http_status']!=200 for c in calls),'usage':dict(usage),
               'literal_citations_verified':citation_count,'literal_citation_match_rate':1.0 if citation_count else None,
               'recommendations':dict(Counter(r['recommendation'] for r in reports)),
               'v1_model_validation_latency_p50_s':statistics.median(r['latency_s'] for r in reports) if reports else None,
               'new_batch_wall_time_s':batch['wall_time_excluding_token_entry_s'],
               'new_model_calls_in_batch':batch['new_model_calls_this_invocation'],
               'reused_pilot_contracts':batch['reused_contracts_this_invocation'],
               'model_call_fee_usd':sum(r['model_cost_usd'] for r in reports),
               'limitations':['Development metrics only; not heldout performance.',
                   'Clause-presence agreement does not establish attribute, notice-relation, or policy correctness.',
                   'Literal citation matching does not establish semantic support.',
                   'V1 parsing/retrieval were precomputed; latency is not directly comparable with B0 end-to-end latency.',
                   'Complete within scope is a program status, not a correctness guarantee or contract approval.',
                   'Independent policy gold labels, LLM-judge calibration, V2, and security before/after evaluation remain outstanding.']}
    catalog_path = root/'docs/v1-semantic-review.json'
    if catalog_path.exists():
        catalog = load_json(catalog_path)
        if catalog.get('archive_sha256') == summary['archive_sha256']:
            summary['semantic_review'] = catalog
    save_json(output/'summary.json',summary)
    save_json(output/'audit.json',audit)
    save_json(output/'V1-reports.json',reports)
    save_json(output/'run-manifest.json',{
        'gold_sha256':hashlib.sha256((root/'data/gold/dev.jsonl').read_bytes()).hexdigest(),
        'b0_predictions_sha256':hashlib.sha256(baseline_path.read_bytes()).hexdigest(),
        'batch_manifest_sha256':hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        'compare_code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'input_sha256':{e['contract_id']:e['input_sha256'] for e in manifest['contracts']}})
    (output/'V1-predictions.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
    save_json(output/'reference-disagreements.json',[r for r in rows if not r['presence_correct']])
    archive_dir=root/'runs/V1-dev'/summary['archive_sha256'][:12]
    archive_dir.mkdir(parents=True,exist_ok=True)
    if archive.resolve()!=(archive_dir/'imported-results.zip').resolve():
        shutil.copy2(archive,archive_dir/'imported-results.zip')
    write_comparison_html(output/'report.html',summary,rows,root)
    return summary


def write_comparison_html(path: Path, summary: dict, rows: list[dict], root: Path):
    esc=lambda value:html.escape(str(value))
    percent=lambda x:'N/A' if x is None else f'{x:.1%}'
    metrics=[('Clause-presence agreement','candidate_presence_accuracy'),('Candidate precision','candidate_precision'),
             ('Candidate recall','candidate_recall'),('Correct no-candidate rate on unanswerable cases','correct_no_candidate_rate'),
             ('Normalized gold-span containment@5','normalized_gold_span_containment_at_5'),('Mean span token F1 on answerable cases','mean_best_span_token_f1_answerable')]
    table=''.join(f'<tr><td>{name}</td><td>{percent(summary["B0"][key])}</td><td>{percent(summary["V1"][key])}</td></tr>' for name,key in metrics)
    categories=''.join(f'<tr><td>{esc(c)}</td><td>{percent(m["B0"]["candidate_presence_accuracy"])}</td><td>{percent(m["V1"]["candidate_presence_accuracy"])}</td></tr>' for c,m in summary['by_category'].items())
    differences=''.join(f'<details><summary>{esc(r["case_id"])}</summary><p>CUAD answerable: {r["gold_answerable"]}; V1 status: {esc(r["status"])}.</p><p>Predicted evidence: {esc(r["quote"] or "None")}</p><p>Reference spans: {esc(r["gold_spans"])}</p></details>' for r in rows if not r['presence_correct'])
    limits=''.join('<li>'+esc(x)+'</li>' for x in summary['limitations'])
    ci=summary['paired_bootstrap']['percentile_95_interval']
    before_correct=round(summary['B0']['candidate_presence_accuracy']*summary['cases'])
    after_correct=round(summary['V1']['candidate_presence_accuracy']*summary['cases'])
    changes=summary['paired_changes']
    review=summary.get('semantic_review',{})
    semantic_items=''.join('<li>'+esc(item['finding'])+'</li>' for item in review.get('issues',[]))
    semantic_html=('<ul>'+semantic_items+'</ul><p>These are assistant development error-analysis findings tied to this archive checksum. They are not independent human gold annotations. CUAD labels remain unchanged.</p>') if semantic_items else '<p>No reviewed semantic-error catalog is attached to this archive. Clause-presence metrics alone do not establish semantic correctness.</p>'
    path.write_text(f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>B0 vs V1 Development Evaluation</title><style>body{{font:16px/1.65 'Segoe UI',Arial,sans-serif;max-width:1080px;margin:36px auto;padding:0 22px;color:#18324b}}table{{border-collapse:collapse;width:100%;margin:18px 0}}th,td{{border:1px solid #c3d0df;padding:11px;text-align:left}}.note,details{{padding:16px;background:#f1f5fa;border:1px solid #d2dce7;border-radius:7px;margin:15px 0}}summary{{cursor:pointer}}p{{overflow-wrap:anywhere}}</style>
<h1>B0 vs V1: Development Evaluation</h1><p class="note">{summary['contracts_expected']} contracts and {summary['cases']} paired category cases. Under the unchanged CUAD reference labels, clause-presence agreement is {before_correct}/{summary['cases']} ({percent(summary['B0']['candidate_presence_accuracy'])}) for B0 and {after_correct}/{summary['cases']} ({percent(summary['V1']['candidate_presence_accuracy'])}) for V1. This metric is not legal-review accuracy.</p>
<h2>Paired metrics</h2><table><tr><th>Metric</th><th>B0</th><th>V1</th></tr>{table}</table><p>{changes['improved']} cases improve and {changes['regressed']} regress. Contract-level paired bootstrap: delta {summary['paired_bootstrap']['delta']*100:+.1f} percentage points; 95% percentile interval [{ci[0]*100:.1f}, {ci[1]*100:.1f}] percentage points (10,000 resamples, seed 20261204). This describes development-set uncertainty.</p>
<h2>Clause-presence agreement by category</h2><table><tr><th>Category</th><th>B0</th><th>V1</th></tr>{categories}</table>
<h2>Operational results</h2><p>{summary['contracts_audited']}/{summary['contracts_expected']} reports passed schema, input-checksum, document-checksum, and citation audits. {summary['calls']} recorded model calls, {summary['repair_calls']} repair calls, {summary['http_failures']} HTTP failures. {summary['literal_citations_verified']} literal source citations verified.</p><p>Tokens: {summary['usage'].get('prompt_tokens',0)} prompt + {summary['usage'].get('completion_tokens',0)} completion = {summary['usage'].get('total_tokens',0)} total. The batch made {summary['new_model_calls_in_batch']} new calls and reused {summary['reused_pilot_contracts']} prior contract run(s). Course model-call fee: USD {summary['model_call_fee_usd']:.2f}.</p><p>Median model/validation time per contract: {summary['v1_model_validation_latency_p50_s'] or 0:.3f} seconds. New batch wall time: {summary['new_batch_wall_time_s']:.3f} seconds. Parsing/retrieval were precomputed.</p><p>Program recommendations: {esc(summary['recommendations'])}. A complete report is not necessarily correct.</p>
<h2>Disagreements with CUAD presence labels</h2>{differences}
<h2>Semantic errors beyond the primary metric</h2>{semantic_html}
<h2>V2 priorities</h2><ol><li>Preserve target-agreement identity and distinguish fixed renewal, finite extensions, and indefinite continuation.</li><li>Add explicit repetition counts, notice event types, and temporal operators; check extracted operators against quoted evidence.</li><li>Expand notice retrieval with renewal/term context and adjacent chunks, and repair section metadata.</li><li>Keep the same development cases and report both gains and regressions. Then complete heldout, judge-calibration, tool-contract, and safety requirements.</li></ol>
<h2>Limits</h2><ul>{limits}</ul><p>Data: <a href="https://zenodo.org/records/4595826">CUAD v1, The Atticus Project, CC BY 4.0</a>. All company rules are fictional preferences.</p></html>''',encoding='utf-8')
