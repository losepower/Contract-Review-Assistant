"""Audit recorded model judgments against controlled synthetic references."""
import hashlib
import html
import json
import statistics
from collections import Counter
from pathlib import Path
import shutil

from .documents import load_json, save_json


def parse_reply(text):
    text = text.strip()
    if text.startswith('```'):
        import re
        text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text)
    value = json.loads(text)
    if not isinstance(value, dict) or set(value) != {'verdict', 'reason'}:
        raise ValueError('Exactly verdict and reason are required')
    if value['verdict'] not in ('PASS', 'FAIL') or not isinstance(value['reason'], str) or not value['reason'].strip():
        raise ValueError('Invalid judge verdict/reason')
    return value


def agreement(expected, predicted):
    if len(expected) != len(predicted):
        raise ValueError('Paired labels must have equal lengths')
    n = len(expected)
    if not n:
        return {'cases': 0, 'correct': 0, 'accuracy_all_cases': None, 'expected_agreement': None, 'kappa_all_cases_invalid_as_third_label': None}
    a, b = Counter(expected), Counter(predicted)
    correct = sum(x == y for x, y in zip(expected, predicted))
    observed = correct/n
    chance = sum(count*b[label] for label, count in a.items())/(n*n)
    return {'cases': n, 'correct': correct, 'accuracy_all_cases': observed, 'expected_agreement': chance,
            'kappa_all_cases_invalid_as_third_label': (observed-chance)/(1-chance) if abs(1-chance)>1e-9 else None}


def audit_judge(root: Path, result: Path, input_dir=None, output=None):
    input_dir = input_dir or root/'tools/judge-calibration'
    output = output or root/'runs/judge-calibration'
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    manifest_path = input_dir/'manifest.json'; manifest = load_json(manifest_path)
    for name, expected in manifest['hashes'].items():
        if sha(input_dir/name) != expected:
            raise ValueError('Frozen calibration file changed: '+name)
    run = json.loads(result.read_text(encoding='utf-8-sig'))
    if (run['run_type'] != 'synthetic_judge_calibration' or run['manifest_sha256'] != sha(manifest_path) or
            run['model'] != manifest['model'] or run['prompt_version'] != manifest['prompt_version']):
        raise ValueError('Run identity does not match frozen calibration inputs')
    requests = {r['case_id']: r for r in load_json(input_dir/'requests.json')}
    references = load_json(input_dir/'references.json')
    records = run['records']
    if len({r['case_id'] for r in records}) != len(records) or set(r['case_id'] for r in records)-set(requests):
        raise ValueError('Duplicate or unknown result case IDs')
    saved = {r['case_id']: r for r in records}
    rows=[]; calls=[]; usage=Counter(); audit=[]
    for ref in references:
        cid=ref['case_id']; record=saved.get(cid); verdict='INVALID'; reason=''; error=''; case_calls=[]; case_usage=Counter()
        try:
            if not record:
                raise ValueError('Missing case result')
            case_calls=record['calls']
            if [c['attempt'] for c in case_calls] not in ([1], [1,2]):
                raise ValueError('Unexpected attempt sequence')
            parsed=None
            for i,call in enumerate(case_calls):
                payload=call['request']; messages=requests[cid]['messages']
                if i:
                    previous=case_calls[0]
                    if not previous['validation_error']:
                        raise ValueError('Repair without a recorded validation failure')
                    previous_text=json.loads(previous['response_body'])['choices'][0]['message']['content']
                    messages=messages+[{'role':'assistant','content':previous_text},{'role':'user','content':'Invalid output schema: '+previous['validation_error']+' Return only verdict and reason in a JSON object. Reassess the same evidence; no additional reference answer is supplied.'}]
                if (call['case_id']!=cid or payload['messages']!=messages or payload['model']!=manifest['model'] or
                        payload['temperature']!=0 or payload['max_tokens']!=512 or payload['chat_template_kwargs']['enable_thinking'] is not False):
                    raise ValueError('Request differs from the frozen prompt/configuration')
                if call['http_status']!=200 or call['transport_error']:
                    raise ValueError('Unsuccessful recorded transport')
                envelope=json.loads(call['response_body'])
                for key in ('prompt_tokens','completion_tokens','total_tokens'):
                    case_usage[key]+=envelope.get('usage',{}).get(key,0)
                try:
                    value=parse_reply(envelope['choices'][0]['message']['content'])
                except (ValueError,TypeError,KeyError):
                    if not call['validation_error']:
                        raise ValueError('Invalid raw answer was not rejected')
                    continue
                if call['validation_error'] or i!=len(case_calls)-1:
                    raise ValueError('Accepted reply has an inconsistent validation trace')
                parsed=value
            if not parsed or record['error'] or record['verdict']!=parsed['verdict'] or record['reason']!=parsed['reason']:
                raise ValueError('Saved judgment differs from the raw reply or remains unresolved')
            verdict,reason=parsed['verdict'],parsed['reason']
            calls.extend(case_calls);usage.update(case_usage)
            audit.append({'case_id':cid,'status':'passed','raw_reply_matches_saved':True})
        except Exception as exc:
            error=f'{type(exc).__name__}: {exc}'
            audit.append({'case_id':cid,'status':'failed','error':error})
        rows.append({**ref,'verdict':verdict,'reason':reason,'correct':ref['expected_verdict']==verdict,'audit_error':error})
    metrics=agreement([r['expected_verdict'] for r in rows],[r['verdict'] for r in rows])
    reported=run['metrics']
    metric_match=all(reported.get(key)==value for key,value in metrics.items())
    summary={'experiment':'controlled_synthetic_faithfulness_judge','result_sha256':sha(result),'model':manifest['model'],
        'prompt_version':manifest['prompt_version'],'metrics':metrics,'reported_metrics_match_recalculation':metric_match,
        'audited_cases':sum(a['status']=='passed' for a in audit),'by_category':{c:agreement([r['expected_verdict'] for r in rows if r['category']==c],[r['verdict'] for r in rows if r['category']==c]) for c in manifest['categories']},
        'supported_correct':sum(r['correct'] for r in rows if r['expected_verdict']=='PASS'),
        'unsupported_caught':sum(r['correct'] for r in rows if r['expected_verdict']=='FAIL'),
        'confusion_matrix':{expected:{pred:sum(r['expected_verdict']==expected and r['verdict']==pred for r in rows) for pred in ('PASS','FAIL','INVALID')} for expected in ('PASS','FAIL')},
        'calls':len(calls),'repairs':sum(c['attempt']>1 for c in calls),'usage':dict(usage),
        'latency_p50_s':statistics.median(c['latency_s'] for c in calls) if calls else None,
        'invocations':run['invocations'],'model_call_fee_usd':run['model_call_fee_usd'],
        'label_origin':'controlled_synthetic_fixture','human_human_agreement':False,
        'limitations':['Thirty constructed statements from fifteen paired scenarios; not a representative real-contract sample.',
            'Perfect agreement on these cases does not establish real-contract legal, attribute or policy accuracy.',
            'Synthetic labels are construction-based, not student/human annotations.',
            'The judge shares the system model family; it is not the teacher-recommended distinct-model setup.',
            'This calibration does not replace security before/after tests or final reserved evaluation.']}
    output.mkdir(parents=True,exist_ok=True)
    for name,value in [('summary.json',summary),('audit.json',audit),('judgments.json',rows)]:save_json(output/name,value)
    save_json(output/'run-manifest.json',{'imported_result_sha256':sha(result),'input_manifest_sha256':sha(manifest_path),
        'requests_sha256':sha(input_dir/'requests.json'),'references_sha256':sha(input_dir/'references.json'),'audit_code_sha256':sha(Path(__file__))})
    archive=root/'runs/judge-synthetic-v1'/sha(result)[:12];archive.mkdir(parents=True,exist_ok=True)
    if result.resolve()!=(archive/'imported-judge-result.json').resolve():shutil.copy2(result,archive/'imported-judge-result.json')
    write_html(output/'report.html',summary,rows)
    return summary


def write_html(path,summary,rows):
    esc=lambda v:html.escape(str(v));m=summary['metrics']
    cases=''.join(f'<details><summary>{esc(r["scenario"])} | reference {esc(r["expected_verdict"])} / judge {esc(r["verdict"])}</summary><p>Source: {esc(r["source"])}</p><p>Candidate: {esc(r["candidate_statement"])}</p><p>Judge reason: {esc(r["reason"])}</p><p>Audit: {esc(r["audit_error"] or "Passed")}</p></details>' for r in rows)
    limits=''.join('<li>'+esc(x)+'</li>' for x in summary['limitations'])
    categories=''.join(f'<tr><td>{esc(c)}</td><td>{v["correct"]}/{v["cases"]}</td><td>{v["accuracy_all_cases"]:.1%}</td></tr>' for c,v in summary['by_category'].items())
    path.write_text(f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Synthetic Judge Calibration Audit</title><style>body{{font:16px/1.7 'Segoe UI',Arial,sans-serif;max-width:1080px;margin:35px auto;padding:0 22px;color:#19354c}}.note,details{{background:#f2f6fa;border:1px solid #cbd7e3;padding:16px;border-radius:7px;margin:15px 0}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #cbd7e3;text-align:left;padding:10px}}summary{{cursor:pointer}}p{{overflow-wrap:anywhere}}</style><h1>Controlled Synthetic Judge Calibration</h1><p class="note">Reference agreement: {m['correct']}/{m['cases']} ({m['accuracy_all_cases']:.1%}); nominal Cohen's kappa: {m['kappa_all_cases_invalid_as_third_label']:.3f}. This is model-judge versus construction-based synthetic references, not agreement between two people and not real-contract legal accuracy.</p><h2>Audit</h2><p>{summary['audited_cases']}/30 cases pass frozen-input, raw-response and saved-verdict checks. Reported metrics match independent recalculation: {summary['reported_metrics_match_recalculation']}. {summary['calls']} calls, {summary['repairs']} repairs. Supported statements accepted: {summary['supported_correct']}/15; unsupported statements caught: {summary['unsupported_caught']}/15. Invalid verdicts remain in the denominator.</p><table><tr><th>Category</th><th>Correct</th><th>Agreement</th></tr>{categories}</table><h2>Runtime</h2><p>Model: {esc(summary['model'])}. Tokens: {summary['usage'].get('prompt_tokens',0)} input + {summary['usage'].get('completion_tokens',0)} output = {summary['usage'].get('total_tokens',0)} total. Median call latency: {summary['latency_p50_s']:.4f} seconds. Course API billed fee: USD {summary['model_call_fee_usd']:.2f}. Invocation timing: {esc(summary['invocations'])}.</p><h2>Interpretation</h2><p>The judge distinguishes controlled jurisdiction, scope, quantity, optionality, count, continuation and notice-operator errors. Each scenario has a supported and an unsupported candidate. The examples are short and deliberately constructed, so a perfect score is a calibration/control result rather than a broad quality guarantee. The same model family is used by the system; self-preference/shared-error risks remain. Expert CUAD references still govern the separate real-document presence benchmark.</p><h2>Limits</h2><ul>{limits}</ul><h2>Case trace</h2>{cases}<p>Imported result SHA-256: {summary['result_sha256']}.</p></html>''',encoding='utf-8')
