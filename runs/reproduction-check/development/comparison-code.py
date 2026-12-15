"""Audit frozen V2 responses, replay validation offline, and retain all paired cases."""
import hashlib
import html
import json
import os
import shutil
import statistics
import subprocess
import zipfile
from collections import Counter
from pathlib import Path

from .compare import failure_rows, paired_contract_bootstrap
from .documents import load_json, normalize, read_pdf, save_json
from .evaluation import aggregate, score_case
from .schema import CATEGORIES, ReviewReport


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def score_v2_finding(finding, request, gold):
    """Score top five only; a failed case stays incorrect even when gold is absent."""
    row = score_case(finding, request['retrieval_top5'], gold)
    if finding['status'] == 'parse_error':
        row.update(presence_correct=False, error=finding['reason'])
    return row


def paired_changes(before, after):
    a = {r['case_id']: r for r in before}; b = {r['case_id']: r for r in after}
    if set(a) != set(b):
        raise ValueError('Comparison requires identical case IDs')
    changed = [{'case_id': key, 'before_correct': a[key]['presence_correct'], 'after_correct': b[key]['presence_correct']}
               for key in sorted(a) if a[key]['presence_correct'] != b[key]['presence_correct']]
    return {'improved': sum(not r['before_correct'] and r['after_correct'] for r in changed),
            'regressed': sum(r['before_correct'] and not r['after_correct'] for r in changed), 'cases': changed}


def compare_v2(root: Path, archive: Path, input_dir=None, output=None, *, prompt_version='v2.0'):
    if prompt_version not in ('v2.0', 'v2.1'):
        raise ValueError('Unsupported V2 prompt revision')
    corrected = prompt_version == 'v2.1'
    label, prefix = ('V2.1', 'V21') if corrected else ('V2', 'V2')
    input_dir = input_dir or root / ('tools/v21-batch' if corrected else 'tools/v2-batch')
    output = output or root / ('runs/B0-V1-V2-V21-dev' if corrected else 'runs/B0-V1-V2-dev')
    output.mkdir(parents=True, exist_ok=True)
    manifest_path = input_dir / 'batch-manifest.json'; manifest = load_json(manifest_path)
    if (manifest['version'], manifest['prompt_version'], manifest['contract_count'], manifest['case_count']) != ('V2', prompt_version, 20, 60):
        raise ValueError('Unexpected frozen V2 manifest')
    for name, expected in manifest['code_sha256'].items():
        if sha(input_dir / name) != expected:
            raise ValueError('Frozen V2 validator/runner changed: ' + name)
    gold_path = root / 'data/gold/dev.jsonl'
    gold = {r['case_id']: r for r in map(json.loads, gold_path.read_text(encoding='utf-8').splitlines())}
    b0_path = root / 'runs/B0-dev/predictions.jsonl'
    v1_dir = root / 'runs/B0-V1-dev'; v1_path = v1_dir / 'V1-predictions.jsonl'
    v1_receipt = load_json(v1_dir / 'run-manifest.json')
    if sha(gold_path) != v1_receipt['gold_sha256'] or sha(b0_path) != v1_receipt['b0_predictions_sha256']:
        raise ValueError('CUAD references or frozen B0 results differ from the V1 comparison')
    before = {'B0': list(map(json.loads, b0_path.read_text(encoding='utf-8').splitlines())),
              'V1': list(map(json.loads, v1_path.read_text(encoding='utf-8').splitlines()))}
    if corrected:
        old_dir = root / 'runs/B0-V1-V2-dev'
        old_receipt = load_json(old_dir / 'run-manifest.json')
        if (old_receipt['gold_sha256'] != sha(gold_path) or old_receipt['b0_predictions_sha256'] != sha(b0_path) or
                old_receipt['v1_predictions_sha256'] != sha(v1_path)):
            raise ValueError('Frozen V2 comparison uses different references or baseline predictions')
        if any(a['status'] != 'passed' for a in load_json(old_dir / 'audit.json')):
            raise ValueError('Frozen V2 audit contains failed imports')
        before['V2'] = list(map(json.loads, (old_dir / 'V2-predictions.jsonl').read_text(encoding='utf-8').splitlines()))
    expected_cases = {f"{e['contract_id']}:{c}" for e in manifest['contracts'] for c in CATEGORIES}
    if len(expected_cases) != 60 or expected_cases != set(gold) or any({r['case_id'] for r in rows} != expected_cases or len(rows) != 60 for rows in before.values()):
        raise ValueError('Expected the same sixty development cases across all versions')
    records = []
    with zipfile.ZipFile(archive) as z:
        expected_members = {'batch-summary.json'} | {f"contracts/{e['contract_id']}.json" for e in manifest['contracts']}
        if (len(z.namelist()) != len(expected_members) or set(z.namelist()) != expected_members or
                sum(i.file_size for i in z.infolist()) > 100_000_000 or z.testzip() is not None):
            raise ValueError('Unexpected, oversized or corrupt result archive')
        batch = json.loads(z.read('batch-summary.json'))
        if batch['manifest_sha256'] != sha(manifest_path):
            raise ValueError('Archive does not match the frozen V2 manifest')
        for entry in manifest['contracts']:
            path = input_dir / entry['input_file']
            if sha(path) != entry['input_sha256']:
                raise ValueError('Frozen request changed: ' + entry['contract_id'])
            records.append({'entry': entry, 'input': load_json(path),
                            'run': json.loads(z.read(f"contracts/{entry['contract_id']}.json"))})
    save_json(output / 'replay-inputs.json', records)
    powershell = Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    result = subprocess.run([str(powershell), '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
        str(root / 'scripts/replay_v2.ps1'), '-CoreFile', str((input_dir / 'V2-Core.ps1').resolve()),
        '-InputFile', str((output / 'replay-inputs.json').resolve()), '-OutputFile', str((output / 'replay.json').resolve())],
        capture_output=True, timeout=60)
    if result.returncode:
        raise ValueError('Offline validator replay failed: ' + result.stderr.decode('utf-8', errors='replace')[:1500])
    replays = {r['contract_id']: r for r in load_json(output / 'replay.json')}
    rows = []; reports = []; audit = []; calls = []; usage = Counter(); citation_count = 0
    for record in records:
        entry, data, run = record['entry'], record['input'], record['run']; cid = entry['contract_id']
        try:
            report = ReviewReport.model_validate(run['report']); replay = replays[cid]
            if (report.version != 'V2' or run['model'] != manifest['model'] or run['prompt_version'] != manifest['prompt_version'] or
                    run['input_sha256'] != entry['input_sha256'] or report.contract_id != cid or run['error']):
                raise ValueError('Run identity, model, prompt, checksum or transport mismatch')
            if report.model_dump()['findings'] != replay['findings']:
                raise ValueError('Saved findings differ from replay of raw responses')
            document = read_pdf(root / 'data/raw' / f'{cid}.pdf')
            if report.document_sha256 != entry['document_sha256'] or document['document_sha256'] != entry['document_sha256']:
                raise ValueError('Source PDF changed')
            pages = {p['page']: p['text'] for p in document['pages']}
            requests = {q['category']: q for q in data['requests']}
            if report.model_calls != len(run['calls']) or not 3 <= len(run['calls']) <= 6:
                raise ValueError('Invalid model-call count')
            if run['tools'][:3] != data['preparation_tool_calls']:
                raise ValueError('Precomputed retrieval traces changed')
            recorded_tools = [{k: t[k] for k in ('tool', 'tool_version', 'stage', 'input', 'output', 'error')} for t in run['tools'][3:]]
            replay_tools = [{k: t[k] for k in ('tool', 'tool_version', 'stage', 'input', 'output', 'error')} for t in replay['tools']]
            if recorded_tools != replay_tools:
                raise ValueError('Structured rule traces differ from offline replay')
            contract_rows = []; contract_calls = []; contract_usage = Counter(); citations = 0
            expected_order = []
            for finding in report.findings:
                q = requests[finding.category]
                category_calls = [c for c in run['calls'] if c['category'] == finding.category]
                if [c['attempt'] for c in category_calls] not in ([1], [1, 2]):
                    raise ValueError('Unexpected category call sequence')
                expected_order += [(finding.category, c['attempt']) for c in category_calls]
                for i, call in enumerate(category_calls):
                    raw = json.loads(call['response_body'])
                    expected_messages = q['messages']
                    if i:
                        first = category_calls[0]
                        if not first['validation_error']:
                            raise ValueError('Repair without a failed first extraction')
                        first_text = json.loads(first['response_body'])['choices'][0]['message']['content']
                        expected_messages = expected_messages + [{'role': 'assistant', 'content': first_text}, {'role': 'user',
                            'content': 'The response failed validation: ' + first['validation_error'] + '. Return a corrected JSON object with every required field, using only the same supplied chunks. Do not invent evidence.'}]
                    payload = call['request']
                    if (payload['messages'] != expected_messages or payload['model'] != manifest['model'] or payload['temperature'] != 0 or
                            payload['max_tokens'] != 2048 or payload['chat_template_kwargs']['enable_thinking'] is not False or
                            call['http_status'] != 200 or call['transport_error']):
                        raise ValueError('Request/transport trace differs from frozen configuration')
                    replay_attempt = next(t for t in replay['attempts'] if t['category'] == call['category'] and t['attempt'] == call['attempt'])
                    if replay_attempt['error'] != call['validation_error']:
                        raise ValueError('Validation errors differ from replay')
                    contract_calls.append(call)
                    contract_usage.update({k: raw.get('usage', {}).get(k, 0) for k in ('prompt_tokens', 'completion_tokens', 'total_tokens')})
                chunks = {c['chunk_id']: c for c in q['chunks']}
                for ev in finding.evidence:
                    if ev.page != chunks[ev.chunk_id]['page'] or normalize(ev.quote) not in normalize(chunks[ev.chunk_id]['text']) or normalize(ev.quote) not in pages[ev.page]:
                        raise ValueError('Citation does not match source chunk and physical page')
                    citations += 1
                row = score_v2_finding(finding.model_dump(), q, gold[f'{cid}:{finding.category}'])
                row['contract_title'] = data['contract_title']; contract_rows.append(row)
            if expected_order != [(c['category'], c['attempt']) for c in run['calls']]:
                raise ValueError('Unexpected global call order')
            rows.extend(contract_rows); reports.append(report.model_dump()); calls.extend(contract_calls); usage.update(contract_usage); citation_count += citations
            audit.append({'contract_id': cid, 'status': 'passed', 'raw_response_replay': 'matched', 'citations': citations,
                          'parse_error_cases': sum(f.status == 'parse_error' for f in report.findings)})
        except Exception as exc:
            message = f'{type(exc).__name__}: {exc}'
            rows.extend(failure_rows(cid, gold, message)); audit.append({'contract_id': cid, 'status': 'failed', 'error': message})
    versions = {**before, label: rows}
    comparisons = {}
    for earlier in before:
        bootstrap = paired_contract_bootstrap(versions[earlier], rows)
        bootstrap['metric'] = f'{label} minus {earlier} clause-presence agreement'
        comparisons[f'{earlier}_to_{label}'] = {'changes': paired_changes(versions[earlier], rows), 'bootstrap': bootstrap}
    summary = {'scope': 'Same twenty development contracts and sixty cases. CUAD labels unchanged; reserved tests untouched.',
        'evaluated_revision': label, 'prompt_version': prompt_version,
        'primary_metric': 'Agreement with CUAD clause-presence labels, based on evidence returned; not legal-review accuracy.',
        'archive_sha256': sha(archive), 'contracts_audited': len(reports), 'contracts_with_no_parse_errors': sum(not a.get('parse_error_cases') for a in audit if a['status'] == 'passed'),
        'versions': {v: aggregate(r) for v, r in versions.items()},
        'by_category': {c: {v: aggregate([r for r in records if r['category'] == c]) for v, records in versions.items()} for c in CATEGORIES},
        'comparisons': comparisons, 'calls': len(calls), 'repair_calls': sum(c['attempt'] > 1 for c in calls),
        'rejected_extraction_attempts': sum(bool(c['validation_error']) for c in calls), 'http_failures': sum(c['http_status'] != 200 for c in calls),
        'usage': dict(usage), 'literal_citations_verified': citation_count, 'recommendations': dict(Counter(r['recommendation'] for r in reports)),
        'model_validation_latency_p50_s': statistics.median(r['latency_s'] for r in reports) if reports else None,
        'batch_wall_time_s': batch['wall_time_excluding_token_entry_s'], 'policy_status_counts': dict(Counter(f['policy_status'] for r in reports for f in r['findings'])),
        'notice_present_without_duration': [r['contract_id'] for r in reports if r['findings'][2]['status'] == 'present' and r['findings'][2]['attributes']['duration_value'] is None],
        'limitations': ['Development-set results; no held-out generalization claim.', 'Presence agreement, literal citations and token overlap do not establish correct attributes or policy decisions.',
            'V2 top-five retrieval is scored separately from its larger generation pack.', 'All parse-error cases remain in the denominator and count as incorrect.',
            'Program completeness is not correctness. Policy applicability changed between V1 and V2; no policy-accuracy comparison is claimed.',
            'Model/validation timing excludes precomputed parsing and retrieval; do not compare it directly with B0 end-to-end latency.',
            'Error analysis is assistant review, not independent human labels. Judge calibration, security before/after and reserved evaluation remain pending.']}
    save_json(output / 'summary.json', summary); save_json(output / 'audit.json', audit); save_json(output / f'{prefix}-reports.json', reports)
    (output / f'{prefix}-predictions.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
    save_json(output / 'reference-disagreements.json', [r for r in rows if not r['presence_correct']])
    save_json(output / 'run-manifest.json', {'archive_sha256': sha(archive), 'gold_sha256': sha(gold_path), 'b0_predictions_sha256': sha(b0_path),
        'v1_predictions_sha256': sha(v1_path), 'v1_summary_sha256': sha(v1_dir / 'summary.json'), 'v2_manifest_sha256': sha(manifest_path),
        'comparison_code_sha256': sha(Path(__file__)), 'replay_code_sha256': sha(root / 'scripts/replay_v2.ps1'),
        'historical_predictions_sha256': {v: sha(root / ('runs/B0-dev/predictions.jsonl' if v == 'B0' else f'runs/B0-V1-dev/V1-predictions.jsonl' if v == 'V1' else 'runs/B0-V1-V2-dev/V2-predictions.jsonl')) for v in before}})
    (output / 'comparison-code.py').write_bytes(Path(__file__).read_bytes())
    if corrected:
        from .compare_v21 import correction_checks
        save_json(output / 'targeted-correction-checks.json', correction_checks(reports))
        (output / 'report-code.py').write_bytes(Path(__file__).with_name('compare_v21.py').read_bytes())
    archive_dir = root / f'runs/{prefix}-dev' / sha(archive)[:12]; archive_dir.mkdir(parents=True, exist_ok=True)
    if archive.resolve()!=(archive_dir/'imported-results.zip').resolve():
        shutil.copy2(archive, archive_dir / 'imported-results.zip')
    if corrected:
        from .compare_v21 import write_html_v21
        write_html_v21(output / 'report.html', summary, rows, reports)
    else:
        write_html(output / 'report.html', summary, rows)
    return summary


def write_html(path, summary, rows):
    esc = lambda v: html.escape(str(v))
    pct = lambda v: 'N/A' if v is None else f'{v:.1%}'
    metric_names = [('Clause-presence agreement', 'candidate_presence_accuracy'), ('Candidate precision', 'candidate_precision'),
        ('Candidate recall', 'candidate_recall'), ('Gold-span containment@5', 'normalized_gold_span_containment_at_5'),
        ('Mean span token F1 on answerable cases', 'mean_best_span_token_f1_answerable')]
    metrics = ''.join('<tr><td>' + label + '</td>' + ''.join('<td>' + pct(summary['versions'][v][key]) + '</td>' for v in ('B0', 'V1', 'V2')) + '</tr>' for label, key in metric_names)
    categories = ''.join('<tr><td>' + esc(c) + '</td>' + ''.join('<td>' + pct(m[v]['candidate_presence_accuracy']) + '</td>' for v in ('B0', 'V1', 'V2')) + '</tr>' for c, m in summary['by_category'].items())
    changes = ''.join(f'<li>{earlier} to V2: {s["changes"]["improved"]} improved and {s["changes"]["regressed"]} regressed; delta {s["bootstrap"]["delta"]*100:+.1f} percentage points; contract-bootstrap 95% interval [{s["bootstrap"]["percentile_95_interval"][0]*100:.1f}, {s["bootstrap"]["percentile_95_interval"][1]*100:.1f}].</li>' for earlier, s in ((k.split('_to_')[0], v) for k, v in summary['comparisons'].items()))
    disagreements = ''.join(f'<details><summary>{esc(r["case_id"])}</summary><p>Status: {esc(r["status"])}; CUAD answerable: {r["gold_answerable"]}.</p><p>V2 evidence: {esc(r["quote"] or "None")}</p><p>Reference: {esc(r["gold_spans"])}</p><p>Error: {esc(r["error"] or "None")}</p></details>' for r in rows if not r['presence_correct'])
    limits = ''.join('<li>' + esc(s) + '</li>' for s in summary['limitations'])
    path.write_text(f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>B0, V1 and V2 Development Evaluation</title>
<style>body{{font:16px/1.65 'Segoe UI',Arial,sans-serif;max-width:1100px;margin:35px auto;padding:0 24px;color:#19334b}}table{{border-collapse:collapse;width:100%;margin:18px 0}}th,td{{border:1px solid #c6d2df;padding:11px;text-align:left}}.note,details{{padding:16px;border:1px solid #c6d2df;background:#f3f6fa;border-radius:7px;margin:15px 0}}.warning{{background:#fff1df}}summary{{cursor:pointer}}p{{overflow-wrap:anywhere}}</style>
<h1>B0, V1 and V2: Development Evaluation</h1><p class="note warning"><b>Assess gains and regressions separately.</b> Clause-presence agreement: B0 {pct(summary['versions']['B0']['candidate_presence_accuracy'])}, V1 {pct(summary['versions']['V1']['candidate_presence_accuracy'])}, V2 {pct(summary['versions']['V2']['candidate_presence_accuracy'])}. Retrieval and some extracted distinctions improve, while scope differences, missing notice durations and failed extractions require attention. These are development results, not legal-review accuracy.</p>
<h2>Paired metrics</h2><table><tr><th>Metric</th><th>B0</th><th>V1</th><th>V2</th></tr>{metrics}</table><ul>{changes}</ul><p>10,000 paired contract-level bootstrap resamples, seed 20261204. Intervals describe this development sample. V2 retrieval@5 uses only the five primary chunks; its generation pack can include additional chunks.</p>
<h2>Clause-presence agreement by category</h2><table><tr><th>Category</th><th>B0</th><th>V1</th><th>V2</th></tr>{categories}</table>
<h2>Audit and execution</h2><p>{summary['contracts_audited']}/20 saved reports match raw-response replay and source/checksum validation. {summary['contracts_with_no_parse_errors']}/20 contain no parse-error category. {summary['calls']} model calls, {summary['repair_calls']} repair calls, {summary['rejected_extraction_attempts']} rejected extraction attempts, {summary['http_failures']} HTTP failures. {summary['literal_citations_verified']} literal source citations verified.</p><p>Tokens: {summary['usage'].get('prompt_tokens',0)} input + {summary['usage'].get('completion_tokens',0)} output = {summary['usage'].get('total_tokens',0)} total. Median model/validation time: {summary['model_validation_latency_p50_s'] or 0:.3f} seconds per contract. Batch wall time: {summary['batch_wall_time_s']:.3f} seconds. Course API billed fee: USD 0.00.</p><p>Recommendations: {esc(summary['recommendations'])}. All final present notice findings omit their numeric duration: {len(summary['notice_present_without_duration'])} cases. This is an extraction defect, not an absent source value.</p>
<h2>Error analysis and repair boundary</h2><p>The universal V2 field description assigns duration to fixed continuation and says it is null for indefinite continuation; the notice task then says other-category fields must be null. The recorded notice responses copy renewal attributes first and clear both renewal fields and the shared duration during repair. A category-specific duration definition and schema are required. The strict prior/exact annotation convention also rejects one otherwise literal notice response. Keep the raw V2 run unchanged; record any corrected run separately.</p><p>Indefinite continuation is a useful descriptive fact, but V2 returns it in four renewal cases labeled unanswerable by CUAD. Keep the unchanged reference metric and inspect taxonomy separately; do not relabel references after seeing predictions. The maintenance contract now cites its own duration/termination clauses rather than another agreement's eighteen-month period, but this does not settle its CUAD category membership.</p><p>Positive changes include preservation of within versus no-later-than wording, explicit indefinite continuation instead of inventing a year, and a finite three-period renewal limit. Missing numeric notice values mean these improvements are partial. Independent semantic labels are still required.</p>
<h2>Disagreements with unchanged references</h2>{disagreements}<h2>Limits</h2><ul>{limits}</ul><p>Data: CUAD v1, The Atticus Project, CC BY 4.0. Company preferences are fictional. Imported archive SHA-256: {summary['archive_sha256']}.</p></html>''', encoding='utf-8')
