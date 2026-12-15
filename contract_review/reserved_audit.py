"""Audit the frozen reserved experiment and compare B0/V1/V2.1 without retuning."""
import hashlib
import html
import io
import json
import os
import re
import shutil
import statistics
import subprocess
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path

from .compare import failure_rows, paired_contract_bootstrap
from .compare_v2 import paired_changes
from .documents import load_json, normalize, read_pdf, save_json
from .evaluation import aggregate, score_case
from .schema import CATEGORIES, ReviewReport


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def check_zip(z,limit=100_000_000):
    if len(z.namelist())!=len(set(z.namelist())) or sum(i.file_size for i in z.infolist())>limit or z.testzip() is not None:
        raise ValueError('Duplicate, oversized or corrupt result archive')


def score_reserved(finding,context,gold):
    row=score_case(finding,context,gold)
    if finding['status']=='parse_error':row.update(presence_correct=False,error=finding['reason'])
    return row


def verify_calls(run,data,model,freeze_time,allow_partial=False):
    requests={r['category']:r for r in data['requests']};calls=run['calls'];usage=Counter();ordered=[]
    for category in CATEGORIES:
        cs=[c for c in calls if c['category']==category]
        if not cs and allow_partial:continue
        if [c['attempt'] for c in cs] not in ([1],[1,2]):raise ValueError('Unexpected call/repair sequence')
        for i,c in enumerate(cs):
            messages=requests[category]['messages']
            if i:
                previous=cs[0]
                if not previous['validation_error']:raise ValueError('Repair without validation failure')
                previous_text=json.loads(previous['response_body'])['choices'][0]['message']['content']
                messages=messages+[{'role':'assistant','content':previous_text},{'role':'user','content':'The response failed validation: '+previous['validation_error']+'. Return a corrected JSON object with every required field, using only the same supplied chunks. Do not invent evidence.'}]
            p=c['request']
            if (p['messages']!=messages or p['model']!=model or p['temperature']!=0 or p['max_tokens']!=2048 or p['chat_template_kwargs']['enable_thinking'] is not False):
                raise ValueError('Call differs from the frozen input/model configuration')
            if datetime.fromisoformat(c['timestamp_utc'].replace('Z','+00:00'))<freeze_time:
                raise ValueError('Recorded call predates final protocol freeze')
            if not allow_partial and (c['http_status']!=200 or c['transport_error']):raise ValueError('Primary run contains a transport failure')
            if c['response_body']:
                try:envelope=json.loads(c['response_body'])
                except json.JSONDecodeError:
                    if allow_partial and c['http_status']!=200:
                        ordered.append((category,c['attempt']));continue
                    raise
                for key in ('prompt_tokens','completion_tokens','total_tokens'):usage[key]+=envelope.get('usage',{}).get(key,0)
            ordered.append((category,c['attempt']))
    if ordered!=[(c['category'],c['attempt']) for c in calls]:raise ValueError('Unexpected global call order')
    return usage


def audit_reserved(root,archive,input_dir=None,output=None):
    input_dir=input_dir or root/'tools/reserved-evaluation';output=output or root/'runs/reserved-evaluation';output.mkdir(parents=True,exist_ok=True)
    plan_path=input_dir/'evaluation-manifest.json';plan=load_json(plan_path);freeze_path=input_dir/'evaluation-freeze.json';freeze=load_json(freeze_path)
    if sha(freeze_path)!=plan['freeze_sha256']:raise ValueError('Freeze receipt mismatch')
    for name,h in freeze['source_code_sha256'].items():
        if sha(root/name)!=h:raise ValueError('Frozen inference/preparation source changed: '+name)
    for name,h in plan['wrapper_sha256'].items():
        if sha(input_dir/name)!=h:raise ValueError('Frozen evaluation wrapper changed: '+name)
    if sha(root/'data/manifest.json')!=freeze['dataset_manifest_sha256']:raise ValueError('Dataset partition changed')
    gp=root/'data/gold/eval_reserved.jsonl'
    if sha(gp)!=freeze['reference_file_sha256']:raise ValueError('Reserved expert references changed')
    gold={r['case_id']:r for r in map(json.loads,gp.read_text(encoding='utf-8').splitlines())}
    dm=load_json(root/'data/manifest.json');records={r['contract_id']:r for r in dm['records'] if r['split']=='eval_reserved'}
    dev={r['contract_id'] for r in dm['records'] if r['split']=='dev'}
    if len(records)!=20 or set(records)&dev or any(r['official_split']!='test' for r in records.values()) or len(gold)!=60:
        raise ValueError('Expected twenty disjoint official-test contracts and sixty cases')
    documents={};pages={};parse_quality=[]
    for cid,r in records.items():
        document=read_pdf(root/r['pdf'])
        if document['document_sha256']!=r['pdf_sha256']:raise ValueError('Source PDF changed')
        documents[cid]=document;pages[cid]={p['page']:p['text'] for p in document['pages']}
        parse_quality.append({'contract_id':cid,'physical_pages':len(document['pages']),'empty_extracted_pages':[p['page'] for p in document['pages'] if not p['text']],
                              'extracted_characters':sum(len(p['text']) for p in document['pages'])})
    def check_evidence(report,contexts,cid):
        count=0
        if report.contract_id!=cid or report.source_pdf!=Path(records[cid]['pdf']).name or report.document_sha256!=records[cid]['pdf_sha256']:
            raise ValueError('Report/source identity mismatch')
        for f in report.findings:
            chunks={c['chunk_id']:c for c in contexts[f.category]}
            for ev in f.evidence:
                chunk=chunks[ev.chunk_id]
                if ev.page!=chunk['page'] or normalize(ev.quote) not in normalize(chunk['text']) or normalize(ev.quote) not in pages[cid][ev.page]:
                    raise ValueError('Citation does not match the supplied chunk and physical source page')
                count+=1
        return count
    versions={};reports={};audits={};runtime={};baseline_retrieved=load_json(root/'runs/reserved-preparation/B0-retrieved.json')
    b0rows=[];b0reports=[];b0audit=[];b0citations=0
    for cid in records:
        path=root/'runs/reserved-preparation/B0-reports'/f'{cid}.json'
        try:
            if sha(path)!=plan['B0_report_sha256'][cid]:raise ValueError('Precomputed B0 report changed after the freeze')
            report=ReviewReport.model_validate(load_json(path))
            if report.version!='B0':raise ValueError('Wrong baseline version')
            b0citations+=check_evidence(report,baseline_retrieved[cid],cid)
            for f in report.findings:b0rows.append(score_reserved(f.model_dump(),baseline_retrieved[cid][f.category],gold[f'{cid}:{f.category}']))
            b0reports.append(report.model_dump());b0audit.append({'contract_id':cid,'status':'passed'})
        except Exception as exc:
            error=f'{type(exc).__name__}: {exc}';b0rows.extend(failure_rows(cid,gold,error));b0audit.append({'contract_id':cid,'status':'failed','error':error})
    versions['B0']=b0rows;reports['B0']=b0reports;audits['B0']=b0audit
    runtime['B0']={'contracts_audited':len(b0reports),'calls':0,'repairs':0,'usage':{},'literal_citations_verified':b0citations,
                  'latency_p50_s':statistics.median(r['latency_s'] for r in b0reports),'timing_scope':'PDF parsing, retrieval, regex extraction and validation; end-to-end local baseline.','api_fee_usd':0}
    freeze_time=datetime.fromisoformat(freeze['evaluation_protocol_finalized_at_utc'])
    with zipfile.ZipFile(archive) as outer:
        check_zip(outer)
        allowed={'reserved-summary.json','reserved-v1-results.zip','reserved-v21-results.zip'}
        if 'reserved-summary.json' not in outer.namelist() or set(outer.namelist())-allowed:raise ValueError('Unexpected parent archive members')
        parent=json.loads(outer.read('reserved-summary.json'))
        if parent['run_type']!='reserved_evaluation' or parent['manifest_sha256']!=sha(plan_path) or parent['freeze_sha256']!=sha(freeze_path):raise ValueError('Parent experiment receipt mismatch')
        for stage,label,zip_name in [('V1','V1','reserved-v1-results.zip'),('V21','V2.1','reserved-v21-results.zip')]:
            stage_dir=input_dir/stage;mp=stage_dir/'batch-manifest.json';manifest=load_json(mp)
            if sha(mp)!=plan['stage_manifest_sha256'][stage]:raise ValueError('Stage manifest changed')
            if {e['contract_id'] for e in manifest['contracts']}!=set(records):raise ValueError('Stage has different contracts')
            for name,h in manifest['code_sha256'].items():
                if sha(stage_dir/name)!=h:raise ValueError('Stage runtime artifact changed: '+name)
            inputs={}
            for e in manifest['contracts']:
                path=stage_dir/e['input_file']
                if sha(path)!=e['input_sha256']:raise ValueError('Prepared request changed')
                inputs[e['contract_id']]=load_json(path)
            primary={};prior=[];batch={}
            if zip_name in outer.namelist():
                with zipfile.ZipFile(io.BytesIO(outer.read(zip_name))) as z:
                    check_zip(z)
                    for name in z.namelist():
                        if name=='batch-summary.json':batch=json.loads(z.read(name))
                        elif re.fullmatch(r'contracts/[a-f0-9]{12}\.json',name):primary[Path(name).stem]=json.loads(z.read(name))
                        elif re.fullmatch(r'prior-attempts/[a-f0-9]{12}-\d+\.json',name):prior.append(json.loads(z.read(name)))
                        else:raise ValueError('Unexpected child archive member: '+name)
                    if not batch or batch['manifest_sha256']!=sha(mp):raise ValueError('Child batch receipt mismatch')
                    if set(primary)-set(records):raise ValueError('Unknown contract in child result')
            replay_records=[{'input':inputs[cid],'run':run} for cid,run in primary.items()]
            save_json(output/f'replay-inputs-{stage}.json',replay_records)
            rp=output/f'replay-{stage}.json'
            if replay_records:
                core='V1-Core.ps1' if stage=='V1' else 'V2-Core.ps1'
                ps=Path(os.environ.get('SystemRoot','C:/Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe'
                process=subprocess.run([str(ps),'-NoProfile','-ExecutionPolicy','Bypass','-File',str(root/'scripts/replay_v2.ps1'),'-CoreFile',str((stage_dir/core).resolve()),'-InputFile',str((output/f'replay-inputs-{stage}.json').resolve()),'-OutputFile',str(rp.resolve())],capture_output=True,timeout=60)
                if process.returncode:raise ValueError('Reserved raw-response replay failed: '+process.stderr.decode('utf-8',errors='replace')[:1000])
                replay={r['contract_id']:r for r in load_json(rp)}
            else:replay={}
            rows=[];stage_reports=[];audit=[];calls=[];usage=Counter();citations=0
            for e in manifest['contracts']:
                cid=e['contract_id'];data=inputs[cid];run=primary.get(cid)
                try:
                    if not run:raise ValueError('Missing reserved result')
                    report=ReviewReport.model_validate(run['report'])
                    if (run['model']!=manifest['model'] or run['prompt_version']!=manifest['prompt_version'] or run['input_sha256']!=e['input_sha256'] or report.version!=manifest['version'] or run['error']):
                        raise ValueError('Stage run identity or completion mismatch')
                    if report.model_dump()['findings']!=replay[cid]['findings']:raise ValueError('Saved findings differ from raw-response replay')
                    if report.model_calls!=len(run['calls']):raise ValueError('Model-call count mismatch')
                    case_usage=verify_calls(run,data,manifest['model'],freeze_time)
                    for actual,recorded in zip(run['calls'],replay[cid]['attempts']):
                        if actual['validation_error']!=recorded['error']:raise ValueError('Validation error does not replay')
                    contexts={q['category']:q['chunks'] for q in data['requests']}
                    case_citations=check_evidence(report,contexts,cid)
                    if stage=='V21':
                        strip=lambda ts:[{k:v for k,v in t.items() if k!='latency_s'} for t in ts]
                        if run['tools'][:3]!=data['preparation_tool_calls'] or strip(run['tools'][3:])!=strip(replay[cid]['tools']):raise ValueError('Tool traces differ from frozen preparation/replayed rule queries')
                    for f,q in zip(report.findings,data['requests']):
                        row=score_reserved(f.model_dump(),q['retrieval_top5'] if stage=='V21' else q['chunks'],gold[f'{cid}:{f.category}'])
                        row['contract_title']=data['contract_title'];rows.append(row)
                    stage_reports.append(report.model_dump());usage.update(case_usage);calls.extend(run['calls']);citations+=case_citations
                    audit.append({'contract_id':cid,'status':'passed','raw_response_replay':'matched','citations':case_citations,'parse_error_cases':sum(f.status=='parse_error' for f in report.findings)})
                except Exception as exc:
                    error=f'{type(exc).__name__}: {exc}';rows.extend(failure_rows(cid,gold,error));audit.append({'contract_id':cid,'status':'failed','error':error})
            prior_usage=Counter();prior_calls=0
            for old in prior:
                cid=old['report']['contract_id']
                if cid not in inputs:raise ValueError('Unknown prior-attempt contract')
                prior_usage.update(verify_calls(old,inputs[cid],manifest['model'],freeze_time,allow_partial=True));prior_calls+=len(old['calls'])
            versions[label]=rows;reports[label]=stage_reports;audits[label]=audit
            runtime[label]={'contracts_audited':len(stage_reports),'calls':len(calls),'repairs':sum(c['attempt']>1 for c in calls),'http_failures':sum(c['http_status']!=200 for c in calls),
                'usage':dict(usage),'literal_citations_verified':citations,'latency_p50_s':statistics.median(r['latency_s'] for r in stage_reports) if stage_reports else None,
                'batch_wall_time_s':batch.get('wall_time_excluding_token_entry_s'),'timing_scope':'Model requests, validation and bounded repair; PDF parsing/retrieval precomputed.',
                'prior_partial_attempts':len(prior),'prior_calls':prior_calls,'prior_usage':dict(prior_usage),'api_fee_usd':sum(r['model_cost_usd'] for r in stage_reports),
                'recommendations':dict(Counter(r['recommendation'] for r in stage_reports))}
    expected_ids=set(gold)
    if any(len(rows)!=60 or {r['case_id'] for r in rows}!=expected_ids for rows in versions.values()):raise ValueError('A version lost reserved case denominators')
    comparisons={}
    for before,after in [('B0','V1'),('B0','V2.1'),('V1','V2.1')]:
        b=paired_contract_bootstrap(versions[before],versions[after]);b['metric']=f'{after} minus {before} reserved clause-presence agreement'
        b['note']='Contract-level uncertainty for the frozen twenty-contract reserved sample; not a broad generalization claim.'
        comparisons[f'{before}_to_{after}']={'changes':paired_changes(versions[before],versions[after]),'bootstrap':b}
    summary={'scope':'Twenty official-test reserved contracts, sixty cases per version. Configuration frozen before reserved preprocessing/live inference; no heldout retuning.',
        'archive_sha256':sha(archive),'freeze_sha256':sha(freeze_path),'freeze_time_utc':freeze['frozen_at_utc'],
        'primary_metric':'Agreement with CUAD expert clause-presence labels based on returned evidence; not legal/risk-decision accuracy.',
        'versions':{v:aggregate(rows) for v,rows in versions.items()},'by_category':{c:{v:aggregate([r for r in rows if r['category']==c]) for v,rows in versions.items()} for c in CATEGORIES},
        'comparisons':comparisons,'runtime':runtime,'parsing_quality':parse_quality,
        'limitations':['Only twenty reserved contracts; one-case differences are not a reliable generalization claim.',
            'Presence agreement and evidence token F1 do not establish correct attributes, notice events or company-policy decisions.',
            'Public expert annotations are unchanged even when a source/category interpretation is debatable.',
            'B0 timing includes parsing/retrieval; model-version timing does not. Do not compare them as the same boundary.',
            'Policy applicability/attribute schemas differ across versions; fine-grained policy accuracy is unmeasured.',
            'Foundation-model pretraining overlap with the public corpus is unknown.',
            'Synthetic judge calibration and security results have separate scopes; no independent student annotation agreement is claimed.']}
    for name,value in [('summary.json',summary),('audit.json',audits),('reports.json',reports),('reference-disagreements.json',{v:[r for r in rows if not r['presence_correct']] for v,rows in versions.items()})]:save_json(output/name,value)
    for v,rows in versions.items():
        prefix=v.replace('.','');(output/f'{prefix}-predictions.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
    save_json(output/'run-manifest.json',{'archive_sha256':sha(archive),'evaluation_manifest_sha256':sha(plan_path),'freeze_sha256':sha(freeze_path),'gold_sha256':sha(gp),
        'audit_code_sha256':sha(Path(__file__)),'replay_code_sha256':sha(root/'scripts/replay_v2.ps1')})
    archive_dir=root/'runs/reserved-import'/sha(archive)[:12];archive_dir.mkdir(parents=True,exist_ok=True)
    if archive.resolve()!=(archive_dir/'reserved-results.zip').resolve():shutil.copy2(archive,archive_dir/'reserved-results.zip')
    write_html(output/'report.html',summary,versions,reports)
    return summary


def write_html(path,s,versions,reports):
    esc=lambda v:html.escape(str(v));pct=lambda v:'N/A' if v is None else f'{v:.1%}';labels=('B0','V1','V2.1')
    table=''.join('<tr><td>'+name+'</td>'+''.join('<td>'+pct(s['versions'][v][key])+'</td>' for v in labels)+'</tr>' for name,key in [
        ('Clause-presence agreement','candidate_presence_accuracy'),('Candidate precision','candidate_precision'),('Candidate recall','candidate_recall'),
        ('Correct no-candidate rate','correct_no_candidate_rate'),('Normalized reference containment@5','normalized_gold_span_containment_at_5'),('Mean span token F1 on answerable cases','mean_best_span_token_f1_answerable')])
    cats=''.join('<tr><td>'+esc(c)+'</td>'+''.join('<td>'+pct(m[v]['candidate_presence_accuracy'])+'</td>' for v in labels)+'</tr>' for c,m in s['by_category'].items())
    changes=''.join(f'<li>{esc(k)}: {m["changes"]["improved"]} improvements, {m["changes"]["regressed"]} regressions; delta {m["bootstrap"]["delta"]*100:+.2f} percentage points; 95% contract-bootstrap interval [{m["bootstrap"]["percentile_95_interval"][0]*100:.2f}, {m["bootstrap"]["percentile_95_interval"][1]*100:.2f}].</li>' for k,m in s['comparisons'].items())
    runtime=''.join(f'<tr><td>{v}</td><td>{m["contracts_audited"]}/20</td><td>{m["calls"]}</td><td>{m["repairs"]}</td><td>{m.get("usage",{}).get("total_tokens",0)}</td><td>{m["latency_p50_s"] or 0:.4f}</td><td>{m["literal_citations_verified"]}</td></tr>' for v,m in s['runtime'].items())
    details=''
    for v in labels:
        findings={f"{r['contract_id']}:{f['category']}":f for r in reports[v] for f in r['findings']}
        for row in versions[v]:
            if row['presence_correct']:continue
            f=findings.get(row['case_id'],{})
            details+=f'<details><summary>{v}: {esc(row["case_id"])}</summary><p>Expert answerable: {row["gold_answerable"]}; output status: {esc(row["status"])}; physical pages: {esc(row["citation_pages"])}.</p><p>Evidence: {esc(row["quote"] or "None")}</p><p>Attributes: {esc(f.get("attributes",{}))}</p><p>Reference spans: {esc(row["gold_spans"])}</p><p>Processing error: {esc(row["error"] or "None")}</p></details>'
    limits=''.join('<li>'+esc(x)+'</li>' for x in s['limitations'])
    path.write_text(f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Frozen Reserved Evaluation</title><style>body{{font:16px/1.65 'Segoe UI',Arial,sans-serif;max-width:1180px;margin:35px auto;padding:0 22px;color:#19354c}}table{{border-collapse:collapse;width:100%;margin:18px 0}}th,td{{border:1px solid #cbd7e3;padding:10px;text-align:left}}.note,details{{background:#f2f6fa;border:1px solid #cbd7e3;padding:16px;margin:15px 0;border-radius:7px}}p{{overflow-wrap:anywhere}}summary{{cursor:pointer}}.scroll{{overflow:auto}}</style><h1>Frozen Reserved Evaluation: B0, V1, V2.1</h1><p class="note">Twenty official-test contracts, sixty paired category cases per version. The selected candidate and evaluation protocol were frozen before live reserved calls. No test-specific prompt change or reference relabeling is performed. The primary metric measures agreement with expert clause-presence labels, not legal-review accuracy.</p><div class="scroll"><table><tr><th>Metric</th><th>B0</th><th>V1</th><th>V2.1</th></tr>{table}</table></div><h2>By category</h2><table><tr><th>Category</th><th>B0</th><th>V1</th><th>V2.1</th></tr>{cats}</table><h2>Paired changes</h2><ul>{changes}</ul><p>10,000 paired contract-level bootstrap resamples, seed 20261204. The small one-case difference between model versions should not be overstated.</p><h2>Audit and runtime</h2><div class="scroll"><table><tr><th>Version</th><th>Reports audited</th><th>Calls</th><th>Repairs</th><th>Tokens</th><th>Median contract seconds</th><th>Verified citations</th></tr>{runtime}</table></div><p>B0 latency is local end-to-end PDF parsing/retrieval/extraction; V1/V2.1 model and validation latency excludes precomputed parsing/retrieval. API billed fees are zero for the course endpoint. Full calls, source hashes, raw-response replay, preserved partial attempts and prompt receipts are retained.</p><h2>Semantic caveats</h2><p>High clause-presence agreement does not guarantee correct attributes. The remaining V2.1 notice disagreement infers nonrenewal from a general thirty-day termination clause placed near an annual renewal provision. The numeric period exists, but its event/scope classification is not explicitly established. Keep the unchanged expert label and the original model recommendation; do not treat a no-flag recommendation as contract approval.</p><p>V1 also returns renewal candidates for an unspecified negotiated extension and for a clause requiring renewal discussions; its structured automatic-renewal flag can conflict with its own explanation. These illustrate errors beyond literal citation validity and primary presence agreement. No field-level human accuracy is invented.</p><h2>Disagreements</h2>{details}<h2>Limits</h2><ul>{limits}</ul><p>Data: CUAD v1, The Atticus Project, CC BY 4.0. Imported archive SHA-256: {s['archive_sha256']}. Freeze SHA-256: {s['freeze_sha256']}.</p></html>''',encoding='utf-8')
